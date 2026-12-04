# CAT POV Library — 猫目線動画まとめ

猫の一人称視点（POV）動画を集めた動画ライブラリー。キャッチコピーは「猫の目線で世界をのぞこう」。

## サイト名の表記
- 正式名称は「CAT POV Library — 猫目線動画まとめ」。略称は従来どおり「CAT POV」。
- 画面のロゴは「CAT POV Library」、その下にサブタイトル「猫目線動画まとめ」とキャッチコピーを表示します（各HTMLの `.brand`）。
- 各ページの `<title>`・`meta description`・ロゴ・フッター・案内ページの冒頭には正式名称を使い、本文の2回目以降は略称「CAT POV」で構いません。
- リポジトリ名・GitHub PagesのURL・フォルダ名・変数名・CSSクラス名・localStorageのキー（`catpov:` で始まるもの）は、名称変更に合わせて変えません。

## ファイル構成
- `index.html`：画面
- `style.css`：見た目とスマートフォン対応
- `script.js`：JSON読み込み、検索、分類、再生
- `analytics.js`：アクセス解析（Google Analytics 4）の同意管理とイベント送信。全ページで読み込みます。利用者が許可した場合だけ計測します（下の「アクセス解析」参照）
- `videos.json`：動画情報（編集するのは主にここ）
- `about.html`・`copyright.html`・`privacy.html`・`removal.html`：案内ページ（このサイトについて／掲載・著作権について／プライバシーポリシー／削除・修正依頼）。フッターから移動できます。機能や外部サービスとの通信を変えたときは `privacy.html` も更新してください。
- `assets/`：SNS共有用の画像。`ogp-cat-pov-library.png` はOGP画像（下の「SNS共有（OGP）」参照）。`neeekowithcamera.jpg` はサイト運営者が用意した手描きの猫イラストのモノクロ版（最初のOGP画像の元画像。上書きしない）

## SNS共有（OGP・Xカード）
- 全5ページの `<head>` に、`canonical`・Open Graph（`og:`）・Xカード（`twitter:`）のタグを直接書いています（JavaScriptでは挿入しません）。
- 画像は全ページ共通で `assets/ogp-cat-pov-library.png`（1200×630px・PNG）。`og:image` は `https://kokkopiyo828001-art.github.io/cat-pov-sites/assets/ogp-cat-pov-library.png` の絶対URLで指定しています。
- 画像の構成：背景はサイトのクリーム色、左に色を塗った手描きの猫イラスト（首元にカメラ）、右に「CAT POV Library」「猫目線動画まとめ」「猫の目線で世界をのぞこう」。
- 現在の画像は、サイト運営者が用意した色付き版の完成画像（1424×748）を、縦横比を保ったまま 1200×630 に縮小したもの（2026年12月4日に差し替え。それまではモノクロ版 `neeekowithcamera.jpg` から作った画像）。
- トップページの `og:title` はサイト名、案内ページは各ページの `<title>` と同じ。`og:description` は、トップページはSNS向けの紹介文、案内ページは `meta description` と同じ。サイト名や紹介文を変えたときは、5ページのOGPタグも合わせて直してください。
- 画像を差し替えたときは、SNS側に古い画像が残ることがあります（各サービスのキャッシュ）。ファイル名を変えるか、各サービスのプレビュー確認ツールで再取得してください。
- 動画の共有URL（`#list?...` などのハッシュ付き）でも、SNSには共通の画像とトップページの情報が表示されます。

### 将来の改善候補
- 個別動画ごとのOGP（動画ごとのタイトル・サムネイル画像）は未実装です。今の画面はトップページ内のハッシュ（`#`）で切り替えているため、SNSのクローラーには動画ごとの情報が届きません。実装する場合は、動画ごとの静的ページ（例：`v/41.html`）を生成し、それぞれにOGPタグを書く方法が考えられます。その際は、投稿者のサムネイル画像を自サイトにコピーしない（権利者の画像を再配布しない）ことに注意します。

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
- トップ（カテゴリーから探す）：検索欄、「カテゴリーから探す／お気に入り」の切り替え（お気に入りは各カテゴリー見出しの肉球マークで登録）、カテゴリー別の動画（各4件まで）。
  - カテゴリーは `script.js` の `CATEGORY_ORDER`（`muse/tagging-rules.md` の6カテゴリー：散歩／冒険／室内／その他／保護猫・シェルター／猫カフェ）です。動画が0件のカテゴリーも表示し、カードの代わりに「準備中」の案内を出します。定義にないカテゴリー名の動画があれば、通常カテゴリーの後ろ（特例カテゴリーの前）に自動で追加されます。
  - 並び順：通常カテゴリー（散歩・冒険・室内・その他）は従来どおり未閲覧のカテゴリーが上（閲覧済みは最後に見てから長い順）。`SPECIAL_CATEGORIES`（特例カテゴリー：保護猫・シェルター → 猫カフェ）は閲覧履歴に関係なく常にその下（フッターの上）に置きます。お気に入り表示でも同じ順です。特例カテゴリーのセクションには `data-special="true"` が付きます（将来の独立エリア用の目印）。
  - 「保護猫・シェルター」の動画は、投稿元の区分（下の `uploader_type`）の優先度順に並べます（トップの4件と「すべて見る」の一覧）。同じ優先度の中では投稿元が交互になり、最初の4件はできるだけ異なる投稿元にします。同じ優先度の中の順番は、トップを開くたびに入れ替わります。
- 詳細リスト：「すべて見る」や検索で表示。カテゴリー・プラットフォーム（YouTube／TikTok）・キーワードを組み合わせて絞り込めます。
- お気に入りとカテゴリー閲覧履歴は、ブラウザの localStorage に保存されます（端末・ブラウザごと。`videos.json` には書き込みません）。

## アクセス解析（Google Analytics 4）

### 現在の状態：計測中（2026年12月4日に再開）
- `analytics.js` の `ANALYTICS_PAUSED = false`。2026年12月3日〜4日は一時停止していました。
- 同意の記録の版 `CONSENT_VERSION = 2`。停止前の同意（版 1）は引き継がず、全員に改めて確認の画面を表示します。版 1 の記録が残っているブラウザでは、その記録と `_ga` で始まるCookieをブラウザ内で削除してから確認します（Googleとの通信はありません）。

### 再び停止する手順
1. `analytics.js` の `ANALYTICS_PAUSED` を `true` にする。停止中は、同意済みの利用者が再訪問しても Googleタグを読み込まず、イベントも送りません（`track()` は何もしません）。同意パネルは表示せず、フッターの「アクセス解析の設定」は自動で非表示になります。サイトを開くと、同意の記録と `_ga` で始まるCookieをブラウザ内で削除します。
2. `privacy.html` の「アクセス解析（Google Analytics）」「ブラウザに保存する情報」「外部サービスとの通信」を停止中の説明に変え、改定日を更新する（Gitの履歴の `6f4be61` 時点の記載が参考になります）。
3. このREADMEの「現在の状態」を更新する。
4. 公開後、ブラウザの通信検査で Google への通信がないことを確認する。

### 停止後に再開する手順
1. `analytics.js` の `ANALYTICS_PAUSED` を `false` にする。停止前の同意を引き継がない場合は、`CONSENT_VERSION` を1つ上げる（古い版の記録とCookieは自動で削除され、全員に改めて確認します）。
2. `privacy.html` を計測している状態の説明に戻し、改定日を更新する（Gitの履歴の `b583a98` または今回の再開時点の記載が参考になります）。
3. このREADMEの「現在の状態」を更新する。
4. 公開後、ブラウザの通信検査で、許可するまで Google への通信がないこと・許可後に計測されること・撤回後に送信が止まることを確認する。

### 計測の仕組み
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
- `category`: `muse/tagging-rules.md` の6カテゴリーから選びます。保護猫カフェは「保護猫・シェルター」にし、「猫カフェ」はタグで表します。
- `pov_exception`: 任意。`true` だけ書けます。猫POV以外の映像（固定カメラ・360°カメラ・施設や活動の紹介映像など）を、特例カテゴリー（保護猫・シェルター／猫カフェ）に特例で掲載する動画に付けます（`muse/tagging-rules.md` の「0-1. 特例掲載」）。項目がない動画は従来どおり猫POVの動画として扱います。
  - サイトは、カード・一覧・再生画面に「猫POV以外の映像を含みます」と表示し、カード・行に `data-pov-exception="true"` を付けます（将来、特例動画だけを別デザインにしたり抜き出したりするための目印）。「今日の発見」には出しません。
  - 通常カテゴリーの動画に付いている場合は、データの誤りとしてサイトに表示しません（取り込みツールは「要確認」、`check` は問題として報告）。
  - 撮影方法は `description`（説明文）に書きます。元動画リンク・投稿者の表示は通常の動画と同じです。
- `uploader`: 任意。投稿元のアカウント名。YouTubeはチャンネル名、TikTokは `@ユーザーID` を入れます。**確認できたものだけ**を登録し、推測で入れないでください。省略した動画は「投稿者未確認」と表示されます（再生や元動画リンクは通常どおり使えます）。
  - 投稿アカウントを表す情報で、著作権者本人であることを保証するものではありません。
  - YouTubeのチャンネル名は、YouTube公式のoEmbed（`https://www.youtube.com/oembed?format=json&url=動画URL` の `author_name`）で確認できます。
  - TikTokの公式oEmbedは投稿者情報を返さないため、ツールでは確認できません。動画ページで確認できた場合だけ `@ユーザーID` を登録してください（表示名とユーザーIDを混同しないでください）。
- `uploader_type`・`uploader_check`: 任意。投稿元の保護活動の区分と、その確認の記録です（`muse/tagging-rules.md` の「6. 投稿元の区分」）。項目がない動画は「未確認」として通常どおり表示されます。
  - `uploader_type`：`shelter`（シェルター運営・優先度1）／`rescue_group`（保護団体・2）／`individual_rescuer`（個人で保護活動・3）／`cafe_operator`（猫カフェ運営・4）／`general`（一般投稿者・4）。未確認なら項目を書きません（優先度4）。
  - `cafe_operator` は、猫カフェの運営者自身の投稿を、第三者の紹介動画と区別するための区分です（優先表示はしません）。施設を紹介しただけの第三者には区分を登録しません。
  - `shelter`・`rescue_group`・`individual_rescuer`・`cafe_operator` には `uploader_check`（`basis`：確認方法、`checked`：確認日、`url`：確認した公式ページ）が必要です。記録がそろっていない場合や、`uploader` がない動画では、サイトは未確認として扱います（区分を表示せず、優先もしません）。
  - 動画カード・一覧・再生画面の投稿者の横に「シェルター運営」「保護団体」「個人で保護活動」「猫カフェ運営」と表示します。「認証済み」のような表現は使いません。`uploader_check.url` は将来、団体の公式ページへのリンクに使えるよう記録しています（現在は表示しません）。
  - 手で書かず、`python tools/muse_import.py set-uploader-type` で登録してください（下記）。

```json
{
  "category": "保護猫・シェルター",
  "description": "動画の説明",
  "id": 99,
  "tags": ["猫カフェ", "猫同士の交流"],
  "title": "動画のタイトル",
  "uploader": "確認できたチャンネル名",
  "uploader_check": { "basis": "official_website", "checked": "2026-12-03", "url": "https://example.org/about" },
  "uploader_type": "rescue_group",
  "url": "https://www.youtube.com/watch?v=XXXXXXXXXXX"
}
```
（形式の説明用の架空の値です）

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
python tools/muse_import.py check                                ← 今の videos.json を点検（カテゴリー別の件数も表示）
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
- **特例カテゴリー（保護猫・シェルター／猫カフェ）と猫POV**：カテゴリーがこの2つの動画、タイトル・説明文・タグに「保護猫」「シェルター」「譲渡」「rescue」「猫カフェ」などの言葉がある動画、説明文に「固定カメラ」「360°」「全天球」など猫POV以外を示す言葉がある動画は、プレビューで「【分類の確認が必要】」と表示し、確認する点（施設・活動との関係、運営者自身か第三者か、撮影方法）を「人間の確認」に出します。ツールは分類を自動で決めたり変えたりしません。
- `pov_exception`（特例掲載）は `true` だけ・特例カテゴリーだけに付けられます。それ以外は「要確認」になります。Museのデータに無い場合は、元のJSONを書き換えず、承認済みの候補だけを別ファイル（例：`muse/inbox/〜-approved.json`）にまとめて、そこで付けてから `apply` します。
- Museのデータに `uploader_type`（投稿元の区分）が入っていても登録しません（提案として表示するだけ）。

### 保護団体・シェルターの動画を追加するとき
1. いつもどおり Muse のJSONを `preview` し、分類の確認点（施設・活動との関係、撮影方法、権利関係）を動画ページで確認してから `apply` する。
2. 投稿元の公式プロフィール・公式Webサイト・活動紹介ページで、シェルター運営・保護団体・個人の保護活動のどれに当たるかを確認する。確認できなければここで終わり（未確認のまま表示されます）。
3. 区分を登録する。まず `--yes` なしで対象の動画を確認し、問題なければ `--yes` を付けて実行します。投稿者（`uploader`）が完全に一致する動画すべてに登録されます。
   ```
   python tools/muse_import.py set-uploader-type --uploader "チャンネル名" --type rescue_group --basis official_website --url https://（確認したページ）
   python tools/muse_import.py set-uploader-type --uploader "チャンネル名" --type rescue_group --basis official_website --url https://（確認したページ） --yes
   ```
   - `--type`：`shelter`／`rescue_group`／`individual_rescuer`／`cafe_operator`／`general`／`unverified`（区分を削除）
   - `--basis`：`official_profile`（公式プロフィール）／`official_website`（公式Webサイト）／`activity_page`（活動紹介ページ）
   - `--checked`：確認日（省略時は今日）
   - 区分と確認の記録以外の項目は変更しません。変更前に `muse/backups/` へバックアップを保存します。
4. `python tools/muse_import.py check` で問題がないことを確認し、サイトで表示順と区分の表示を確認してから commit・push する。
- 確認先には公開されている公式ページだけを使い、個人の氏名・住所・連絡先などは記録しないでください。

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
    "tags": ["行動観察"]
  }
]
```

## 別AIに依頼する文例
「猫の視点に近い動画を集め、`videos.json` に追加できるJSON配列として出力してください。各動画に `id`（重複なしの数字）, `title`, `url`, `category`, `description`, `tags` を付けてください。投稿者を確認できた場合だけ `uploader`（YouTubeはチャンネル名、TikTokは `@ユーザーID`）を付け、確認できない場合は `uploader` を省略してください。投稿者名を推測で作らないでください。公開されている本物の動画URLのみを使用し、架空のURLを作らないでください。動画URLと内容の一致を確認してください。JSON以外の文章を付けないでください。」

猫カフェ・保護猫の動画も集めてもらう場合は、次を付け加えます。
「カテゴリー『猫カフェ』『保護猫・シェルター』に限り、猫POV以外の動画（猫の高さの固定カメラ、360°カメラ、施設や保護活動の紹介映像）も候補にしてかまいません。その場合は `pov_exception: true` を付け、`description` に撮影方法と、撮影された施設・団体の名前（動画の説明文や公式情報で確認できたもの）を書いてください。投稿者が施設・団体の運営者自身か、紹介した第三者かが分かれば説明文に書いてください。保護猫出身の猫が家庭で暮らしているだけの動画は『保護猫・シェルター』にしないでください。」
