#!/usr/bin/env python3
"""Muse が収集した動画JSONを videos.json に安全に取り込むツール（標準ライブラリのみ）。

使い方（リポジトリのルートで実行）:
  python tools/muse_import.py preview muse/inbox/<ファイル名>.json   # 確認だけ。videos.json は変更しない
  python tools/muse_import.py apply   muse/inbox/<ファイル名>.json   # 承認後に新規動画だけを追加
  python tools/muse_import.py check                                  # 現在の videos.json の点検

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
    categories = [m.group(1).strip() for line in sections.get('0', []) for m in [re.match(r'^-\s*\*\*(.+?)\*\*\s*[：:]', line)] if m]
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
                entry['notes'] = notes
                result['B'].append(entry)
            continue
        rules = ctx['rules']
        if rules is not None and isinstance(item.get('category'), str) and item['category'].strip() and item['category'].strip() not in rules['categories']:
            reasons.append(f'カテゴリー「{item["category"]}」は tagging-rules.md の定義（{"・".join(rules["categories"])}）にありません')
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
        if item.get('category') not in {v.get('category') for v in ctx['videos'] if isinstance(v, dict)}:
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
                head += f' → 新ID {e["new_id"]}'
            if code == 'B':
                head += f' = 既存 id {e["existing"].get("id")}'
            print(f'{head}  [{item.get("category", "?")}] {item.get("title", "(タイトルなし)")}')
            print(f'      URL: {item.get("url", "")}')
            if code == 'A':
                print(f'      タグ: {"・".join(item.get("tags", [])) or "（なし）"}')
                print(f'      投稿者: {e.get("uploader") or "未確認（登録しません）"}')
            for r in e.get('reasons', []):
                print(f'      × {r}')
            for n in e.get('notes', []):
                print(f'      ・{n}')
            for w in e.get('warnings', []):
                print(f'      △ 機械チェック: {w}')
            for h in e.get('human', []):
                print(f'      ？ 人間の確認: {h}')
    if result['A']:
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


def cmd_check(args):
    ctx = build_context()
    print(f'videos.json: {len(ctx["videos"])}件 / 次に発行するID: {ctx["next_id"]}')
    print(rules_summary(ctx['rules']))
    if ctx['problems']:
        print('[!] 注意点:')
        for p in ctx['problems']:
            print(f'  - {p}')
        return 1
    print('問題は見つかりませんでした。')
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
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except StopImport as e:
        print(f'[中止] {e}')
        print('videos.json は変更していません。')
        return 2


if __name__ == '__main__':
    sys.exit(main())
