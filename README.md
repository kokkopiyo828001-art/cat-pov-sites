# CAT POV — 猫目線の動画ギャラリー

## ファイル構成
- `index.html`：画面
- `style.css`：見た目とスマートフォン対応
- `script.js`：JSON読み込み、検索、分類、再生
- `videos.json`：動画情報（編集するのは主にここ）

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
- トップ（カテゴリーから探す）：検索欄、「カテゴリーから探す／★お気に入り」の切り替え、カテゴリー別の動画（各4件まで）。カテゴリーは `videos.json` から自動生成され、未閲覧のカテゴリーが上に表示されます。
- 詳細リスト：「すべて見る」や検索で表示。カテゴリー・プラットフォーム（YouTube／TikTok）・キーワードを組み合わせて絞り込めます。
- お気に入りとカテゴリー閲覧履歴は、ブラウザの localStorage に保存されます（端末・ブラウザごと。`videos.json` には書き込みません）。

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
- TikTokのサムネイルは自動取得です。URLを追加するだけで、表示時にTikTok公式oEmbedへサムネイルURLを問い合わせ、返ってきた場合だけ表示します。返らない場合は代替画像（🐈＋TikTok表示）になります（2026年12月時点ではTikTokがサムネイルURLを返さないため、代替画像になります）。
  - TikTokのサムネイルURLは期限付きのため、`thumbnail` にコピーして保存しないでください。
  - 画像の読み込みに失敗した場合も代替画像に切り替わり、再生はそのまま利用できます。
- YouTubeまたはTikTokが埋め込みを拒否している動画は、元サイトへのリンクから視聴してください。
- 例として入れた2本は公開検索で見つかった動画です。公開前に内容・埋め込み可否・リンク切れをご確認ください。

## 別AIに依頼する文例
「猫の視点に近い動画を集め、`videos.json` に追加できるJSON配列として出力してください。各動画に `id`（重複なしの数字）, `title`, `url`, `category`, `description`, `tags` を付けてください。公開されている本物の動画URLのみを使用し、架空のURLを作らないでください。動画URLと内容の一致を確認してください。JSON以外の文章を付けないでください。」
