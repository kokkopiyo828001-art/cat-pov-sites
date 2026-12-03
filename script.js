'use strict';
const ALL = '';          // 絞り込みなし
const TOP_LIMIT = 4;     // トップの各カテゴリーで表示する件数
const PAGE_SIZE = 60;    // 詳細リストで一度に表示する件数
// カテゴリーの定義（muse/tagging-rules.md の「0. カテゴリーの定義」と同じ。絞り込みボタンもこの順）。動画が0件でもカテゴリーとして表示する
const CATEGORY_ORDER = ['散歩', '冒険', '室内', 'その他', '保護猫・シェルター', '猫カフェ'];
// 特例カテゴリー（猫POV以外の映像も特例で掲載できる）。トップでは通常カテゴリーの下（フッターの上）にこの順で置き、上へは移動しない
const SPECIAL_CATEGORIES = ['保護猫・シェルター', '猫カフェ'];
const POV_EXCEPTION_NOTE = '猫POV以外の映像を含みます';
// 投稿元の区分で並べるカテゴリー
const RESCUE_CATEGORY = '保護猫・シェルター';
// 投稿元の区分（videos.json の uploader_type。任意）。rank が小さいほど「保護猫・シェルター」で先に表示する。
// 確認の記録（uploader_check）がそろっていない区分は、未確認（rank 4・表示なし）として扱う
const UPLOADER_TYPES = {
  shelter: { rank: 1, label: 'シェルター運営' },
  rescue_group: { rank: 2, label: '保護団体' },
  individual_rescuer: { rank: 3, label: '個人で保護活動' },
  cafe_operator: { rank: 4, label: '猫カフェ運営' }, // 施設運営者自身の投稿（第三者の紹介動画と区別する表示。優先表示の対象外）
};
const UNCONFIRMED_RANK = 4;
const CHECK_BASES = ['official_profile', 'official_website', 'activity_page'];
const state = {
  videos: [], byCategory: new Map(), categories: [], platforms: [],
  view: 'top', topMode: 'all', order: [],           // トップ表示
  arranged: new Map(),                              // カテゴリーごとの表示順（保護猫・シェルターは投稿元の区分順）
  query: '', category: ALL, platform: ALL,          // 詳細リストの条件
  results: [], shown: 0,
  discover: [],                                     // 今日の発見に表示中の動画
  current: null                                     // 再生画面で開いている動画
};
const $ = (selector) => document.querySelector(selector);
const status = $('#status');
const search = $('#search');
const categories = $('#categories');
const modal = $('#player-modal');
const player = $('#player-content');
let previousFocus = null;

function videoInfo(url) {
  try {
    const u = new URL(url);
    const host = u.hostname.toLowerCase();
    if (host === 'youtu.be' || host === 'www.youtu.be') {
      const id = u.pathname.split('/').filter(Boolean)[0];
      if (/^[a-zA-Z0-9_-]{11}$/.test(id)) return { platform: 'YouTube', id, embed: `https://www.youtube-nocookie.com/embed/${id}` };
    }
    if (['youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com', 'youtube-nocookie.com', 'www.youtube-nocookie.com'].includes(host)) {
      const id = u.searchParams.get('v') || u.pathname.match(/^\/(?:shorts|embed|live)\/([a-zA-Z0-9_-]{11})/)?.[1];
      if (id && /^[a-zA-Z0-9_-]{11}$/.test(id)) return { platform: 'YouTube', id, embed: `https://www.youtube-nocookie.com/embed/${id}` };
    }
    if (['tiktok.com', 'www.tiktok.com', 'm.tiktok.com'].includes(host)) {
      const id = u.pathname.match(/\/video\/(\d+)/)?.[1];
      if (id) return { platform: 'TikTok', id, embed: `https://www.tiktok.com/player/v1/${id}` };
    }
    if (u.protocol === 'https:' || u.protocol === 'http:') return { platform: '外部サイト', id: null, embed: null };
  } catch { /* 不正なURLは無効化 */ }
  return { platform: '不明', id: null, embed: null };
}

function element(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text != null) el.textContent = text;
  return el;
}

function button(className, text, onClick) {
  const b = element('button', className, text);
  b.type = 'button';
  if (onClick) b.addEventListener('click', onClick);
  return b;
}

// カテゴリーごとの色・アイコンを CSS で付けるための目印（data-category）
function setCategory(el, category) {
  if (category) el.dataset.category = category; else delete el.dataset.category;
  return el;
}

/* ---------- アクセス解析（analytics.js。許可がない・読み込めない場合は何もしない） ---------- */
// 送るのは CAT POV の動画ID（videos.json の id）・プラットフォーム・カテゴリーだけ。タイトル・投稿者名・URLは送らない
function track(name, params) {
  try { window.catpovAnalytics?.track(name, params); } catch { /* 計測の失敗でサイトを止めない */ }
}
const videoParams = (v) => ({ video_id: v.id == null ? '' : String(v.id), platform: v.platform, category: v.category });

/* ---------- 投稿者・元動画リンク ---------- */
// 元動画リンクに使うのは videos.json のURLのみ。http(s) 以外（javascript: など）はリンクにしない
function safeVideoUrl(url) {
  try {
    const u = new URL(url);
    return u.protocol === 'https:' || u.protocol === 'http:' ? url : '';
  } catch { return ''; }
}

const uploaderLabel = (v) => (v.platform === 'TikTok' ? '投稿者' : 'チャンネル');
const watchLabel = (v) => (v.platform === 'YouTube' || v.platform === 'TikTok' ? `${v.platform}で見る` : '元のサイトで見る');

const uploaderTypeLabel = (v) => (v.uploaderType ? UPLOADER_TYPES[v.uploaderType].label : '');
const UPLOADER_TYPE_NOTE = '投稿元の公式プロフィールなどの公開情報でCAT POVが確認した区分です（団体の認可や活動内容を保証するものではありません）';

// 「YouTube｜チャンネル名」。投稿者を確認できていない動画は「投稿者未確認」。確認済みの保護活動の区分があれば「保護団体」などを添える
function uploaderLine(v) {
  const line = element('span', 'video-uploader' + (v.uploader ? '' : ' is-unknown'));
  line.title = `${v.platform}｜${v.uploader ? `${uploaderLabel(v)}：${v.uploader}` : '投稿者未確認'}${v.uploaderType ? `（${uploaderTypeLabel(v)}）` : ''}`;
  line.append(element('span', 'uploader-platform', v.platform), element('span', 'uploader-name', v.uploader || '投稿者未確認'));
  if (v.uploaderType) { // 区分は投稿者名の下の行に置く（幅の狭いカードでも投稿者名を隠さない）
    const badge = element('span', 'uploader-type', uploaderTypeLabel(v));
    badge.title = UPLOADER_TYPE_NOTE;
    const row = element('span', 'uploader-type-row');
    row.append(badge);
    line.classList.add('has-type');
    line.append(row);
  }
  return line;
}

function sourceLink(v, linkLocation) {
  const href = safeVideoUrl(v.url);
  if (!href) return element('span', 'source-link is-disabled', '元動画リンクなし');
  const a = element('a', 'source-link', '元動画を見る');
  a.href = href;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  a.setAttribute('aria-label', `「${v.title}」の元動画を${v.platform}で見る（新しいタブで開きます）`);
  a.addEventListener('click', () => track('video_outbound_click', { ...videoParams(v), link_location: linkLocation }));
  return a;
}

/* ---------- 閲覧履歴・お気に入り（localStorage。使えない環境ではページ表示中だけ保持） ---------- */
const STORE_KEY = 'catpov:prefs:v1';
const prefs = loadPrefs();

function loadPrefs() {
  try {
    const data = JSON.parse(localStorage.getItem(STORE_KEY) || '{}');
    const favorites = Array.isArray(data.favorites) ? data.favorites.filter(c => typeof c === 'string') : [];
    const viewed = {};
    if (data.viewed && typeof data.viewed === 'object') {
      for (const [c, t] of Object.entries(data.viewed)) if (Number.isFinite(t)) viewed[c] = t;
    }
    return { favorites, viewed };
  } catch { return { favorites: [], viewed: {} }; }
}

function savePrefs() {
  try { localStorage.setItem(STORE_KEY, JSON.stringify(prefs)); } catch { /* 保存できなくてもサイトは利用可能 */ }
}

function markViewed(category) {
  if (!category) return;
  prefs.viewed[category] = Date.now();
  savePrefs();
}

const isFavorite = (category) => prefs.favorites.includes(category);

function toggleFavorite(category) {
  prefs.favorites = isFavorite(category) ? prefs.favorites.filter(c => c !== category) : [...prefs.favorites, category];
  savePrefs();
}

function shuffle(list) {
  const a = [...list];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

// 通常カテゴリー：未閲覧（ランダム）→ 閲覧済み（最後に見てから長い順）。全て閲覧済みのときは古さにランダムな重みを掛けて偏りを防ぐ。
// 特例カテゴリー（保護猫・シェルター → 猫カフェ）は閲覧履歴に関係なく常に最後
function computeOrder() {
  const now = Date.now();
  const special = SPECIAL_CATEGORIES.filter(c => state.categories.includes(c));
  const others = state.categories.filter(c => !special.includes(c));
  const unviewed = shuffle(others.filter(c => !prefs.viewed[c]));
  const viewed = others.filter(c => prefs.viewed[c]);
  if (unviewed.length) viewed.sort((a, b) => prefs.viewed[a] - prefs.viewed[b]);
  else {
    const score = new Map(viewed.map(c => [c, (Math.max(0, now - prefs.viewed[c]) + 1) * (0.5 + Math.random())]));
    viewed.sort((a, b) => score.get(b) - score.get(a));
  }
  return [...unviewed, ...viewed, ...special];
}

/* ---------- 保護猫・シェルターの表示順 ---------- */
const uploaderRank = (v) => (v.uploaderType ? UPLOADER_TYPES[v.uploaderType].rank : UNCONFIRMED_RANK);
const sourceKey = (v) => (v.uploader ? `u:${v.uploader.toLocaleLowerCase('ja')}` : `v:${videoKey(v)}`); // 投稿者未確認の動画は1本ずつ別の投稿元として扱う

// 投稿元の区分の優先度順（シェルター運営 → 保護団体 → 個人で保護活動 → その他・未確認）。
// 同じ優先度の中では投稿元が交互になるように並べ、最初の TOP_LIMIT 本はできるだけ異なる投稿元にする。
// 同じ優先度の中の順番は random で入れ替わる（トップを開くたびに表示される動画が変わる）
function rescueOrder(list, random = Math.random) {
  const ranks = new Map();
  for (const v of shuffleWith(list, random)) {
    const rank = uploaderRank(v);
    if (!ranks.has(rank)) ranks.set(rank, new Map());
    const sources = ranks.get(rank);
    if (!sources.has(sourceKey(v))) sources.set(sourceKey(v), []);
    sources.get(sourceKey(v)).push(v);
  }
  const interleaved = [];
  for (const rank of [...ranks.keys()].sort((a, b) => a - b)) {
    const queues = shuffleWith([...ranks.get(rank).values()], random); // 投稿元の順番も独立にくじ引き（動画の多い投稿元が先に来やすくならない）
    while (queues.some(q => q.length)) for (const q of queues) if (q.length) interleaved.push(q.shift());
  }
  const head = [];
  const seen = new Set();
  for (const v of interleaved) {
    if (head.length >= TOP_LIMIT) break;
    if (!seen.has(sourceKey(v))) { seen.add(sourceKey(v)); head.push(v); }
  }
  return [...head, ...interleaved.filter(v => !head.includes(v))];
}

function arrangeCategories() {
  state.arranged = new Map(state.categories.map(c => {
    const list = state.byCategory.get(c) || [];
    return [c, c === RESCUE_CATEGORY ? rescueOrder(list) : list];
  }));
}
const categoryVideos = (category) => state.arranged.get(category) || state.byCategory.get(category) || [];

/* ---------- サムネイル ---------- */
// videos.json の thumbnail（任意）は従来どおり HTTPS の画像URLのみ使う
function safeImageUrl(value) {
  return typeof value === 'string' && /^https:\/\//i.test(value.trim()) ? value.trim() : '';
}

function thumbFallback(platform) {
  const fallback = element('span', 'thumb-fallback', '🐈');
  fallback.append(element('span', 'thumb-platform', platform));
  return fallback;
}

function thumbImage(src, platform) {
  const img = element('img');
  img.alt = ''; img.loading = 'lazy'; img.decoding = 'async';
  if (platform === 'TikTok') img.referrerPolicy = 'no-referrer';
  img.addEventListener('error', () => img.replaceWith(thumbFallback(platform)), { once: true });
  img.src = src;
  return img;
}

// TikTok公式oEmbed（APIキー不要・CORS許可）。同じURLは1回だけ問い合わせる
const tiktokThumbCache = new Map();
function tiktokThumbnail(url) {
  if (!tiktokThumbCache.has(url)) {
    const signal = typeof AbortSignal.timeout === 'function' ? AbortSignal.timeout(8000) : undefined;
    tiktokThumbCache.set(url, fetch(`https://www.tiktok.com/oembed?url=${encodeURIComponent(url)}`, { signal })
      .then(res => (res.ok ? res.json() : null))
      .then(data => (typeof data?.thumbnail_url === 'string' && /^https:\/\//i.test(data.thumbnail_url) ? data.thumbnail_url : ''))
      .catch(() => ''));
  }
  return tiktokThumbCache.get(url);
}

// TikTokは公式oEmbedがサムネイルURLを返した場合だけ差し替える（返らなければ代替画像のまま）
function loadTikTokThumb(thumb) {
  tiktokThumbnail(thumb.dataset.url).then(src => {
    const fallback = thumb.querySelector('.thumb-fallback');
    if (src && fallback) fallback.replaceWith(thumbImage(src, 'TikTok'));
  });
}

// 画面に近づいたカードだけ oEmbed を問い合わせる
const thumbObserver = 'IntersectionObserver' in window
  ? new IntersectionObserver(entries => entries.forEach(entry => {
    if (!entry.isIntersecting) return;
    thumbObserver.unobserve(entry.target);
    loadTikTokThumb(entry.target);
  }), { rootMargin: '200px' })
  : null;

function buildThumb(v) {
  const thumb = element('span', 'video-thumb');
  const thumbnail = safeImageUrl(v.thumbnail) || (v.platform === 'YouTube' ? `https://i.ytimg.com/vi/${v.info.id}/hqdefault.jpg` : '');
  if (thumbnail) thumb.append(thumbImage(thumbnail, v.platform));
  else {
    thumb.append(thumbFallback(v.platform));
    if (v.platform === 'TikTok') {
      thumb.dataset.url = v.url;
      if (thumbObserver) thumbObserver.observe(thumb); else loadTikTokThumb(thumb);
    }
  }
  thumb.append(element('span', 'play-symbol', '▶'));
  return thumb;
}

/* ---------- 画面切り替え（URLの # で管理し、ブラウザの戻る操作に対応） ---------- */
function readRoute() {
  const [name, qs = ''] = location.hash.slice(1).split('?');
  if (name === 'list') {
    const p = new URLSearchParams(qs);
    return { view: 'list', query: p.get('q') || '', category: p.get('cat') || ALL, platform: p.get('p') || ALL };
  }
  return { view: 'top', topMode: name === 'favorites' ? 'fav' : 'all' };
}

function routeUrl(route) {
  if (route.view === 'list') {
    const p = new URLSearchParams();
    if (route.category) p.set('cat', route.category);
    if (route.query) p.set('q', route.query);
    if (route.platform) p.set('p', route.platform);
    const qs = p.toString();
    return `#list${qs ? `?${qs}` : ''}`;
  }
  return route.topMode === 'fav' ? '#favorites' : location.pathname + location.search;
}

function navigate(route, { replace = false } = {}) {
  const fromTop = state.view === 'top';
  if (replace) history.replaceState(history.state, '', routeUrl(route));
  else history.pushState({ fromTop }, '', routeUrl(route));
  applyRoute(route);
}

function applyRoute(route) {
  const enteringTop = route.view === 'top' && (state.view !== 'top' || !state.order.length);
  state.view = route.view;
  if (route.view === 'top') {
    state.topMode = route.topMode;
    state.query = '';
    if (enteringTop) { // トップを新しく開いたときだけ並び順を更新
      state.order = computeOrder();
      arrangeCategories();
    }
  } else {
    state.query = route.query;
    state.category = state.categories.includes(route.category) ? route.category : ALL;
    state.platform = state.platforms.includes(route.platform) ? route.platform : ALL;
  }
  if (search.value !== state.query) search.value = state.query;
  render();
}

// 「すべて見る」・カテゴリーボタンから詳細リストを開く
function openList(route, { focus = true } = {}) {
  if (route.category) markViewed(route.category);
  // カテゴリーの詳細一覧を開いたときだけ計測（同じカテゴリーを開き直した場合は数えない）
  if (route.category && !(state.view === 'list' && state.category === route.category)) track('category_open', { category: route.category });
  const inList = state.view === 'list';
  navigate({ view: 'list', query: '', category: ALL, platform: ALL, ...route }, { replace: inList });
  if (!inList) window.scrollTo(0, 0);
  if (focus) $('#list-title').focus({ preventScroll: true });
}

function backToTop() {
  if (history.state?.fromTop) history.back();
  else {
    navigate({ view: 'top', topMode: 'all' });
    window.scrollTo(0, 0);
  }
}

/* ---------- 描画 ---------- */
function render() {
  $('#top-view').hidden = state.view !== 'top';
  $('#list-view').hidden = state.view !== 'list';
  if (state.view === 'top') renderTop(); else renderList();
}

// カテゴリーの絞り込みは詳細リスト画面だけに表示する
function renderCategoryBar() {
  const items = [[ALL, 'すべて'], ...state.categories.map(c => [c, c])];
  categories.replaceChildren(...items.map(([value, label]) => {
    const active = state.category === value;
    const b = button('category-button' + (active ? ' active' : ''), label, () => {
      openList({ category: value, query: state.query, platform: state.platform }, { focus: false });
    });
    b.setAttribute('aria-pressed', String(active));
    return setCategory(b, value);
  }));
}

// カード：再生ボタン（サムネイル・タイトル・投稿者）と、元動画リンクを別々の要素にして操作が干渉しないようにする
// section：表示場所（discovery／category_top／favorites_top／category_list／search_results／all_list）
function openVideo(v, section) {
  openPlayer(v);
  track('video_open', { ...videoParams(v), section });
}

// 特例掲載（pov_exception）の動画の目印。カード・行には data-pov-exception を付け、将来は CSS だけで別デザインにできるようにする
function povExceptionNote(container) {
  container.dataset.povException = 'true';
  return element('span', 'pov-note', POV_EXCEPTION_NOTE);
}

function videoCard(v, section) {
  const card = setCategory(element('div', 'video-card'), v.category);
  const play = button('card-play', null, () => openVideo(v, section));
  play.setAttribute('aria-label', `${v.title}（${v.category}・${v.platform}）を再生`);
  play.append(buildThumb(v), element('span', 'video-title', v.title), uploaderLine(v));
  if (v.povException) play.append(povExceptionNote(card));
  const meta = element('span', 'video-meta');
  meta.append(setCategory(element('span', 'video-tag', v.category), v.category), sourceLink(v, 'card'));
  card.append(play, meta);
  return card;
}

/* ---------- 今日の発見（日付を種にした疑似乱数で4本を選出。外部APIなし） ---------- */
const DISCOVER_COUNT = 4;

function hashString(text) { // FNV-1a
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) { h ^= text.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}

function seededRandom(seed) { // mulberry32
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function shuffleWith(list, random) {
  const a = [...list];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

// 今日の発見は猫POVの動画だけから選ぶ（特例掲載の動画は各カテゴリーで紹介する）
const discoverPool = () => state.videos.filter(v => !v.povException);
const localDateKey = (date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
const videoKey = (v) => (v.info.id ? `${v.platform}:${v.info.id}` : v.url);

// カテゴリーが重ならないことを優先し、各カテゴリーの中では避けたい動画（前日・直前の表示）を後回しにして選ぶ。
// カテゴリーの順番は動画数に関係なくランダムなので、動画の多いカテゴリーが優遇されない
function pickDiscover(random, avoidTiers = []) {
  const avoidSets = avoidTiers.map(list => new Set(list.map(videoKey)));
  const tierOf = (v) => { const i = avoidSets.findIndex(s => s.has(videoKey(v))); return i < 0 ? 0 : i + 1; };
  const pool = discoverPool().sort((a, b) => (videoKey(a) < videoKey(b) ? -1 : 1)); // 登録順に左右されない安定した並び
  const catOrder = new Map(shuffleWith([...new Set(pool.map(v => v.category))].sort(), random).map((c, i) => [c, i]));
  const tiers = new Map(pool.map(v => [v, tierOf(v)]));
  const byCategory = new Map();
  for (const v of shuffleWith(pool, random)) {
    if (!byCategory.has(v.category)) byCategory.set(v.category, []);
    byCategory.get(v.category).push(v);
  }
  for (const list of byCategory.values()) list.sort((a, b) => tiers.get(a) - tiers.get(b)); // カテゴリー内では避けたい動画を後ろへ
  const picked = [];
  // 1周ごとに各カテゴリーから1本ずつ（＝まずカテゴリーを重ねない）。避けたい動画しか残っていないカテゴリーは後回し
  while (picked.length < DISCOVER_COUNT) {
    const cats = [...byCategory.keys()].filter(c => byCategory.get(c).length)
      .sort((a, b) => (tiers.get(byCategory.get(a)[0]) - tiers.get(byCategory.get(b)[0])) || (catOrder.get(a) - catOrder.get(b)));
    if (!cats.length) break;
    for (const c of cats) {
      if (picked.length >= DISCOVER_COUNT) break;
      picked.push(byCategory.get(c).shift());
    }
  }
  return picked;
}

// その日の4本。前日に表示された4本（と前日の候補）はできるだけ避ける
function dailyDiscover(date = new Date()) {
  const day = (offset) => { const d = new Date(date); d.setDate(d.getDate() + offset); return seededRandom(hashString(`catpov:${localDateKey(d)}`)); };
  const base = (offset) => pickDiscover(day(offset));
  const yesterdayBase = base(-1);
  const yesterdayShown = pickDiscover(day(-1), [base(-2)]);
  const yesterdayKeys = new Set(yesterdayShown.map(videoKey));
  return pickDiscover(day(0), [yesterdayBase.filter(v => !yesterdayKeys.has(videoKey(v))), yesterdayShown]);
}

function renderDiscover() {
  const list = state.discover;
  $('#discover').hidden = false;
  const grid = $('#discover-grid');
  grid.replaceChildren(...list.map(v => videoCard(v, 'discovery')));
  grid.hidden = !list.length;
  $('#discover-empty').hidden = list.length > 0;
  const now = new Date();
  $('#discover-date').textContent = `${now.getMonth() + 1}月${now.getDate()}日`;
  const shuffleButton = $('#discover-shuffle');
  shuffleButton.hidden = !list.length;
  shuffleButton.disabled = discoverPool().length <= DISCOVER_COUNT; // 候補が4本以下なら入れ替える動画がない
}

// 手動シャッフル：今表示中の動画を後回しにして再抽選（このページを開いている間だけ有効）
function shuffleDiscover() {
  state.discover = pickDiscover(Math.random, [state.discover]);
  renderDiscover();
  track('discovery_shuffle');
  $('#discover-live').textContent = `新しい動画を${state.discover.length}本表示しました`;
}

const EMPTY_CATEGORY_TEXT = 'このカテゴリーの動画は準備中です。内容を確認できた動画から紹介していきます。';

function categorySection(category) {
  const list = categoryVideos(category);
  const section = setCategory(element('section', 'category-section' + (list.length ? '' : ' is-empty')), category);
  if (SPECIAL_CATEGORIES.includes(category)) section.dataset.special = 'true'; // 特例カテゴリー（将来、独立したエリアとして装飾するための目印）
  section.setAttribute('aria-label', category);
  const head = element('div', 'category-head');
  const fav = isFavorite(category);
  const star = button('star-button' + (fav ? ' on' : ''), fav ? '★' : '☆', () => {
    toggleFavorite(category);
    renderTop();
    (document.querySelector(`.star-button[data-category="${CSS.escape(category)}"]`) || $('#mode-fav')).focus();
  });
  star.dataset.category = category;
  star.setAttribute('aria-pressed', String(fav));
  star.title = `${category}をお気に入り${fav ? 'から外す' : 'に追加'}`;
  star.setAttribute('aria-label', star.title);
  head.append(element('h2', 'category-title', category), element('span', 'category-count', `${list.length}本`), star);
  if (!list.length) { // 動画が0件のカテゴリーは空のカードを作らず、準備中の案内だけを表示
    section.append(head, element('p', 'category-empty', EMPTY_CATEGORY_TEXT));
    return section;
  }
  head.append(button('see-all', `すべて見る（${list.length}）`, () => openList({ category })));
  const grid = element('div', 'video-grid');
  grid.append(...list.slice(0, TOP_LIMIT).map(v => videoCard(v, state.topMode === 'fav' ? 'favorites_top' : 'category_top')));
  section.append(head, grid);
  return section;
}

function renderTop() {
  thumbObserver?.disconnect();
  const fav = state.topMode === 'fav';
  $('#mode-all').setAttribute('aria-pressed', String(!fav));
  $('#mode-fav').setAttribute('aria-pressed', String(fav));
  $('#total-count').textContent = `全 ${state.videos.length} 本`;
  const shown = state.order.filter(c => !fav || isFavorite(c));
  renderDiscover();
  const sections = $('#sections');
  sections.replaceChildren(...shown.map(categorySection));
  if (fav && !shown.length) {
    sections.append(element('p', 'status', 'お気に入りのカテゴリーはまだありません。「カテゴリーから探す」に戻り、各カテゴリー見出しの肉球マークを押すと登録できます。'));
  }
}

function matchVideos() {
  const words = state.query.trim().toLocaleLowerCase('ja').split(/\s+/).filter(Boolean);
  const pool = state.category === RESCUE_CATEGORY ? categoryVideos(RESCUE_CATEGORY) : state.videos; // 保護猫・シェルターは投稿元の区分順
  return pool.filter(v => (!state.category || v.category === state.category) &&
    (!state.platform || v.platform === state.platform) &&
    words.every(w => v.searchText.includes(w)));
}

const listSection = () => (state.query.trim() ? 'search_results' : state.category ? 'category_list' : 'all_list');

function videoRow(v) {
  const item = element('li');
  const row = setCategory(element('div', 'video-row'), v.category);
  const section = listSection();
  const play = button('row-play', null, () => openVideo(v, section));
  play.setAttribute('aria-label', `${v.title}（${v.platform}）を再生`);
  const body = element('span', 'row-body');
  body.append(element('span', 'row-title', v.title), uploaderLine(v));
  if (v.povException) body.append(povExceptionNote(row));
  body.append(element('span', 'row-desc', v.description));
  play.append(buildThumb(v), body);
  const meta = element('span', 'row-meta');
  meta.append(setCategory(element('span', 'video-tag', v.category), v.category), sourceLink(v, 'list'));
  row.append(play, meta);
  item.append(row);
  return item;
}

function appendRows() {
  const next = state.results.slice(state.shown, state.shown + PAGE_SIZE);
  $('#video-list').append(...next.map(videoRow));
  state.shown += next.length;
  const rest = state.results.length - state.shown;
  const more = $('#more');
  more.hidden = rest <= 0;
  more.textContent = `さらに表示（残り ${rest} 本）`;
}

function renderList() {
  thumbObserver?.disconnect();
  const q = state.query.trim();
  const filtered = Boolean(q || state.category || state.platform);
  setCategory($('#list-title'), state.category).textContent = state.category || (q ? '検索結果' : 'すべての動画');
  renderCategoryBar();
  const chosen = [q && `キーワード「${q}」`, state.category && `カテゴリー「${state.category}」`, state.platform && state.platform].filter(Boolean);
  $('#active-filters').textContent = `選択中の条件：${chosen.length ? chosen.join('・') : 'なし（すべての動画）'}`;
  $('#platforms').replaceChildren(...[ALL, ...state.platforms].map(p => {
    const b = button('', p || 'すべて', () => navigate({ view: 'list', query: state.query, category: state.category, platform: p }, { replace: true }));
    b.setAttribute('aria-pressed', String(state.platform === p));
    return b;
  }));
  $('#clear-filters').disabled = !filtered;
  state.results = matchVideos();
  state.shown = 0;
  $('#result-count').textContent = `${state.results.length} 本の動画`;
  $('#video-list').replaceChildren();
  const empty = $('#list-empty');
  empty.hidden = state.results.length > 0;
  if (!state.results.length) {
    const conditions = [q && `キーワード「${q}」`, state.category && `カテゴリー「${state.category}」`, state.platform && `${state.platform}の動画`].filter(Boolean);
    const emptyCategory = state.category && !q && !state.platform && !categoryVideos(state.category).length;
    $('#list-empty-text').textContent = emptyCategory ? `${EMPTY_CATEGORY_TEXT}ほかのカテゴリーの動画は「絞り込みを解除」から見られます。`
      : conditions.length
        ? `${conditions.join('・')}の条件に一致する動画は見つかりませんでした。条件を減らすか、絞り込みを解除してください。`
        : '動画がまだ登録されていません。';
    $('#list-empty-clear').hidden = !conditions.length;
  }
  appendRows();
}

function clearFilters() {
  navigate({ view: 'list', query: '', category: ALL, platform: ALL }, { replace: true });
  $('#list-title').focus({ preventScroll: true });
}

/* ---------- 再生モーダル ---------- */
function openPlayer(video) {
  previousFocus = document.activeElement;
  state.current = video;
  markViewed(video.category); // 並び順は次にトップを開いたときに反映
  const info = videoInfo(video.url);
  $('#modal-title').textContent = video.title;
  const uploader = $('#modal-uploader');
  uploader.textContent = video.uploader ? `${uploaderLabel(video)}：${video.uploader}（${video.platform}）${video.uploaderType ? `・${uploaderTypeLabel(video)}` : ''}` : `投稿者未確認（${video.platform}）`;
  uploader.title = video.uploaderType ? UPLOADER_TYPE_NOTE : '';
  uploader.classList.toggle('is-unknown', !video.uploader);
  $('#modal-description').textContent = video.description;
  $('#modal-pov-note').hidden = !video.povException;
  // 元動画のURL（確認・コピー用の文字）と「YouTubeで見る／TikTokで見る」リンク（既存の #original-link を利用）
  const href = info.platform !== '不明' ? safeVideoUrl(video.url) : '';
  const original = $('#original-link');
  original.href = href || '#';
  original.textContent = watchLabel(video);
  original.hidden = !href;
  $('#source-box').hidden = !href;
  $('#source-url').textContent = href;
  $('#copy-url').textContent = 'URLをコピー';
  $('#copy-status').textContent = '';
  player.replaceChildren();
  if (info.embed) {
    const iframe = element('iframe');
    iframe.src = info.embed;
    iframe.title = `${video.title}（${info.platform}）`;
    iframe.loading = 'eager';
    iframe.referrerPolicy = 'strict-origin-when-cross-origin';
    iframe.allow = 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share';
    iframe.allowFullscreen = true;
    player.append(iframe);
  } else {
    player.append(element('p', 'player-note', 'この動画はサイト内再生に未対応です。下のリンクから元のサイトでご覧ください。'));
  }
  modal.hidden = false;
  document.body.classList.add('modal-open');
  $('#close-modal').focus();
}

// 元動画のURLをコピー（使えない環境ではURLの文字を選択状態にする）
async function copySourceUrl() {
  const text = $('#source-url').textContent;
  const done = (message) => { $('#copy-url').textContent = message; $('#copy-status').textContent = message; };
  try {
    await navigator.clipboard.writeText(text);
    done('コピーしました');
  } catch {
    const range = document.createRange();
    range.selectNodeContents($('#source-url'));
    const selection = getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    done('URLを選択しました');
  }
}

function closePlayer() {
  modal.hidden = true;
  player.replaceChildren(); // 埋め込みを削除し、音声も停止する
  state.current = null;
  document.body.classList.remove('modal-open');
  previousFocus?.focus();
}

/* ---------- 検索の計測：入力が止まってから1回だけ。検索語句は送らず、結果の件数だけを送る ---------- */
const SEARCH_TRACK_DELAY = 1500;
let searchTimer = 0;
let lastTrackedQuery = ''; // 同じ語句で二重に数えないための記録（このページの中だけ。送信しない）

function scheduleSearchTrack() {
  clearTimeout(searchTimer);
  if (!search.value.trim()) lastTrackedQuery = '';
  searchTimer = setTimeout(flushSearchTrack, SEARCH_TRACK_DELAY);
}

function flushSearchTrack() {
  clearTimeout(searchTimer);
  const q = state.query.trim();
  if (state.view !== 'list' || !q || q === lastTrackedQuery) return;
  lastTrackedQuery = q;
  track('search_used', { result_count: state.results.length });
}

/* ---------- 初期化 ---------- */
// 投稿元の区分は、投稿者が確認済みで、確認の記録（確認方法・確認日）がある場合だけ使う。それ以外は未確認
function confirmedUploaderType(v, uploader) {
  const type = typeof v.uploader_type === 'string' && Object.prototype.hasOwnProperty.call(UPLOADER_TYPES, v.uploader_type) ? v.uploader_type : '';
  const check = v.uploader_check;
  const recorded = check && typeof check === 'object' && CHECK_BASES.includes(check.basis) && /^\d{4}-\d{2}-\d{2}$/.test(String(check.checked));
  return type && uploader && recorded ? type : '';
}

function prepareVideos(data) {
  const seen = new Set();
  return data.filter(v => v && typeof v.title === 'string' && typeof v.url === 'string' && videoInfo(v.url).platform !== '不明')
    .map(v => {
      const info = videoInfo(v.url);
      const video = { id: Number.isInteger(v.id) ? v.id : null, title: v.title, url: v.url, category: String(v.category || 'その他'), description: String(v.description || ''), tags: Array.isArray(v.tags) ? v.tags.map(String) : [], thumbnail: typeof v.thumbnail === 'string' ? v.thumbnail : '', uploader: typeof v.uploader === 'string' ? v.uploader.trim() : '', info, platform: info.platform };
      video.uploaderType = confirmedUploaderType(v, video.uploader);
      video.povException = v.pov_exception === true; // 特例掲載（任意項目）。特例カテゴリー以外の動画は下で表示から外す
      video.searchText = [video.title, video.description, video.category, ...video.tags, uploaderTypeLabel(video)].join(' ').toLocaleLowerCase('ja');
      return video;
    })
    .filter(v => { // 猫POV以外の映像（特例掲載）は特例カテゴリーだけ。通常カテゴリーに入っていたら表示しない（データの誤り）
      if (!v.povException || SPECIAL_CATEGORIES.includes(v.category)) return true;
      console.warn(`特例掲載の動画は「${SPECIAL_CATEGORIES.join('」「')}」以外のカテゴリーに登録できません（表示しません）:`, v.id ?? v.url);
      return false;
    })
    .filter(v => { // 同じ動画（同じプラットフォームの同じ動画ID）は最初の1件だけ表示
      const key = v.info.id ? `${v.platform}:${v.info.id}` : v.url;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
}

async function init() {
  $('#year').textContent = String(new Date().getFullYear());
  // 入力中はリアルタイムに詳細リストを更新。文字を全部消しても詳細リストのまま（戻るにはトップへ戻るボタン）
  search.addEventListener('input', () => {
    const inList = state.view === 'list';
    navigate({ view: 'list', query: search.value, category: inList ? state.category : ALL, platform: inList ? state.platform : ALL }, { replace: inList });
    scheduleSearchTrack();
  });
  search.addEventListener('change', flushSearchTrack); // Enter・入力欄を離れたときはすぐ確定
  $('#mode-all').addEventListener('click', () => { if (state.topMode !== 'all') navigate({ view: 'top', topMode: 'all' }, { replace: true }); });
  $('#mode-fav').addEventListener('click', () => { if (state.topMode !== 'fav') navigate({ view: 'top', topMode: 'fav' }, { replace: true }); });
  $('#reset-history').addEventListener('click', () => {
    if (!confirm('カテゴリーの閲覧履歴をリセットしますか？\nお気に入りは残ります。')) return;
    prefs.viewed = {};
    savePrefs();
    const note = $('#top-note');
    note.textContent = '閲覧履歴をリセットしました。次にトップページを開いたときの並び順に反映されます。';
    note.hidden = false;
  });
  $('#discover-shuffle').addEventListener('click', shuffleDiscover);
  $('#back-top').addEventListener('click', backToTop);
  $('#clear-filters').addEventListener('click', clearFilters);
  $('#list-empty-clear').addEventListener('click', clearFilters);
  $('#more').addEventListener('click', () => {
    const first = state.shown;
    appendRows();
    $('#video-list').children[first]?.querySelector('button')?.focus();
  });
  window.addEventListener('popstate', () => applyRoute(readRoute()));
  $('#close-modal').addEventListener('click', closePlayer);
  $('#original-link').addEventListener('click', () => {
    if (state.current) track('video_outbound_click', { ...videoParams(state.current), link_location: 'player' });
  });
  $('#copy-url').addEventListener('click', copySourceUrl);
  modal.addEventListener('click', e => { if (e.target.dataset.close === 'true') closePlayer(); });
  document.addEventListener('keydown', e => {
    if (modal.hidden) return;
    if (e.key === 'Escape') closePlayer();
    if (e.key === 'Tab') {
      const focusables = [...modal.querySelectorAll('button, a[href]')].filter(x => !x.hidden && !x.closest('[hidden]'));
      if (!focusables.length) return;
      if (e.shiftKey && document.activeElement === focusables[0]) { e.preventDefault(); focusables.at(-1).focus(); }
      else if (!e.shiftKey && document.activeElement === focusables.at(-1)) { e.preventDefault(); focusables[0].focus(); }
    }
  });
  try {
    const response = await fetch('./videos.json', { cache: 'no-store' });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    if (!Array.isArray(data)) throw new Error('JSONは配列形式にしてください');
    state.videos = prepareVideos(data);
    for (const v of state.videos) {
      if (!state.byCategory.has(v.category)) state.byCategory.set(v.category, []);
      state.byCategory.get(v.category).push(v);
    }
    // 通常カテゴリー（定義済み → 定義にないカテゴリーを登録順）→ 特例カテゴリー。定義済みのカテゴリーは動画0件でも表示する
    const extra = [...state.byCategory.keys()].filter(c => !CATEGORY_ORDER.includes(c));
    state.categories = [...CATEGORY_ORDER.filter(c => !SPECIAL_CATEGORIES.includes(c)), ...extra, ...SPECIAL_CATEGORIES];
    arrangeCategories();
    state.platforms = [...new Set(state.videos.map(v => v.platform))];
    state.discover = dailyDiscover();
    status.hidden = state.videos.length > 0;
    if (!state.videos.length) status.textContent = '動画がまだ登録されていません。videos.json に動画情報を追加してください。';
    applyRoute(readRoute());
  } catch (error) {
    status.hidden = false;
    status.textContent = '動画データを読み込めませんでした。GitHub Pagesで公開するか、ローカルサーバーから開いてください。ファイルをダブルクリックして開くとJSONを読み込めない場合があります。';
    $('#total-count').textContent = '読み込みエラー';
    console.error('videos.json load error:', error);
  }
}
init();
