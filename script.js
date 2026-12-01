'use strict';
const state = { videos: [], category: 'すべて', query: '' };
const $ = (selector) => document.querySelector(selector);
const grid = $('#video-grid');
const status = $('#status');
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

// videos.json の thumbnail（任意）は従来どおり HTTPS の画像URLのみ使う
function safeImageUrl(value) {
  return typeof value === 'string' && /^https:\/\//i.test(value.trim()) ? value.trim() : '';
}

function thumbFallback(platform) {
  const fallback = element('div', 'thumb-fallback', '🐈');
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

function renderCategories() {
  const values = ['すべて', ...new Set(state.videos.map(v => v.category))];
  categories.replaceChildren();
  values.forEach(value => {
    const b = element('button', 'category-button' + (state.category === value ? ' active' : ''), value);
    b.type = 'button';
    b.setAttribute('aria-pressed', String(state.category === value));
    b.addEventListener('click', () => { state.category = value; renderCategories(); renderVideos(); });
    categories.append(b);
  });
}

function renderVideos() {
  const q = state.query.trim().toLocaleLowerCase('ja');
  const list = state.videos.filter(v => (state.category === 'すべて' || v.category === state.category) &&
    [v.title, v.description, v.category, ...v.tags].join(' ').toLocaleLowerCase('ja').includes(q));
  $('#result-count').textContent = `${list.length} 本の動画`;
  grid.replaceChildren();
  if (!list.length) { status.hidden = false; status.textContent = '該当する動画が見つかりませんでした。検索条件を変更してください。'; return; }
  status.hidden = true;
  list.forEach(v => {
    const card = element('article', 'video-card');
    const thumb = element('button', 'video-thumb');
    thumb.type = 'button'; thumb.setAttribute('aria-label', `${v.title}を再生`);
    const info = videoInfo(v.url);
    const thumbnail = safeImageUrl(v.thumbnail) || (info.platform === 'YouTube' ? `https://i.ytimg.com/vi/${info.id}/hqdefault.jpg` : '');
    if (thumbnail) thumb.append(thumbImage(thumbnail, info.platform));
    else {
      thumb.append(thumbFallback(info.platform));
      // TikTokは公式oEmbedがサムネイルURLを返した場合だけ差し替える（返らなければ代替画像のまま）
      if (info.platform === 'TikTok') tiktokThumbnail(v.url).then(src => {
        const fallback = thumb.querySelector('.thumb-fallback');
        if (src && fallback) fallback.replaceWith(thumbImage(src, info.platform));
      });
    }
    thumb.append(element('span', 'play-symbol', '▶'));
    thumb.addEventListener('click', () => openPlayer(v));
    const body = element('div', 'video-body');
    body.append(element('span', 'video-tag', v.category), element('h3', 'video-title', v.title), element('p', 'video-description', v.description));
    const meta = element('div', 'video-meta');
    meta.append(element('span', '', info.platform), element('span', '', (v.tags || []).slice(0, 2).map(tag => `#${tag}`).join(' ')));
    body.append(meta); card.append(thumb, body); grid.append(card);
  });
}

function openPlayer(video) {
  previousFocus = document.activeElement;
  const info = videoInfo(video.url);
  $('#modal-title').textContent = video.title;
  $('#modal-description').textContent = video.description;
  const original = $('#original-link');
  original.href = video.url;
  original.hidden = !(info.platform !== '不明');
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

function closePlayer() {
  modal.hidden = true;
  player.replaceChildren(); // 埋め込みを削除し、音声も停止する
  document.body.classList.remove('modal-open');
  previousFocus?.focus();
}

async function init() {
  $('#year').textContent = String(new Date().getFullYear());
  $('#search').addEventListener('input', e => { state.query = e.target.value; renderVideos(); });
  $('#close-modal').addEventListener('click', closePlayer);
  modal.addEventListener('click', e => { if (e.target.dataset.close === 'true') closePlayer(); });
  document.addEventListener('keydown', e => {
    if (modal.hidden) return;
    if (e.key === 'Escape') closePlayer();
    if (e.key === 'Tab') {
      const focusables = [...modal.querySelectorAll('button, a[href]')].filter(x => !x.hidden);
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
    state.videos = data.filter(v => v && typeof v.title === 'string' && typeof v.url === 'string' && videoInfo(v.url).platform !== '不明')
      .map(v => ({ title: v.title, url: v.url, category: String(v.category || 'その他'), description: String(v.description || ''), tags: Array.isArray(v.tags) ? v.tags.map(String) : [], thumbnail: typeof v.thumbnail === 'string' ? v.thumbnail : '' }));
    renderCategories(); renderVideos();
    if (!state.videos.length) { status.hidden = false; status.textContent = '動画がまだ登録されていません。videos.json に動画情報を追加してください。'; }
  } catch (error) {
    status.hidden = false;
    status.textContent = '動画データを読み込めませんでした。GitHub Pagesで公開するか、ローカルサーバーから開いてください。ファイルをダブルクリックして開くとJSONを読み込めない場合があります。';
    $('#result-count').textContent = '読み込みエラー';
    console.error('videos.json load error:', error);
  }
}
init();
