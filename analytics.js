'use strict';
/*
 * CAT POV アクセス解析（Google Analytics 4）
 * ★ 2026年12月4日に計測を再開（ANALYTICS_PAUSED = false）。一時停止（12月3日〜4日）前の同意（版 1）は引き継がず、改めて確認する。
 *   再び停止する場合は ANALYTICS_PAUSED = true にする（手順は README.md の「アクセス解析」を参照）。
 * - 利用者が「許可する」を選ぶまで、Googleタグ（gtag.js）を読み込まず、何も送信しない（同意前の操作をあとから送ることもしない）。
 * - 設定はブラウザの localStorage（catpov:analytics-consent:v1）に保存。お気に入り等の catpov:prefs:v1 とは別。
 *   localStorage が使えない環境では「同意なし」として扱い、計測しない。
 * - page_view はGoogleタグが読み込み時に自動で1回送る（send_page_view:false でも止められないため、独自の page_view は送らない）。
 *   Googleタグは URL の「#」以降を送らない（CAT POVの検索語句・絞り込み条件は # 以降に入る）。
 *   さらに、タグを読み込む前に utm_* 以外のクエリをアドレスから取り除き、余計な値が送られないようにする。
 * - イベントの送信は window.catpovAnalytics.track() に一本化。許可がない・読み込みに失敗した場合は何もしない。
 * イベントの一覧と設定方法は README.md の「アクセス解析」を参照。
 */
(() => {
  // 計測の一時停止スイッチ（2026年12月3日〜4日は true で停止していた）。true の間は Google Analytics と一切通信しない。
  // 停止・再開するときは、privacy.html と README.md も実際の状態に合わせて更新する
  const ANALYTICS_PAUSED = false;
  const MEASUREMENT_ID = 'G-3X0RTR0NWF';
  const CONSENT_KEY = 'catpov:analytics-consent:v1';
  // 同意の記録の版。停止前の同意（v: 1）は使わず、再開後に改めて確認する
  const CONSENT_VERSION = 2;
  const COOKIE_DAYS = 395; // 解析用Cookieの有効期限（約13か月）
  // 送ってよいイベントとパラメーターだけを許可する（タイトル・投稿者名・URL・検索語句などは送らない）
  const EVENTS = {
    video_open: ['video_id', 'platform', 'category', 'section'],
    category_open: ['category'],
    search_used: ['result_count'],
    discovery_shuffle: [],
    video_outbound_click: ['video_id', 'platform', 'category', 'link_location'],
  };
  const UTM_KEYS = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content']; // 流入元の判別用（utm_term は送らない）

  let tagState = 'off'; // off（未読み込み）| on（計測中）| failed（読み込み失敗）
  let previousFocus = null;

  /* ---------- 同意の保存 ---------- */
  function storageAvailable() {
    try {
      const k = `${CONSENT_KEY}:test`;
      localStorage.setItem(k, '1');
      localStorage.removeItem(k);
      return true;
    } catch { return false; }
  }
  const canStore = storageAvailable();

  function readChoice() {
    if (!canStore) return null;
    try {
      const data = JSON.parse(localStorage.getItem(CONSENT_KEY) || 'null');
      return data && data.v === CONSENT_VERSION && (data.choice === 'granted' || data.choice === 'denied') ? data.choice : null;
    } catch { return null; }
  }

  function saveChoice(choice) {
    try {
      localStorage.setItem(CONSENT_KEY, JSON.stringify({ v: CONSENT_VERSION, choice, at: new Date().toISOString().slice(0, 10) }));
      return readChoice() === choice;
    } catch { return false; }
  }

  /* ---------- 送信するURLの安全化 ---------- */
  // CAT POV はクエリ（?〜）を使わないため、タグの読み込み前に utm_* 以外を取り除く（# 以降はそのまま。GAには送られない）
  function stripQueryForAnalytics() {
    if (!location.search) return;
    const params = new URLSearchParams(location.search);
    const kept = new URLSearchParams();
    for (const key of UTM_KEYS) {
      const value = params.get(key);
      if (value) kept.set(key, value.slice(0, 100));
    }
    const qs = kept.toString();
    try { history.replaceState(history.state, '', `${location.pathname}${qs ? `?${qs}` : ''}${location.hash}`); } catch { /* 変更できなくても続行 */ }
  }

  /* ---------- Googleタグ ---------- */
  function gtag() { window.dataLayer.push(arguments); } // eslint-disable-line prefer-rest-params

  function startTag() {
    if (ANALYTICS_PAUSED) return; // 停止中は読み込まない
    window[`ga-disable-${MEASUREMENT_ID}`] = false;
    if (tagState === 'on' || tagState === 'failed') return;
    if (tagState === 'off' && !window.dataLayer?.catpovReady) {
      stripQueryForAnalytics();
      window.dataLayer = window.dataLayer || [];
      window.dataLayer.catpovReady = true;
      // 広告関連は使わない。解析用の保存だけを許可（ここに来るのは利用者が許可した場合だけ）
      gtag('consent', 'default', { analytics_storage: 'granted', ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied' });
      // このGoogleタグは gtag.js?id= の読み込みだけで自動設定され、ページ内の gtag('config') の指定は無視される
      // （「ページ上の設定の重複インスタンスを無視する」）。そのため設定は、無視されない gtag('set') で渡す
      gtag('set', {
        allow_google_signals: false,         // Googleシグナル（年齢・性別の推定など）を使わない
        allow_ad_personalization_signals: false,
        cookie_expires: COOKIE_DAYS * 24 * 60 * 60,
        cookie_flags: 'SameSite=Lax;Secure',
      });
      gtag('js', new Date());
      const script = document.createElement('script');
      script.async = true;
      script.src = `https://www.googletagmanager.com/gtag/js?id=${MEASUREMENT_ID}`;
      script.addEventListener('error', () => { tagState = 'failed'; }); // 読み込めなくてもサイトはそのまま使える
      document.head.append(script);
    } else {
      gtag('consent', 'update', { analytics_storage: 'granted' });
    }
    tagState = 'on';
  }

  // 許可の撤回：この時点から送信を止め、解析用Cookie（_ga で始まるもの）を削除する。
  // すでにGoogleへ送信済みのデータは、この操作では削除されない。
  function stopTag() {
    window[`ga-disable-${MEASUREMENT_ID}`] = true;
    if (window.dataLayer?.catpovReady) gtag('consent', 'update', { analytics_storage: 'denied' });
    if (tagState === 'on') tagState = 'off';
    clearAnalyticsCookies();
  }

  function clearAnalyticsCookies() {
    const host = location.hostname;
    for (const pair of document.cookie.split(';')) {
      const name = pair.split('=')[0].trim();
      if (!/^_ga/.test(name)) continue;
      for (const domain of ['', `; domain=${host}`, `; domain=.${host}`]) {
        document.cookie = `${name}=; Max-Age=0; path=/${domain}`;
      }
    }
  }

  // 停止中：Googleタグを読み込まず、停止前の同意の記録と解析用Cookieを削除し、設定ボタンを隠す
  function pause() {
    window[`ga-disable-${MEASUREMENT_ID}`] = true;
    clearAnalyticsCookies();
    try { localStorage.removeItem(CONSENT_KEY); } catch { /* 削除できなくても、版が違うため使われない */ }
    for (const el of document.querySelectorAll('[data-analytics-settings]')) (el.closest('li') || el).hidden = true;
  }

  // 停止前の同意の記録（版が違うもの）は引き継がない：記録と、そのとき保存された解析用Cookieを削除して改めて確認する
  function discardOldConsent() {
    if (!canStore) return;
    try {
      const raw = localStorage.getItem(CONSENT_KEY);
      if (raw === null) return;
      const data = JSON.parse(raw);
      if (data && data.v === CONSENT_VERSION) return;
    } catch { /* 読めない記録も古いものとして削除する */ }
    try { localStorage.removeItem(CONSENT_KEY); } catch { /* 削除できなくても、版が違うため使われない */ }
    clearAnalyticsCookies();
  }

  function track(name, params = {}) {
    try {
      if (ANALYTICS_PAUSED || tagState !== 'on' || readChoice() !== 'granted' || !(name in EVENTS)) return;
      const clean = {};
      for (const key of EVENTS[name]) {
        const value = params[key];
        if (typeof value === 'number' && Number.isFinite(value)) clean[key] = value;
        else if (typeof value === 'string' && value) clean[key] = value.slice(0, 100);
      }
      gtag('event', name, clean);
    } catch { /* 計測の失敗でサイトを止めない */ }
  }

  /* ---------- 同意パネル（初回の案内と「アクセス解析の設定」） ---------- */
  const STATUS_TEXT = {
    granted: '現在の設定：アクセス解析を許可しています。',
    denied: '現在の設定：アクセス解析を許可していません。',
    none: '現在の設定：まだ選択していません（計測していません）。',
  };
  let panel = null;

  function buildPanel() {
    panel = document.createElement('section');
    panel.className = 'consent-panel';
    panel.id = 'consent-panel';
    panel.hidden = true;
    panel.tabIndex = -1;
    panel.setAttribute('aria-labelledby', 'consent-title');
    panel.innerHTML = `
      <div class="consent-inner">
        <p class="consent-title" id="consent-title">アクセス解析の設定</p>
        <p class="consent-text">CAT POV Libraryでは、サイトの改善を目的としてGoogle Analyticsによるアクセス解析を利用しています。許可した場合のみ、訪問状況や動画の利用状況を計測します。</p>
        <p class="consent-more">どちらを選んでも、動画の検索や再生などはこれまでどおり使えます。設定はフッターの「アクセス解析の設定」からいつでも変更できます。<a href="./privacy.html#analytics">くわしくはプライバシーポリシー</a></p>
        <p class="consent-status" aria-live="polite"></p>
        <div class="consent-actions">
          <button type="button" class="consent-button" data-consent="denied">許可しない</button>
          <button type="button" class="consent-button" data-consent="granted">許可する</button>
        </div>
        <button type="button" class="consent-close" aria-label="閉じる" hidden>×</button>
      </div>`;
    panel.addEventListener('click', (e) => {
      const choice = e.target.closest('[data-consent]')?.dataset.consent;
      if (choice) choose(choice);
      if (e.target.closest('.consent-close')) hidePanel();
    });
    panel.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !panel.querySelector('.consent-close').hidden) hidePanel(); });
    document.body.append(panel);
    window.addEventListener('resize', reserveSpace);
  }

  // パネルが本文の最後（フッター）を隠さないよう、パネルの高さぶん下に余白を取る
  function reserveSpace() {
    document.body.style.paddingBottom = panel && !panel.hidden ? `${panel.offsetHeight}px` : '';
  }

  function updateStatus(message) {
    const choice = readChoice();
    panel.querySelector('.consent-status').textContent = message || (canStore ? STATUS_TEXT[choice || 'none'] : 'このブラウザでは設定を保存できないため、アクセス解析は行いません。');
    for (const b of panel.querySelectorAll('[data-consent]')) {
      b.setAttribute('aria-pressed', String(b.dataset.consent === choice));
      b.disabled = !canStore;
    }
  }

  function showPanel({ fromSettings = false } = {}) {
    if (!panel) buildPanel();
    panel.classList.toggle('is-settings', fromSettings);
    panel.querySelector('.consent-close').hidden = !fromSettings;
    panel.querySelector('.consent-status').hidden = !fromSettings;
    updateStatus();
    panel.hidden = false;
    reserveSpace();
    if (fromSettings) {
      previousFocus = document.activeElement;
      panel.focus();
    }
  }

  function hidePanel() {
    panel.hidden = true;
    reserveSpace();
    previousFocus?.focus?.();
    previousFocus = null;
  }

  function choose(choice) {
    const wasSettings = panel.classList.contains('is-settings');
    if (!saveChoice(choice)) { // 保存できない場合は同意なしとして扱う
      stopTag();
      updateStatus('設定を保存できなかったため、アクセス解析は行いません。');
      return;
    }
    if (choice === 'granted') startTag(); else stopTag();
    if (wasSettings) {
      updateStatus(choice === 'granted'
        ? 'アクセス解析を許可しました。'
        : 'アクセス解析を停止しました。このブラウザの解析用Cookieを削除し、今後は計測しません（すでにGoogleへ送信されたデータは、この操作では削除されません）。');
    } else {
      hidePanel();
    }
  }

  function init() {
    if (ANALYTICS_PAUSED) { pause(); return; }
    discardOldConsent();
    for (const el of document.querySelectorAll('[data-analytics-settings]')) {
      el.addEventListener('click', (e) => { e.preventDefault(); showPanel({ fromSettings: true }); });
    }
    const choice = readChoice();
    if (choice === 'granted') startTag();
    else if (choice === null && canStore) showPanel();
  }

  window.catpovAnalytics = { track, paused: ANALYTICS_PAUSED, openSettings: () => { if (!ANALYTICS_PAUSED) showPanel({ fromSettings: true }); } };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
