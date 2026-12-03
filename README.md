# CAT POV — 猫目線の動画ギャラリー

## ファイル構成
- `index.html`：画面
- `style.css`：見た目とスマートフォン対応
- `script.js`：JSON読み込み、検索、分類、再生
- `analytics.js`：アクセス解析（Google Analytics 4）の同意管理とイベント送信。全ページで読み込みます（下の「アクセス解析」参照）
- `videos.json`：動画情報（編集するのは主にここ）
- `about.html`・`copyright.html`・`privacy.html`・`removal.html`：案内ページ（このサイトについて／掲載・著作権について／プライバシーポリシー／削除・修正依頼）。フッターから移動できます。機能や外部サービスとの通信を変えたときは `privacy.html` も更新してください。

## 使い始める
### GitHub Pagesで公開する（推奨）
1. GitHubで公開リポジトリ（例：`cat-pov-site`）を作成。
2. この4ファイルをリポジトリの一番上（ルート）にアップロード。
3. `Settings` → `Pages` → `Build and deployment` → `Deploy from a branch` を選択。
4. Branch を `main`、フォルダを `/(root)` にして Save。
5. GitHub Pagesに表示されるURLを開く。

注意：GitHub Pagesの公開サイトは誰でも閲覧できます。動画URLなど秘密にしたい内容は載せないでください。

### パソコンでローカル表示
ダブルクリックで `index.html` を開くと、ブラウザーのセキュリティ制限により `videos.json` を読み込めない場合があります。
Pythonがインストール済みなら、このフォルダでターミナルを開き `python -m http.server 8000` を実行し、ブラウザーで `http://localhost:8000` にアクセスしてください。

## 画面構成
- トップ（カテゴリーから探す）：検索欄、「カテゴリーから探す／お気に入り」の切り替え（お気に入りは各カテゴリー見出しの肉球マークで登録）、カテゴリー別の動画（各4件まで）。カテゴリーは `videos.json` から自動生成され、未閲覧のカテゴリーが上に表示されます。
- 詳細リスト：「すべて見る」や検索で表示。カテゴリー・プラットフォーム（YouTube／TikTok）・キーワードを組み合わせて絞り込めます。
- お気に入りとカテゴリー閲覧履歴は、ブラウザの localStorage に保存されます（端末・ブラウザごと。`videos.json` には書き込みません）。

## アクセス解析（Google Analytics 4）
- 測定ID：`G-3X0RTR0NWF`（`analytics.js` の `MEASUREMENT_ID`）。Googleタグ（gtag.js）を使い、Google Tag Manager は使いません。
- **利用者が同意パネルで「許可する」を選んだ場合だけ** Googleタグを読み込みます。未選択・「許可しない」・localStorage が使えない環境では、Googleへの通信は一切発生しません。同意前の操作をあとから送ることもしません。
- 選択は localStorage の `catpov:analytics-consent:v1` に保存します（お気に入り等の `catpov:prefs:v1` とは別）。フッターの「アクセス解析の設定」（`data-analytics-settings` を付けたボタン）から変更できます。撤回するとその時点から送信を止め、`_ga` で始まるCookieを削除します（送信済みのデータは消えません）。
- `allow_google_signals: false`、`allow_ad_personalization_signals: false`、広告関連の同意は常に `denied`。ユーザーIDは使いません。解析用Cookieの有効期限は約13か月。
- このGoogleタグは `gtag/js?id=` の読み込みだけで自動設定され、ページ内の `gtag('config', …)` の指定は無視されます（タグ設定「ページ上の設定の重複インスタンスを無視する」）。そのため設定は `gtag('set', …)` で渡しています（実際の通信で反映を確認済み）。
- **page_view** はGoogleタグが読み込み時に自動で1回送ります（このタグでは `send_page_view: false` でも止まらないため、独自の page_view は送りません）。GoogleタグはURLの `#` 以降を送らないため、`#list?q=…` に入る検索語句は送信されません。さらに、タグを読み込む前に `utm_*` 以外のクエリ（`?〜`）をアドレスから取り除きます。
- イベントの送信は `window.catpovAnalytics.track()`（`script.js` では `track()`）に一本化しています。`analytics.js` の `EVENTS` に書いたイベント名・パラメーターしか送れません。タイトル・投稿者名・動画URL・検索語句は送りません。
- `privacy.html` の「アクセス解析（Google Analytics）」は、この実装と一致させてください。イベントや送る情報を変えたときは必ず更新します。

| イベント | 目的 | 発火条件 | パラメーター |
|---|---|---|---|
| `video_open` | 人気動画の把握 | 動画カード・一覧の行を押して再生画面を開いたとき（実際の再生開始ではない） | `video_id`（videos.json の `id`、文字列）、`platform`（YouTube／TikTok）、`category`、`section` |
| `category_open` | 人気カテゴリーの把握 | 「すべて見る」または詳細一覧のカテゴリーボタンでカテゴリーの一覧を開いたとき（同じカテゴリーを開き直したとき・スクロールで表示されただけのときは送らない） | `category` |
| `search_used` | 検索の利用状況 | 検索欄の入力が1.5秒止まったとき、またはEnter・入力欄を離れたとき。同じ語句では1回だけ | `result_count`（結果の件数。語句は送らない） |
| `discovery_shuffle` | 今日の発見の利用状況 | 「別の動画を発見する」を押したとき | なし |
| `video_outbound_click` | 元動画への移動 | カード・一覧の「元動画を見る」、再生画面の「YouTubeで見る／TikTokで見る」を押したとき | `video_id`、`platform`、`category`、`link_location`（card／list／player） |

`section` の値：`discovery`（今日の発見）、`category_top`（トップのカテゴリー一覧）、`favorites_top`（お気に入り表示）、`category_list`（カテゴリーの詳細一覧）、`search_results`（検索結果）、`all_list`（すべての動画）。

GA4管理画面の「カスタム定義」に、イベントスコープのカスタムディメンションとして `video_id`・`platform`・`category`・`section`・`link_location` を、カスタム指標として `result_count` を登録するとレポートで使えます。拡張計測機能は「離脱クリック」「サイト内検索」「動画エンゲージメント」「フォームの操作」「ファイルのダウンロード」と、ページビューの詳細設定「ブラウザの履歴イベントに基づくページの変更」をオフにしてください（独自イベントとの二重計測や、動画URLなどの送信を防ぐため）。

## 動画を追加する
`videos.json` の配列に次のオブジェクトを追加します。**最後以外のオブジェクトにはカンマが必要**です。

```json
{
  "id": 3,
  "title": "動画のタイトル",
  "url": "https://www.youtube.com/watch?v=XXXXXXXXXXX",
  "category": "室内",
  "description": "動画の説明",
  "tags": ["室内", "日常"]
}
```

- `url`: YouTubeの通常URL、`youtu.be` の短縮URL、YouTube Shorts URL、TikTokの動画ページURL（`/video/数字`）に対応。
- `category`: 同じカテゴリー名の動画は同じ絞り込みボタンにまとまります。
- `tags`: 検索対象になります。
- `thumbnail`: 任意。HTTPSの画像URL。省略時はYouTubeの公式サムネイルを表示します。
- `uploader`: 任意。投稿元のアカウント名。YouTubeはチャンネル名、TikTokは `@ユーザーID` を入れます。**確認できたものだけ**を登録し、推測で入れないでください。省略した動画は「投稿者未確認」と表示されます（再生や元動画リンクは通常どおり使えます）。
  - 投稿アカウントを表す情報で、著作権者本人であることを保証するものではありません。
  - YouTubeのチャンネル名は、YouTube公式のoEmbed（`https://www.youtube.com/oembed?format=json&url=動画URL` の `author_name`）で確認できます。
  - TikTokの公式oEmbedは投稿者情報を返さないため、ツールでは確認できません。動画ページで確認できた場合だけ `@ユーザーID` を登録してください（表示名とユーザーIDを混同しないでください）。
- 動画カードと再生画面には、投稿者と「元動画を見る」（新しいタブで元のYouTube・TikTokページを開くリンク）を表示します。再生画面では元動画のURLを表示し、コピーできます。
- TikTokのサムネイルは自動取得です。URLを追加するだけで、表示時にTikTok公式oEmbedへサムネイルURLを問い合わせ、返ってきた場合だけ表示します。返らない場合は代替画像（🐈＋TikTok表示）になります（2026年12月時点ではTikTokがサムネイルURLを返さないため、代替画像になります）。
  - TikTokのサムネイルURLは期限付きのため、`thumbnail` にコピーして保存しないでください。
  - 画像の読み込みに失敗した場合も代替画像に切り替わり、再生はそのまま利用できます。
- YouTubeまたはTikTokが埋め込みを拒否している動画は、元サイトへのリンクから視聴してください。
- 例として入れた2本は公開検索で見つかった動画です。公開前に内容・埋め込み可否・リンク切れをご確認ください。

## Museの動画をまとめて取り込む

Museが出力したJSON（`id` `title` `url` `category` `description` `tags` の配列。`uploader` は任意）を、既存の動画を壊さずに追加するためのツールです。

### いちばん簡単な手順（Claude Codeに任せる）
1. MuseのJSONファイルを `muse/inbox/` フォルダに保存する（例：`muse/inbox/muse-2026-12-05.json`）。
2. Claude Codeに「Museの新しい動画を取り込んで」と伝える。
3. Claude Codeがプレビュー結果（新規・重複・要確認・除外の件数と一覧）を報告する。この時点では `videos.json` もGitHubも変わりません。
4. 内容を確認し、問題なければ「取り込みを承認します」と伝える。
5. Claude Codeが新規動画だけを追加し、動作確認後にGitHubへ反映します。

### 自分でコマンドを実行する場合
リポジトリのフォルダでターミナルを開き、次を実行します。

```
python tools/muse_import.py preview muse/inbox/ファイル名.json   ← 確認だけ（何も変更しない）
python tools/muse_import.py apply   muse/inbox/ファイル名.json   ← 新規動画だけを追加
python tools/muse_import.py check                                ← 今の videos.json を点検
```

### 分類の意味
| 分類 | 内容 | 扱い |
|---|---|---|
| A 新規 | 既存にない動画 | `apply` で追加される（これだけが追加対象） |
| B 重複 | 既存と同じ動画 | 追加しない。タグや説明文の違いは報告だけで、既存を書き換えない |
| C 要確認 | 形式やタグの誤り、動画を特定できないURL、同じURLでタイトル・カテゴリーが違う など | 追加しない。直してから取り込み直す |
| D 除外 | `muse/excluded-videos.json` に記録した削除済みの動画 | 追加しない |

- 同じ動画かどうかは、IDではなく **動画URLから取り出した動画ID** で判定します（YouTubeの通常URL・短縮URL・Shorts、TikTokの余分なパラメーター付きURLも同じ動画と判定）。TikTokの短縮URL（`vm.tiktok.com`）などは同一性を判断できないため「要確認」になります。
- 新しい動画には、これまで使ったことのないIDを自動で付けます（削除済みの動画のIDや、過去に取り込んだIDは再利用しません）。MuseのIDは使いません。
- 追加前に `muse/backups/` へバックアップを保存し、取り込みの記録を `muse/import-log.json` に残します。
- 同じJSONを何度取り込んでも、二重に登録されません。
- 動画を一覧から削除したときは、再登録を防ぐため `muse/excluded-videos.json` に記録してください。
- `muse/tagging-rules.md` があると、その内容（カテゴリーの定義・推奨タグ一覧・表記ゆれの統一表・使わないタグ）を読み込んで検証します。定義外のカテゴリー、使わないタグ、統一前の表記は「要確認」、推奨タグ一覧にないタグや「首輪カメラ」の装着確認は「人間の確認」として表示します。ルールを変更すると次回のプレビューから自動で反映されます。タグが映像と合っているかは、ツールでは判断できないため人間が確認します。
- `uploader`（投稿者）は任意項目です。ない動画や空の動画は「投稿者未確認」として登録されます（`uploader` のない古い形式のJSONもそのまま取り込めます）。文字列でない・改行を含む・100文字を超えるなどの不正な形式は「要確認」になります。TikTokで `@` のない名前（表示名の可能性）や、URLのユーザーIDと違う場合は「人間の確認」に表示します。重複動画の投稿者名が既存と違っても、報告するだけで既存は書き換えません。
- `muse/inbox/` のJSONとバックアップはGitHubに公開されません（`.gitignore` で除外）。

### Museに渡すJSONの形式（投稿者つきの例）
以下の名前やURLは形式の説明用の架空の値です。実際のデータには使わないでください。

```json
[
  {
    "id": 1,
    "title": "動画のタイトル（元動画のタイトル）",
    "url": "https://www.youtube.com/watch?v=XXXXXXXXXXX",
    "category": "冒険",
    "description": "動画の内容の説明",
    "tags": ["首輪カメラ", "屋外", "探検"],
    "uploader": "確認できたチャンネル名"
  },
  {
    "id": 2,
    "title": "動画のタイトル",
    "url": "https://www.tiktok.com/@example_user/video/0000000000000000000",
    "category": "散歩",
    "description": "動画の内容の説明",
    "tags": ["屋外", "ショート"],
    "uploader": "@example_user"
  },
  {
    "id": 3,
    "title": "投稿者を確認できなかった動画",
    "url": "https://www.youtube.com/watch?v=YYYYYYYYYYY",
    "category": "室内",
    "description": "動画の内容の説明",
    "tags": ["猫カフェ"]
  }
]
```

## 別AIに依頼する文例
「猫の視点に近い動画を集め、`videos.json` に追加できるJSON配列として出力してください。各動画に `id`（重複なしの数字）, `title`, `url`, `category`, `description`, `tags` を付けてください。投稿者を確認できた場合だけ `uploader`（YouTubeはチャンネル名、TikTokは `@ユーザーID`）を付け、確認できない場合は `uploader` を省略してください。投稿者名を推測で作らないでください。公開されている本物の動画URLのみを使用し、架空のURLを作らないでください。動画URLと内容の一致を確認してください。JSON以外の文章を付けないでください。」
