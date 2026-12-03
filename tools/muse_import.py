#!/usr/bin/env python3
"""Muse が収集した動画JSONを videos.json に安全に取り込むツール（標準ライブラリのみ）。

使い方（リポジトリのルートで実行）:
  python tools/muse_import.py preview muse/inbox/<ファイル名>.json   # 確認だけ。videos.json は変更しない
  python tools/muse_import.py apply   muse/inbox/<ファイル名>.json   # 承認後に新規動画だけを追加
  python tools/muse_import.py check                                  # 現在の videos.json の点検
  python tools/muse_import.py set-uploader-type --uploader "投稿元名" --type rescue_group \
         --basis official_website --url https://...                  # 確認済みの投稿元の区分を登録

分類:
  A 新規     … 既存に無い動画（追加候補）
  B 重複     … 既存と同じ動画（追加しない。タグ差分は報告のみ）
  C 要確認   … 形式・タグの問題、同一性が判断できない、タイトル/カテゴリーが既存と異なる
  D 除外     … muse/excluded-videos.json に記録された削除済み・登録しない動画
"""
import argparse
import datetime
import json
import os
import re
import shutil
import sys
import tempfile
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(os.environ.get('CATPOV_ROOT') or Path(__file__).resolve().parent.parent)  # テスト時のみ差し替え
VIDEOS = ROOT / 'videos.json'
MUSE = ROOT / 'muse'
EXCLUDED = MUSE / 'excluded-videos.json'
IMPORT_LOG = MUSE / 'import-log.json'
BACKUPS = MUSE / 'backups'
TAG_RULES = MUSE / 'tagging-rules.md'
REQUIRED = ('id', 'title', 'url', 'category', 'description', 'tags')
UPLOADER_MAX = 100  # uploader（任意）：YouTubeのチャンネル名／TikTokのアカウント（@ユーザーID）
YOUTUBE_HOSTS = {'youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com', 'youtube-nocookie.com', 'www.youtube-nocookie.com'}
TIKTOK_HOSTS = {'tiktok.com', 'www.tiktok.com', 'm.tiktok.com'}
YT_ID = re.compile(r'^[A-Za-z0-9_-]{11}$')

# 投稿元の区分（任意項目 uploader_type。tagging-rules.md の「6. 投稿元の区分」）。数字は「保護猫・シェルター」での優先度
UPLOADER_TYPES = {'shelter': 1, 'rescue_group': 2, 'individual_rescuer': 3, 'cafe_operator': 4, 'general': 4}
UPLOADER_TYPE_LABELS = {'shelter': 'シェルター運営', 'rescue_group': '保護団体', 'individual_rescuer': '個人で保護活動', 'cafe_operator': '猫カフェ運営', 'general': '一般投稿者'}
CONFIRMED_TYPES = ('shelter', 'rescue_group', 'individual_rescuer', 'cafe_operator')  # 確認の記録（uploader_check）が必要な区分
CHECK_BASES = {'official_profile': '投稿元の公式プロフィール', 'official_website': '公式Webサイト', 'activity_page': '活動紹介ページ'}
RESCUE_CATEGORY = '保護猫・シェルター'
CAFE_CATEGORY = '猫カフェ'
# 特例カテゴリー：猫POV以外の映像も、特例掲載（任意項目 pov_exception: true）として登録できる。ほかのカテゴリーには登録できない
SPECIAL_CATEGORIES = (RESCUE_CATEGORY, CAFE_CATEGORY)
# 説明文にあれば「猫POV以外の撮影かもしれない」と人間の確認に回す言葉（断定はしない。猫に付けた360°カメラもあるため）
NON_POV_HINTS = ('固定カメラ', '固定の', '設置', '定点', '全天球', '360°', '360º', '360度', 'vr動画', 'vr映像', 'vrカメラ', 'vrリグ', '猫装着カメラではな', 'povではな', '猫目線ではな', '紹介動画', '取材')
# 新しい2カテゴリーの候補かもしれない言葉（見つかっても自動では分類せず、人間の確認に回す）
RESCUE_HINTS = ('保護猫', '保護施設', '保護団体', '保護活動', 'シェルター', '譲渡', '里親', 'shelter', 'rescue', 'foster', 'adopt')
CAFE_HINTS = ('猫カフェ', 'ねこカフェ', 'ネコカフェ', 'cat cafe', 'cat café', 'catcafe')

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding='utf-8')
    except Exception:
        pass


class StopImport(Exception):
    """安全のため処理を中止する。"""


# ---------- 動画の識別 ----------
def identify(url):
    """URLから (key, 正規化URL, 理由) を返す。識別できなければ key は None。"""
    if not isinstance(url, str) or not url.strip():
        return None, None, 'URLが空です'
    try:
        u = urlparse(url.strip())
    except ValueError:
        return None, None, 'URLの形式が不正です'
    if u.scheme not in ('https', 'http'):
        return None, None, 'http(s) のURLではありません'
    host = (u.hostname or '').lower()
    parts = [p for p in u.path.split('/') if p]
    if host in ('youtu.be', 'www.youtu.be'):
        vid = parts[0] if parts else ''
        if YT_ID.match(vid):
            return f'YouTube:{vid}', f'https://www.youtube.com/watch?v={vid}', ''
        return None, None, 'YouTube短縮URLから動画IDを取り出せません'
    if host in YOUTUBE_HOSTS:
        vid = (parse_qs(u.query).get('v') or [''])[0]
        if not vid and len(parts) >= 2 and parts[0] in ('shorts', 'embed', 'live'):
            vid = parts[1]
        if YT_ID.match(vid or ''):
            return f'YouTube:{vid}', f'https://www.youtube.com/watch?v={vid}', ''
        return None, None, 'YouTubeの動画IDを取り出せません'
    if host in TIKTOK_HOSTS:
        m = re.search(r'/video/(\d+)', u.path)
        if m:
            user = next((p for p in parts if p.startswith('@')), None)
            canonical = f'https://www.tiktok.com/{user}/video/{m.group(1)}' if user else f'https://www.tiktok.com/video/{m.group(1)}'
            return f'TikTok:{m.group(1)}', canonical, ''
        return None, None, 'TikTokの投稿IDを取り出せません（短縮URLは同一性を判断できません）'
    if host.endswith('tiktok.com'):
        return None, None, 'TikTokの短縮URLなどは投稿IDを確認できません。元の動画ページのURLにしてください'
    return None, None, f'未対応のサイトです（{host}）'


# ---------- ファイル入出力 ----------
def load_json(path, label):
    try:
        text = Path(path).read_text(encoding='utf-8-sig')
    except FileNotFoundError:
        raise StopImport(f'{label} が見つかりません: {path}')
    except UnicodeDecodeError:
        raise StopImport(f'{label} がUTF-8ではありません: {path}')
    try:
        return json.loads(text), text
    except json.JSONDecodeError as e:
        raise StopImport(f'{label} のJSON構文エラー（{e.lineno}行目 {e.colno}文字目）: {e.msg}')


def load_list(path, label, missing_ok=False):
    if missing_ok and not Path(path).exists():
        return []
    data, _ = load_json(path, label)
    if not isinstance(data, list):
        raise StopImport(f'{label} は配列（[ ... ]）である必要があります')
    return data


def dump_like(data, original_text):
    """元の videos.json と同じ書式（1行／インデント）で出力する。"""
    pretty = '\n' in original_text.strip()
    if pretty:
        out = json.dumps(data, ensure_ascii=False, indent=2)
    else:
        out = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    return out + ('\n' if original_text.endswith('\n') else '')


# ---------- タグ検証 ----------
JAPANESE = re.compile(r'[぀-ヿ㐀-鿿ｦ-ﾟ]')


def norm_tag(tag):
    return unicodedata.normalize('NFKC', tag).strip().casefold()


def load_rules():
    """muse/tagging-rules.md からカテゴリー・推奨タグ・統一表記・使わないタグを読み取る。無ければ None。"""
    if not TAG_RULES.exists():
        return None
    try:
        text = TAG_RULES.read_text(encoding='utf-8-sig')
    except UnicodeDecodeError:
        raise StopImport('muse/tagging-rules.md がUTF-8ではありません')
    sections, current = {}, None
    for line in text.splitlines():
        m = re.match(r'^##\s+(\d+)\.', line)
        if m:
            current = m.group(1)
            sections[current] = []
        elif line.startswith('## '):
            current = None
        elif current is not None:
            sections[current].append(line.strip())
    categories = [m.group(1).strip() for line in sections.get('0', []) for m in [re.match(r'^-\s*\*\*(.+?)\*\*\s*(?:（[^）]*）)?\s*[：:]', line)] if m]
    recommended = [t.strip() for line in sections.get('2', []) if line and line[0] not in '#（(' for t in line.split('／') if t.strip()]
    forbidden, in_block = [], False
    for line in sections.get('1', []):
        if line.startswith('###'):
            in_block = '使わないタグ' in line
        elif in_block:
            forbidden += re.findall(r'「(.+?)」', line)
    variants, discouraged = {}, set()
    for line in sections.get('3', []):
        cells = [c.strip() for c in line.strip('|').split('|')] if line.startswith('|') else []
        if len(cells) != 2 or set(cells[0]) <= set('-: ') or '旧表記' in cells[0]:
            continue
        for old in (t.strip() for t in cells[0].split('／') if t.strip()):
            if cells[1].startswith(('（', '(')):
                discouraged.add(norm_tag(old))
            elif norm_tag(old) != norm_tag(cells[1]):
                variants[norm_tag(old)] = cells[1]
    if not categories or not recommended:
        raise StopImport('muse/tagging-rules.md からカテゴリーまたは推奨タグを読み取れませんでした（見出し「## 0.」「## 2.」の形式を確認してください）')
    return {
        'categories': categories, 'recommended': {norm_tag(t): t for t in recommended},
        'forbidden': {norm_tag(t) for t in forbidden if t not in categories} - set(variants),
        'variants': variants, 'discouraged': discouraged,
        'collar_rule': '首輪に装着' in text,
    }


def rules_summary(rules):
    if rules is None:
        return '[!] muse/tagging-rules.md がありません。推奨タグとの整合性は人間の確認が必要です。'
    return (f'タグ付けルール: muse/tagging-rules.md を読み込みました（カテゴリー {"・".join(rules["categories"])}／'
            f'推奨タグ {len(rules["recommended"])}個／統一表記 {len(rules["variants"])}件／'
            f'使わないタグ {len(rules["forbidden"] | rules["discouraged"])}語）')


def check_tags(video, known_tags, rules=None):
    """(errors, warnings, human) を返す。errors があると要確認(C)。rules があれば tagging-rules.md で検証する。"""
    errors, warnings, human = [], [], []
    tags = video.get('tags')
    if not isinstance(tags, list):
        return ['tags が配列ではありません'], [], []
    if any(not isinstance(t, str) for t in tags):
        return ['tags に文字列以外が含まれています'], [], []
    if any(not t.strip() for t in tags):
        errors.append('空のタグがあります')
    seen = {}
    for t in tags:
        n = norm_tag(t)
        if n in seen:
            errors.append(f'タグが重複しています: 「{seen[n]}」「{t}」' if seen[n] != t else f'タグが重複しています: 「{t}」')
        seen.setdefault(n, t)
    for t in tags:
        if t != t.strip() or unicodedata.normalize('NFKC', t) != t:
            warnings.append(f'表記ゆれの可能性（空白・全角半角）: 「{t}」')
        if t.strip() and not JAPANESE.search(t):
            warnings.append(f'日本語以外のタグ: 「{t}」')
        n = norm_tag(t)
        if rules is not None:
            if n in rules['variants']:
                errors.append(f'表記ゆれ（tagging-rules.md）: 「{t}」は「{rules["variants"][n]}」に統一')
                continue
            if n in rules['forbidden'] or n in rules['discouraged']:
                errors.append(f'使わないタグ（tagging-rules.md）: 「{t}」')
                continue
            known = rules['recommended'].get(n) or known_tags.get(n)
        else:
            known = known_tags.get(n)
        if known and known != t:
            warnings.append(f'既存タグと表記が異なります: 「{t}」→ 既存は「{known}」')
        elif rules is not None and t.strip() and n not in rules['recommended']:
            human.append(f'推奨タグ一覧にないタグ: 「{t}」（新しいタグを追加する基準を満たすか人間が確認）')
        elif not known and t.strip():
            human.append(f'既存にない新しいタグ: 「{t}」（推奨タグか人間が確認）')
    category = video.get('category')
    if isinstance(category, str) and any(norm_tag(t) == norm_tag(category) for t in tags):
        warnings.append(f'カテゴリーと同じタグ: 「{category}」')
    if len(tags) > 5:
        warnings.append(f'タグが{len(tags)}個です（原則3〜5個）')
    elif len(tags) < 3:
        human.append(f'タグが{len(tags)}個です（根拠が乏しい場合は少なくてもよい）')
    if rules is not None and rules['collar_rule'] and any(norm_tag(t) == norm_tag('首輪カメラ') for t in tags):
        human.append('「首輪カメラ」: 首輪に装着していることがタイトル・説明文・映像で確認できるか')
    return errors, warnings, human


# ---------- 投稿者（uploader・任意項目） ----------
CONTROL = re.compile(r'[\x00-\x1f\x7f]')


def check_uploader(item, url):
    """(値, errors, human) を返す。値が None なら投稿者未確認として登録しない。"""
    value = item.get('uploader')
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, [], []
    if not isinstance(value, str):
        return None, ['uploader が文字列ではありません'], []
    if CONTROL.search(value):
        return None, ['uploader に改行や制御文字が含まれています'], []
    value = unicodedata.normalize('NFC', value.strip())
    if len(value) > UPLOADER_MAX:
        return None, [f'uploader が長すぎます（{len(value)}文字。{UPLOADER_MAX}文字以内）'], []
    human = []
    handle = re.search(r'tiktok\.com/(@[^/?#]+)', url or '')
    if handle:
        if not value.startswith('@'):
            human.append(f'TikTokの投稿者「{value}」は表示名の可能性があります（ユーザーIDは @ 付き。URLでは {handle.group(1)}）')
        elif value.casefold() != handle.group(1).casefold():
            human.append(f'TikTokの投稿者 {value} がURLのユーザーID {handle.group(1)} と異なります')
    return value, [], human


# ---------- 投稿元の区分（uploader_type・任意項目） ----------
DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def check_uploader_check(check):
    """uploader_check（確認の記録）の問題点のリストを返す。"""
    if not isinstance(check, dict):
        return ['uploader_check はオブジェクトにしてください']
    problems = []
    if set(check) - {'basis', 'checked', 'url'}:
        problems.append(f'uploader_check に未対応の項目があります: {sorted(set(check) - {"basis", "checked", "url"})}')
    if check.get('basis') not in CHECK_BASES:
        problems.append(f'uploader_check.basis は {"／".join(CHECK_BASES)} のいずれかにしてください')
    checked = check.get('checked')
    try:
        if not (isinstance(checked, str) and DATE.match(checked)):
            raise ValueError
        if datetime.date.fromisoformat(checked) > datetime.date.today():
            problems.append('uploader_check.checked が未来の日付です')
    except ValueError:
        problems.append('uploader_check.checked は確認日（YYYY-MM-DD）にしてください')
    url = check.get('url')
    if not (isinstance(url, str) and urlparse(url).scheme == 'https' and urlparse(url).hostname and not CONTROL.search(url)):
        problems.append('uploader_check.url は確認したページの https のURLにしてください')
    return problems


def check_uploader_type(v):
    """既存動画の uploader_type / uploader_check の問題点のリストを返す。"""
    if 'uploader_type' not in v:
        return ['uploader_check がありますが uploader_type がありません'] if 'uploader_check' in v else []
    kind = v['uploader_type']
    if kind not in UPLOADER_TYPES:
        return [f'uploader_type「{kind}」は未対応です（{"／".join(UPLOADER_TYPES)}。未確認の場合は項目を書かない）']
    if kind not in CONFIRMED_TYPES:
        return []
    problems = []
    if not (isinstance(v.get('uploader'), str) and v['uploader'].strip()):
        problems.append('投稿者（uploader）が未確認の動画に、投稿元の区分は登録できません')
    if 'uploader_check' not in v:
        problems.append(f'uploader_type「{kind}」には確認の記録（uploader_check）が必要です')
    else:
        problems += check_uploader_check(v['uploader_check'])
    return problems


def check_pov_exception(v):
    """pov_exception（特例掲載・任意項目）の問題点のリストを返す。"""
    if 'pov_exception' not in v:
        return []
    if v['pov_exception'] is not True:
        return ['pov_exception は true だけ書けます（猫POVの動画は項目を書かない）']
    if v.get('category') not in SPECIAL_CATEGORIES:
        return [f'pov_exception（猫POV以外の特例掲載）は「{"」「".join(SPECIAL_CATEGORIES)}」だけに登録できます（カテゴリー「{v.get("category")}」）']
    return []


def non_pov_hint(item):
    text = norm_tag(str(item.get('description', '')) + ' ' + str(item.get('title', '')))
    return any(norm_tag(h) in text for h in NON_POV_HINTS)


def category_hints(item):
    """タイトル・説明文・タグから、新しい2カテゴリーの候補かを調べる。(rescue, cafe) を返す。"""
    tags = item.get('tags') if isinstance(item.get('tags'), list) else []
    text = norm_tag(' '.join(str(x) for x in [item.get('title', ''), item.get('description', ''), *tags]))
    return any(norm_tag(h) in text for h in RESCUE_HINTS), any(norm_tag(h) in text for h in CAFE_HINTS)


def category_review(item, rules):
    """特例カテゴリー（保護猫・シェルター／猫カフェ）と猫POVに関わる、人間が確認すべき点のリストを返す（分類はツールでは確定しない）。"""
    category = item.get('category')
    rescue, cafe = category_hints(item)
    exception = item.get('pov_exception') is True
    hint = non_pov_hint(item)
    notes = []
    if category == RESCUE_CATEGORY:
        notes.append('「保護猫・シェルター」: 実際の保護施設・保護団体の活動・保護猫カフェとの関係を、説明文・映像・施設や団体の公式情報で確認できるか'
                     '（保護猫出身の猫が家庭で暮らしているだけの動画は対象外。通常カテゴリーにする）')
    elif category == CAFE_CATEGORY:
        notes.append('「猫カフェ」: 実在する猫カフェで撮影されたことを確認できるか（店名・公式情報）')
        if rescue:
            notes.append('保護猫に関わる言葉があります。保護猫カフェと確認できたら「保護猫・シェルター」にする（「猫カフェ」はタグで表す）')
    else:
        if rescue:
            notes.append(f'保護猫に関わる言葉があります。保護施設・保護活動の動画なら「{RESCUE_CATEGORY}」。保護猫出身の猫の日常なら、このカテゴリーのままでよい')
        if cafe:
            notes.append(f'猫カフェに関わる言葉があります。「{CAFE_CATEGORY}」または「{RESCUE_CATEGORY}」（保護猫カフェ）の候補かもしれません')
    if category in SPECIAL_CATEGORIES:
        notes.append('投稿元は施設・団体の運営者自身か、紹介する第三者か（運営者自身と公式情報で確認できた場合だけ、取り込み後に set-uploader-type で登録）')
        if exception:
            notes.append('特例掲載（猫POV以外を含む）: 撮影方法（固定カメラ・360°カメラ・紹介映像など）が説明文から分かるか')
        elif hint:
            notes.append('説明文に猫POV以外の撮影を示す言葉があります。猫POV以外なら pov_exception: true を付けた承認済みファイルで取り込む')
        else:
            notes.append('猫POVの動画か（猫POV以外なら pov_exception: true を付けた承認済みファイルで取り込む）')
    elif hint:
        notes.append('説明文に猫POV以外の撮影を示す言葉があります。通常カテゴリーには猫POVの動画だけを登録する（猫に付けた360°カメラなどは可）')
    return notes


def muse_uploader_type_note(item):
    """Museのデータに投稿元の区分が入っていた場合の注意（自動では登録しない）。"""
    if 'uploader_type' not in item and 'uploader_check' not in item:
        return None
    kind = item.get('uploader_type')
    label = UPLOADER_TYPE_LABELS.get(kind, str(kind))
    return (f'Museの投稿元の区分「{label}」は登録しません。公式プロフィール・公式Webサイトなどで確認できた場合だけ、'
            '取り込み後に set-uploader-type で登録してください')


# ---------- 分類 ----------
def build_context():
    videos, original_text = load_json(VIDEOS, 'videos.json')
    if not isinstance(videos, list):
        raise StopImport('videos.json が配列ではありません')
    excluded = load_list(EXCLUDED, 'muse/excluded-videos.json', missing_ok=True)
    log = load_list(IMPORT_LOG, 'muse/import-log.json', missing_ok=True)
    existing = {}
    problems = []
    ids = []
    for v in videos:
        if not isinstance(v, dict):
            problems.append('videos.json にオブジェクト以外の要素があります')
            continue
        ids.append(v.get('id'))
        if 'uploader' in v and not (isinstance(v['uploader'], str) and v['uploader'].strip()):
            problems.append(f'既存 id {v.get("id")}: uploader は空でない文字列にしてください')
        problems += [f'既存 id {v.get("id")}: {p}' for p in check_uploader_type(v)]
        problems += [f'既存 id {v.get("id")}: {p}' for p in check_pov_exception(v)]
        key, _, why = identify(v.get('url'))
        if not key:
            problems.append(f'既存 id {v.get("id")}: {why}')
        elif key in existing:
            problems.append(f'既存の重複: id {existing[key].get("id")} と id {v.get("id")} が同じ動画です')
        else:
            existing[key] = v
    dup_ids = sorted({i for i in ids if ids.count(i) > 1}, key=str)
    if dup_ids:
        problems.append(f'既存IDが重複しています: {dup_ids}')
    excluded_keys = {}
    for e in excluded:
        key, _, _ = identify(e.get('url')) if isinstance(e, dict) else (None, None, None)
        if key:
            excluded_keys[key] = e
    for key, e in excluded_keys.items():
        if key in existing:
            problems.append(f'除外リストの動画が videos.json に入っています: id {existing[key].get("id")}「{existing[key].get("title")}」（除外理由: {e.get("reason", "記録なし")}）')
    known_tags = {}
    for v in videos:
        for t in v.get('tags', []) if isinstance(v, dict) and isinstance(v.get('tags'), list) else []:
            if isinstance(t, str):
                known_tags.setdefault(norm_tag(t), t)
    used_ids = [i for i in ids if isinstance(i, int)]
    used_ids += [e.get('former_id') for e in excluded if isinstance(e, dict) and isinstance(e.get('former_id'), int)]
    for entry in log:
        used_ids += [a.get('id') for a in entry.get('added', []) if isinstance(a.get('id'), int)]
    return {
        'videos': videos, 'text': original_text, 'existing': existing, 'excluded': excluded_keys,
        'problems': problems, 'known_tags': known_tags, 'next_id': max(used_ids, default=0) + 1, 'log': log,
        'rules': load_rules(),
    }


def classify(items, ctx):
    result = {'A': [], 'B': [], 'C': [], 'D': []}
    seen_in_input = {}
    next_id = ctx['next_id']
    for index, item in enumerate(items, 1):
        label = f'#{index}'
        if not isinstance(item, dict):
            result['C'].append({'label': label, 'item': item, 'reasons': ['オブジェクトではありません']})
            continue
        label = f'#{index}（Muse id {item.get("id")}）'
        reasons = [f'必須項目がありません: {k}' for k in REQUIRED if k not in item]
        reasons += [f'{k} が文字列ではありません' for k in ('title', 'url', 'category', 'description') if k in item and not isinstance(item[k], str)]
        reasons += [f'{k} が空です' for k in ('title', 'url', 'category') if isinstance(item.get(k), str) and not item[k].strip()]
        key, canonical, why = identify(item.get('url'))
        if not key:
            reasons.append(f'動画を識別できません: {why}')
        entry = {'label': label, 'item': item, 'key': key, 'canonical': canonical, 'reasons': reasons}
        if key and key in ctx['excluded']:
            entry['reasons'] = [f'除外リストに登録済み（{ctx["excluded"][key].get("reason", "理由の記録なし")}）']
            result['D'].append(entry)
            continue
        if key and key in seen_in_input:
            entry['reasons'] = reasons + [f'入力ファイル内で {seen_in_input[key]} と同じ動画です']
            result['C'].append(entry)
            continue
        if key:
            seen_in_input[key] = label
        if key and key in ctx['existing']:
            old = ctx['existing'][key]
            entry['existing'] = old
            diffs = [f'{k}: 既存「{old.get(k)}」／Muse「{item.get(k)}」' for k in ('title', 'category') if item.get(k) != old.get(k)]
            if diffs:
                entry['reasons'] = reasons + ['URLは同じですが内容が既存と異なります'] + diffs
                result['C'].append(entry)
            else:
                notes = []
                if item.get('description') != old.get('description'):
                    notes.append('説明文が既存と異なります（既存を優先し、変更しません）')
                if item.get('tags') != old.get('tags'):
                    notes.append(f'タグ差分（自動では変更しません）: 既存 {old.get("tags")} → Muse {item.get("tags")}')
                muse_uploader, uploader_errors, _ = check_uploader(item, item.get('url'))
                if uploader_errors:
                    notes.append('Museの投稿者情報が不正です（既存を優先し、変更しません）: ' + '・'.join(uploader_errors))
                elif muse_uploader and muse_uploader != old.get('uploader'):
                    notes.append(f'投稿者の差分（自動では変更しません）: 既存「{old.get("uploader") or "未登録"}」→ Muse「{muse_uploader}」')
                if item.get('pov_exception') != old.get('pov_exception'):
                    notes.append(f'特例掲載（pov_exception）の差分（自動では変更しません）: 既存 {old.get("pov_exception", "なし")} → Muse {item.get("pov_exception", "なし")}')
                if 'uploader_type' in item and item.get('uploader_type') != old.get('uploader_type'):
                    notes.append(muse_uploader_type_note(item))
                entry['notes'] = notes
                result['B'].append(entry)
            continue
        rules = ctx['rules']
        if rules is not None and isinstance(item.get('category'), str) and item['category'].strip() and item['category'].strip() not in rules['categories']:
            reasons.append(f'カテゴリー「{item["category"]}」は tagging-rules.md の定義（{"・".join(rules["categories"])}）にありません')
        reasons += check_pov_exception(item)
        tag_errors, tag_warnings, tag_human = check_tags(item, ctx['known_tags'], rules)
        uploader, uploader_errors, uploader_human = check_uploader(item, item.get('url'))
        tag_errors += uploader_errors
        tag_human += uploader_human
        entry['uploader'] = uploader
        if reasons or tag_errors:
            entry['reasons'] = reasons + tag_errors
            result['C'].append(entry)
            continue
        entry['warnings'] = tag_warnings
        entry['human'] = tag_human
        review = category_review(item, rules)
        entry['category_review'] = bool(review)
        entry['human'] += review
        type_note = muse_uploader_type_note(item)
        if type_note:
            entry['human'].append(type_note)
        if item.get('category') not in {v.get('category') for v in ctx['videos'] if isinstance(v, dict)}:
            if rules is not None:
                entry['human'].append(f'「{item.get("category")}」カテゴリーの最初の動画になります')
            else:
                entry['human'].append(f'新しいカテゴリー「{item.get("category")}」（トップに新しいセクションが増えます）')
        if canonical != item['url']:
            entry['human'].append(f'URLを正規化して登録します: {item["url"]} → {canonical}')
        entry['new_id'] = next_id
        next_id += 1
        result['A'].append(entry)
    return result


def new_record(entry):
    item = entry['item']
    # 既存データと同じキー順（アルファベット順）で作成
    record = {
        'category': item['category'].strip(),
        'description': item['description'].strip(),
        'id': entry['new_id'],
    }
    if item.get('pov_exception') is True:
        record['pov_exception'] = True  # 特例掲載（特例カテゴリーだけ。classify で確認済み）
    record |= {
        'tags': list(item['tags']),
        'title': item['title'].strip(),
    }
    if entry.get('uploader'):
        record['uploader'] = entry['uploader']  # 確認済みの投稿者だけ（任意）
    record['url'] = entry['canonical']
    return record


# ---------- 報告 ----------
def print_report(ctx, items, result, source):
    print('=' * 60)
    print(f'Muse取り込みプレビュー: {source}')
    print('=' * 60)
    print(f'現在の登録動画   : {len(ctx["videos"])}件')
    print(f'Museの入力動画   : {len(items)}件')
    print(f'A 新規追加候補   : {len(result["A"])}件')
    print(f'B 既存と重複     : {len(result["B"])}件')
    print(f'C 要確認         : {len(result["C"])}件')
    print(f'D 除外           : {len(result["D"])}件')
    if ctx['problems']:
        print('\n[!] 現在の videos.json の注意点')
        for p in ctx['problems']:
            print(f'  - {p}')
    print('\n' + rules_summary(ctx['rules']))
    sections = [('A', '新規追加候補（apply で追加されるのはこれだけ）'), ('C', '要確認（自動では追加しません）'), ('D', '除外（追加しません）'), ('B', '既存と重複（追加しません）')]
    for code, title in sections:
        if not result[code]:
            continue
        print(f'\n--- {code}. {title} ---')
        for e in result[code]:
            item = e['item'] if isinstance(e['item'], dict) else {}
            head = f'  {e["label"]}'
            if code == 'A':
                head += f' → 新ID {e["new_id"]}' + ('  【分類の確認が必要】' if e.get('category_review') else '')
            if code == 'B':
                head += f' = 既存 id {e["existing"].get("id")}'
            print(f'{head}  [{item.get("category", "?")}] {item.get("title", "(タイトルなし)")}')
            print(f'      URL: {item.get("url", "")}')
            if code == 'A':
                print(f'      タグ: {"・".join(item.get("tags", [])) or "（なし）"}')
                print(f'      投稿者: {e.get("uploader") or "未確認（登録しません）"}')
                if item.get('pov_exception') is True:
                    print('      特例掲載: 猫POV以外の映像を含む（pov_exception: true）')
            for r in e.get('reasons', []):
                print(f'      × {r}')
            for n in e.get('notes', []):
                print(f'      ・{n}')
            for w in e.get('warnings', []):
                print(f'      △ 機械チェック: {w}')
            for h in e.get('human', []):
                print(f'      ？ 人間の確認: {h}')
    if result['A']:
        review = [e['label'] for e in result['A'] if e.get('category_review')]
        if review:
            print(f'\n【分類の確認が必要な新規候補】{len(review)}件: {"、".join(review)}')
            print('  特例カテゴリー（保護猫・シェルター／猫カフェ）や猫POVに関わる候補です。分類はツールでは確定しません。承認の前に動画ページで確認してください。')
        print('\n※ タグや内容が映像と合っているかは、このツールでは確認できません（動画ページでの確認が必要です）。')
    print('\nこのプレビューでは videos.json を変更していません。')


# ---------- コマンド ----------
def cmd_preview(args):
    ctx = build_context()
    items = load_list(args.file, '入力JSON')
    result = classify(items, ctx)
    print_report(ctx, items, result, args.file)
    return 0


def cmd_apply(args):
    ctx = build_context()
    if ctx['problems']:
        print('[中止] 現在の videos.json に問題があるため取り込みません。先に解決してください。')
        for p in ctx['problems']:
            print(f'  - {p}')
        return 2
    items = load_list(args.file, '入力JSON')
    result = classify(items, ctx)
    print_report(ctx, items, result, args.file)
    if not result['A']:
        print('\n追加する新規動画はありません。videos.json は変更していません。')
        return 0
    if dump_like(ctx['videos'], ctx['text']) != ctx['text']:
        raise StopImport('videos.json の書式を保ったまま書き出せないため中止しました（手作業で整形されている可能性があります）')
    records = [new_record(e) for e in result['A']]
    updated = ctx['videos'] + records
    # 安全確認：既存動画が1件も変わっていない・IDが重複しない
    assert updated[:len(ctx['videos'])] == ctx['videos']
    all_ids = [v.get('id') for v in updated]
    if len(all_ids) != len(set(all_ids)):
        raise StopImport('IDが重複するため中止しました')
    BACKUPS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    backup = BACKUPS / f'videos-{stamp}.json'
    shutil.copy2(VIDEOS, backup)
    text = dump_like(updated, ctx['text'])
    fd, tmp = tempfile.mkstemp(dir=ROOT, suffix='.json')
    with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    os.replace(tmp, VIDEOS)
    # 書き込み後の再確認
    check, _ = load_json(VIDEOS, 'videos.json')
    if check[:len(ctx['videos'])] != ctx['videos'] or len(check) != len(updated):
        shutil.copy2(backup, VIDEOS)
        raise StopImport('書き込み後の確認に失敗したため、バックアップから元に戻しました')
    log = ctx['log'] + [{
        'date': datetime.date.today().isoformat(), 'source': Path(args.file).name,
        'added': [{'id': r['id'], 'url': r['url'], 'title': r['title']} for r in records],
    }]
    IMPORT_LOG.write_text(json.dumps(log, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(f'\n[完了] {len(records)}件を videos.json に追加しました（{len(ctx["videos"])}件 → {len(check)}件）。')
    print(f'       追加したID: {", ".join(str(r["id"]) for r in records)}')
    print(f'       バックアップ: {backup.relative_to(ROOT)}')
    return 0


def uploader_type_warnings(videos):
    """同じ投稿元で区分が食い違う動画を報告する（取り込みは止めない）。"""
    types = {}
    for v in videos:
        if isinstance(v, dict) and isinstance(v.get('uploader'), str) and v['uploader'].strip():
            types.setdefault(v['uploader'], {}).setdefault(v.get('uploader_type', '未確認'), []).append(v.get('id'))
    return [f'投稿元「{name}」の区分が動画によって違います: ' + '／'.join(f'{k}: id {ids}' for k, ids in kinds.items())
            for name, kinds in types.items() if len(kinds) > 1]


def cmd_check(args):
    ctx = build_context()
    print(f'videos.json: {len(ctx["videos"])}件 / 次に発行するID: {ctx["next_id"]}')
    print(rules_summary(ctx['rules']))
    videos = [v for v in ctx['videos'] if isinstance(v, dict)]
    categories = list(ctx['rules']['categories']) if ctx['rules'] else []
    categories += [c for c in dict.fromkeys(v.get('category') for v in videos) if c not in categories]
    print('カテゴリー別: ' + '／'.join(f'{c} {sum(v.get("category") == c for v in videos)}件' for c in categories))
    typed = [v for v in videos if v.get('uploader_type') in CONFIRMED_TYPES]
    print(f'投稿元の区分（確認済み）: {len(typed)}件' + (' — ' + '／'.join(
        f'{UPLOADER_TYPE_LABELS[k]} {sum(v.get("uploader_type") == k for v in typed)}件' for k in CONFIRMED_TYPES) if typed else '（ほかは未確認として表示）'))
    print(f'特例掲載（猫POV以外を含む）: {sum(v.get("pov_exception") is True for v in videos)}件')
    for w in uploader_type_warnings(videos):
        print(f'[△] {w}')
    if ctx['problems']:
        print('[!] 注意点:')
        for p in ctx['problems']:
            print(f'  - {p}')
        return 1
    print('問題は見つかりませんでした。')
    return 0


def cmd_set_uploader_type(args):
    """確認できた投稿元の区分を、その投稿元（uploader が完全に一致する動画すべて）に登録する。ほかの項目は変更しない。"""
    ctx = build_context()
    if ctx['problems']:
        print('[中止] 現在の videos.json に問題があるため変更しません。先に解決してください。')
        for p in ctx['problems']:
            print(f'  - {p}')
        return 2
    if dump_like(ctx['videos'], ctx['text']) != ctx['text']:
        raise StopImport('videos.json の書式を保ったまま書き出せないため中止しました（手作業で整形されている可能性があります）')
    name = args.uploader.strip()
    targets = [i for i, v in enumerate(ctx['videos']) if isinstance(v, dict) and v.get('uploader') == name]
    if not targets:
        raise StopImport(f'投稿者（uploader）が「{name}」の動画はありません（完全一致で探します。投稿者未確認の動画には登録できません）')
    if args.type == 'unverified':
        check = None
    elif args.type in CONFIRMED_TYPES:
        if not (args.basis and args.url):
            raise StopImport(f'区分「{args.type}」の登録には --basis と --url（確認したページ）が必要です')
        check = {'basis': args.basis, 'checked': args.checked or datetime.date.today().isoformat(), 'url': args.url.strip()}
        problems = check_uploader_check(check)
        if problems:
            raise StopImport('確認の記録に問題があります: ' + '・'.join(problems))
    else:  # general：確認の記録は任意
        check = None
    updated = []
    for i, v in enumerate(ctx['videos']):
        if i not in targets:
            updated.append(v)
            continue
        record = {k: val for k, val in v.items() if k not in ('uploader_type', 'uploader_check')}
        if args.type != 'unverified':
            record['uploader_type'] = args.type
            if check:
                record['uploader_check'] = dict(check)
        updated.append(dict(sorted(record.items())))  # 既存データと同じアルファベット順のキー
    # 安全確認：区分以外の項目・件数・順番が変わっていない
    strip = lambda v: {k: val for k, val in v.items() if k not in ('uploader_type', 'uploader_check')} if isinstance(v, dict) else v
    assert [strip(v) for v in updated] == [strip(v) for v in ctx['videos']]
    for i in targets:
        problems = check_uploader_type(updated[i])
        if problems:
            raise StopImport('登録内容に問題があります: ' + '・'.join(problems))
    label = '未確認（区分を削除）' if args.type == 'unverified' else UPLOADER_TYPE_LABELS[args.type]
    print(f'投稿元「{name}」の動画 {len(targets)}件 に区分「{label}」を設定します: id {", ".join(str(ctx["videos"][i].get("id")) for i in targets)}')
    if check:
        print(f'  確認方法: {CHECK_BASES[check["basis"]]}／確認日: {check["checked"]}／確認先: {check["url"]}')
    if updated == ctx['videos']:
        print('変更はありません。videos.json は変更していません。')
        return 0
    if not args.yes:
        print('\n確認だけ行いました（videos.json は変更していません）。登録するには --yes を付けて実行してください。')
        return 0
    BACKUPS.mkdir(parents=True, exist_ok=True)
    backup = BACKUPS / f'videos-{datetime.datetime.now().strftime("%Y%m%d-%H%M%S")}-uploader-type.json'
    shutil.copy2(VIDEOS, backup)
    fd, tmp = tempfile.mkstemp(dir=ROOT, suffix='.json')
    with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
        f.write(dump_like(updated, ctx['text']))
    os.replace(tmp, VIDEOS)
    check_data, _ = load_json(VIDEOS, 'videos.json')
    if check_data != updated:
        shutil.copy2(backup, VIDEOS)
        raise StopImport('書き込み後の確認に失敗したため、バックアップから元に戻しました')
    print(f'[完了] 登録しました。バックアップ: {backup.relative_to(ROOT)}')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description='Muse収集動画の取り込みツール')
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('preview', help='確認だけ（videos.json は変更しない）')
    p.add_argument('file')
    p.set_defaults(func=cmd_preview)
    p = sub.add_parser('apply', help='新規動画（A）だけを videos.json に追加')
    p.add_argument('file')
    p.set_defaults(func=cmd_apply)
    p = sub.add_parser('check', help='現在の videos.json を点検')
    p.set_defaults(func=cmd_check)
    p = sub.add_parser('set-uploader-type', help='確認できた投稿元の区分を登録（--yes がなければ確認だけ）')
    p.add_argument('--uploader', required=True, help='videos.json の uploader と完全に一致する投稿元名')
    p.add_argument('--type', required=True, choices=[*UPLOADER_TYPES, 'unverified'], help='unverified は区分を削除')
    p.add_argument('--basis', choices=list(CHECK_BASES), help='確認方法')
    p.add_argument('--url', help='確認した公式ページのURL（https）')
    p.add_argument('--checked', help='確認日 YYYY-MM-DD（省略時は今日）')
    p.add_argument('--yes', action='store_true', help='実際に videos.json を変更する')
    p.set_defaults(func=cmd_set_uploader_type)
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except StopImport as e:
        print(f'[中止] {e}')
        print('videos.json は変更していません。')
        return 2


if __name__ == '__main__':
    sys.exit(main())
