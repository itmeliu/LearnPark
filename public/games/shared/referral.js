/**
 * LearnPark Zero-Interruption Referral & Fission Module
 * - Captures ?ref=<code> on any page and persists attribution
 * - Quiet 🎁 modal for copying tasteful score-sharing copy + link
 * - Silent newcomer gift & silent activity-based activation (no modal spam)
 * - Syncs with Node.js + MySQL backend (/api/referral/*) with graceful local fallback
 */
(function (global) {
  'use strict';

  const DEVICE_KEY = 'lp_device_id_v1';
  const PENDING_REF_KEY = 'lp_pending_ref_v1';
  const ACTIVATED_KEY = 'lp_ref_activated_v1';
  const WELCOME_CLAIMED_KEY = 'lp_ref_welcome_claimed_v1';
  const CACHE_KEY = 'lp_ref_profile_cache_v1';

  const MILESTONES = [
    { count: 1, title: '领航员徽章', desc: '单次道具/复活之心即刻到账' },
    { count: 3, title: '解锁隐藏战机「虚空幻影」', desc: '星穹幸存者第 4 机体 + 萌果星空皮肤' },
    { count: 5, title: '开局特权加持', desc: '每局满能大招 / 额外摇一摇' },
    { count: 10, title: '传奇推广官', desc: '全站排行榜专属金色荣誉标识' }
  ];

  function getDeviceId() {
    try {
      let id = localStorage.getItem(DEVICE_KEY);
      if (!id) {
        id = 'd_' + Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
        localStorage.setItem(DEVICE_KEY, id);
      }
      return id;
    } catch (_) {
      return 'd_anon';
    }
  }

  function makeFallbackCode(deviceId) {
    let h = 2166136261;
    for (let i = 0; i < deviceId.length; i++) {
      h ^= deviceId.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return (h >>> 0).toString(36).padStart(6, '0').slice(0, 6);
  }

  function defaultProfile() {
    const dev = getDeviceId();
    return {
      refCode: makeFallbackCode(dev),
      totalReferrals: 0,
      rewards: {
        reviveHearts: 0,
        melonUpgrade: 0,
        melonShake: 0
      },
      newlyReceived: 0,
      offline: true
    };
  }

  let profile = (() => {
    try {
      const cached = JSON.parse(localStorage.getItem(CACHE_KEY) || 'null');
      return cached && cached.refCode ? Object.assign(defaultProfile(), cached) : defaultProfile();
    } catch (_) {
      return defaultProfile();
    }
  })();

  function saveCache() {
    try { localStorage.setItem(CACHE_KEY, JSON.stringify(profile)); } catch (_) {}
  }

  // 1. Capture ?ref= from URL immediately (also check parent URL if inside iframe)
  function captureRefFromUrl() {
    try {
      let ref = new URLSearchParams(location.search).get('ref');
      if (!ref && global.parent && global.parent !== global) {
        try {
          ref = new URLSearchParams(global.parent.location.search).get('ref');
        } catch (_) {}
      }
      ref = String(ref || '').trim().toLowerCase().replace(/[^a-z0-9]/g, '').slice(0, 12);
      if (!ref || ref === profile.refCode) return;
      if (localStorage.getItem(ACTIVATED_KEY)) return;
      if (!localStorage.getItem(PENDING_REF_KEY)) {
        localStorage.setItem(PENDING_REF_KEY, JSON.stringify({ refCode: ref, at: Date.now() }));
      }
    } catch (_) {}
  }

  function getPendingRef() {
    try {
      const raw = localStorage.getItem(PENDING_REF_KEY);
      if (!raw) return null;
      const d = JSON.parse(raw);
      return d && d.refCode ? d.refCode : null;
    } catch (_) {
      return null;
    }
  }

  // 2. Gentle non-blocking toast (never interrupts gameplay)
  function showGentleToast(msg) {
    if (typeof document === 'undefined' || !document.body) return;
    let el = document.getElementById('lpRefToast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'lpRefToast';
      el.style.cssText = [
        'position:fixed;top:16px;left:50%;transform:translate(-50%,-16px);z-index:9999;',
        'padding:8px 16px;border-radius:999px;background:rgba(15,23,42,0.92);color:#fef08a;',
        'border:1.5px solid rgba(250,204,21,0.7);font-size:13px;font-weight:800;',
        'box-shadow:0 8px 24px rgba(0,0,0,0.45);pointer-events:none;opacity:0;',
        'transition:opacity 0.22s,transform 0.22s;white-space:nowrap;max-width:92vw;overflow:hidden;text-overflow:ellipsis;',
        'font-family:-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;'
      ].join('');
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.style.opacity = '1';
    el.style.transform = 'translate(-50%,0)';
    clearTimeout(el._t);
    el._t = setTimeout(() => {
      el.style.opacity = '0';
      el.style.transform = 'translate(-50%,-16px)';
    }, 2600);
  }

  // 3. Sync profile & rewards with backend
  async function syncProfile(silent = true) {
    try {
      const dev = getDeviceId();
      const nick = global.LEARNPARK_BOARD?.getNickname?.() || '';
      const url = `/api/referral/me?deviceId=${encodeURIComponent(dev)}&nickname=${encodeURIComponent(nick)}`;
      const res = await fetch(url);
      if (!res.ok) return profile;
      const data = await res.json();
      if (!data || !data.ok) return profile;

      const prevRefs = profile.totalReferrals || 0;
      profile = {
        refCode: data.refCode || profile.refCode,
        totalReferrals: Number(data.totalReferrals || 0),
        rewards: {
          reviveHearts: Number(data.rewards?.reviveHearts || 0),
          melonUpgrade: Number(data.rewards?.melonUpgrade || 0),
          melonShake: Number(data.rewards?.melonShake || 0)
        },
        newlyReceived: Number(data.newlyReceived || 0),
        offline: false
      };
      saveCache();
      global.dispatchEvent(new CustomEvent('lp-referral-updated', { detail: profile }));

      const newly = profile.newlyReceived || Math.max(0, profile.totalReferrals - prevRefs);
      if (!silent && newly > 0) {
        showGentleToast(`🎉 ${newly} 位好友通过你的链接加入！复活之心与神技已到账`);
      }
      if (isWeChatBrowser()) syncMyRefToAddressBar();
      return profile;
    } catch (_) {
      return profile;
    }
  }

  // 4. Report real gameplay activity to activate pending referral (anti-bot)
  let activationInFlight = false;
  async function reportActivity(gameId, metricValue) {
    const refCode = getPendingRef();
    if (!refCode || activationInFlight) return false;
    try {
      if (localStorage.getItem(ACTIVATED_KEY)) return false;
    } catch (_) {}

    const threshold = gameId === 'melon-merge' ? 5 : 20;
    if ((metricValue || 0) < threshold) return false;

    activationInFlight = true;
    try {
      const res = await fetch('/api/referral/activate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          deviceId: getDeviceId(),
          nickname: global.LEARNPARK_BOARD?.getNickname?.() || '小飞侠',
          refCode,
          game: gameId
        })
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data && data.ok) {
        localStorage.setItem(ACTIVATED_KEY, '1');
        localStorage.removeItem(PENDING_REF_KEY);
        return true;
      }
      if (data && (data.code === 'ALREADY_ATTRIBUTED' || data.code === 'SELF_REFERRAL')) {
        localStorage.setItem(ACTIVATED_KEY, '1');
        localStorage.removeItem(PENDING_REF_KEY);
      }
    } catch (_) {
      // Retry next session if network unavailable
    } finally {
      activationInFlight = false;
    }
    return false;
  }

  // 5. Claim one-time newcomer welcome gift per game (silent, zero modal!)
  function claimNewcomerGift(gameId) {
    const refCode = getPendingRef();
    if (!refCode) return false;
    try {
      const key = `${WELCOME_CLAIMED_KEY}_${gameId}`;
      if (localStorage.getItem(key)) return false;
      localStorage.setItem(key, '1');
      return true;
    } catch (_) {
      return false;
    }
  }

  // 6. Consume banked reward (e.g. reviveHearts / melonUpgrade / melonShake)
  async function consumeReward(rewardType) {
    if (!profile.rewards || (profile.rewards[rewardType] || 0) <= 0) return false;
    profile.rewards[rewardType] = Math.max(0, profile.rewards[rewardType] - 1);
    saveCache();
    global.dispatchEvent(new CustomEvent('lp-referral-updated', { detail: profile }));

    try {
      await fetch('/api/referral/consume', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ deviceId: getDeviceId(), rewardType })
      });
    } catch (_) {}
    return true;
  }

  // 7. Build share URL & tasteful score-bragging copy
  function buildShareLink(gameId) {
    const base = 'https://learnboy.cn/';
    const q = new URLSearchParams();
    if (gameId && gameId !== 'home') q.set('game', gameId);
    q.set('ref', profile.refCode);
    return `${base}?${q.toString()}`;
  }

  function buildShareText(opts) {
    const { game = 'home', score = 0 } = opts || {};
    const url = buildShareLink(game);
    if (game === 'melon-merge') {
      return score > 0
        ? `我在《萌果大合成》合出了 ${score} 分！果冻物理超解压，手机点开直接玩（送你开局消除锤）：${url}`
        : `推荐一个超解压的网页大西瓜《萌果大合成》，免下载点开就玩（送你开局消除锤）：${url}`;
    }
    if (game === 'star-survivor') {
      return score > 0
        ? `我在《星穹幸存者》满屏雷电黑洞砍下 ${score} 分！免下载打开即玩（送你开局护盾+30血量）：${url}`
        : `推荐一款超爽的网页割草肉鸽《星穹幸存者》，点开直接开打（送你开局护盾+30血量）：${url}`;
    }
    return `发现一个免下载、手机电脑都能玩的宝藏游戏乐园 LearnPark，点开直接玩：${url}`;
  }

  function isWeChatBrowser() {
    return /MicroMessenger/i.test(navigator.userAgent || '');
  }

  function copyTextReliable(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(() => true).catch(() => fallbackExecCopy(text));
    }
    return Promise.resolve(fallbackExecCopy(text));
  }

  function fallbackExecCopy(text) {
    try {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.cssText = 'position:fixed;top:-9999px;left:-9999px;opacity:0;';
      document.body.appendChild(ta);
      ta.select();
      ta.setSelectionRange(0, text.length);
      const ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return !!ok;
    } catch (_) {
      return false;
    }
  }

  function syncMyRefToAddressBar(gameId) {
    try {
      const targetWin = (global.parent && global.parent !== global) ? global.parent : global;
      const curUrl = new URL(targetWin.location.href);
      if (gameId && gameId !== 'home') curUrl.searchParams.set('game', gameId);
      curUrl.searchParams.set('ref', profile.refCode);
      targetWin.history.replaceState({}, '', curUrl.pathname + curUrl.search + curUrl.hash);
    } catch (_) {}
  }

  function showWeChatGuide(copied) {
    if (typeof document === 'undefined' || !document.body) return;
    let el = document.getElementById('lpWxShareGuide');
    if (!el) {
      el = document.createElement('div');
      el.id = 'lpWxShareGuide';
      el.style.cssText = 'position:fixed;inset:0;z-index:10000;background:rgba(2,6,23,0.78);backdrop-filter:blur(4px);display:flex;flex-direction:column;align-items:flex-end;padding:18px 20px;color:#fff;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;';
      el.onclick = () => el.remove();
      document.body.appendChild(el);
    }
    el.innerHTML = `
      <div style="font-size:34px;line-height:1;margin-right:10px;">↗️</div>
      <div style="max-width:300px;margin-top:8px;padding:14px 16px;border-radius:16px;background:rgba(15,23,42,0.96);border:1.5px solid rgba(250,204,21,0.6);font-size:13.5px;line-height:1.65;text-align:left;">
        <div style="font-weight:900;color:#fde047;margin-bottom:4px;">发送给微信好友</div>
        <div>1. 点击右上角 <b>···</b> 直接「转发给朋友」（当前链接已自动带上你的专属邀请码）</div>
        <div style="margin-top:4px;">2. ${copied ? '专属文案也已复制到剪贴板，可直接去微信群粘贴发送' : '或复制专属链接直接粘贴给好友'}</div>
        <div style="margin-top:8px;font-size:11.5px;color:#94a3b8;">好友点开试玩后，奖励将自动到账 · 点击任意处关闭</div>
      </div>
    `;
  }

  async function shareNow(opts) {
    const text = buildShareText(opts);
    const url = buildShareLink(opts?.game);
    global.LEARNPARK_ANALYTICS?.track?.('referral_share_click', { game: opts?.game || 'home' });

    if (isWeChatBrowser()) {
      syncMyRefToAddressBar(opts?.game);
      const copied = await copyTextReliable(text);
      showWeChatGuide(copied);
      return true;
    }

    if (navigator.share) {
      try {
        await navigator.share({ title: 'LearnPark · 趣学游戏乐园', text, url });
        showGentleToast('📤 已调起分享，好友进入试玩后奖励自动到账');
        return true;
      } catch (err) {
        if (err && err.name === 'AbortError') return false;
      }
    }
    const copied = await copyTextReliable(text);
    if (copied) {
      showGentleToast('📋 已复制专属链接，发给好友试玩后奖励自动到账');
      return true;
    }
    window.prompt('长按复制下面这段专属分享文案发给好友：', text);
    return true;
  }

  // 8. Quiet, clean Referral Hub Modal (only shown when user clicks 🎁)
  let modalEl = null;
  function ensureModal() {
    if (modalEl) return modalEl;
    if (!document.getElementById('lp-ref-style')) {
      const st = document.createElement('style');
      st.id = 'lp-ref-style';
      st.textContent = `
        #lpRefMask {
          position:fixed;inset:0;z-index:9998;background:rgba(2,6,23,0.82);
          backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);
          display:none;align-items:center;justify-content:center;padding:16px;
          font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;
        }
        #lpRefMask.show { display:flex; }
        .lp-rcard {
          width:100%;max-width:440px;max-height:86dvh;overflow-y:auto;
          background:linear-gradient(180deg,rgba(15,23,42,0.98),rgba(9,14,30,0.99));
          border:1.5px solid rgba(250,204,21,0.45);border-radius:22px;padding:18px;
          color:#f8fafc;box-shadow:0 24px 64px rgba(0,0,0,0.7);position:relative;
          display:flex;flex-direction:column;gap:12px;
        }
        .lp-rclose {
          position:absolute;top:12px;right:12px;width:30px;height:30px;border-radius:50%;
          border:1px solid rgba(148,163,184,0.3);background:rgba(30,41,59,0.9);
          color:#cbd5e1;font-size:14px;cursor:pointer;display:grid;place-items:center;
        }
        .lp-rhead { text-align:center; }
        .lp-rhead h3 { font-size:19px;font-weight:900;margin:0;color:#fde047; }
        .lp-rhead p { font-size:12px;color:#94a3b8;margin:4px 0 0; }
        .lp-rbag {
          display:grid;grid-template-columns:repeat(3,1fr);gap:8px;
          background:rgba(30,41,59,0.6);border:1px solid rgba(148,163,184,0.18);
          border-radius:14px;padding:10px;text-align:center;
        }
        .lp-rbag-item span { display:block;font-size:11px;color:#94a3b8; }
        .lp-rbag-item b { display:block;font-size:17px;font-weight:900;color:#fef08a;margin-top:2px; }
        .lp-rlink-box {
          display:flex;gap:8px;align-items:center;background:#0b1120;
          border:1px solid rgba(56,189,248,0.35);border-radius:12px;padding:8px 10px;
        }
        .lp-rlink-box input {
          flex:1;min-width:0;background:none;border:none;color:#7dd3fc;
          font-size:12px;outline:none;font-family:monospace;
        }
        .lp-rbtn {
          border:none;border-radius:12px;padding:11px 14px;font-size:14px;font-weight:900;
          cursor:pointer;background:linear-gradient(135deg,#facc15,#f97316);color:#0f172a;
        }
        .lp-rbtn:active { transform:scale(0.97); }
        .lp-rmiles { display:flex;flex-direction:column;gap:7px; }
        .lp-rmile {
          display:flex;align-items:center;justify-content:space-between;gap:10px;
          padding:8px 11px;border-radius:11px;background:rgba(30,41,59,0.55);
          border:1px solid rgba(148,163,184,0.15);font-size:12px;
        }
        .lp-rmile.done { border-color:rgba(52,211,153,0.55);background:rgba(16,185,129,0.14); }
        .lp-rmile-t { font-weight:800;color:#f8fafc; }
        .lp-rmile-d { font-size:11px;color:#94a3b8;margin-top:1px; }
        .lp-rmile-tag {
          font-size:11px;font-weight:900;padding:2px 8px;border-radius:999px;
          background:rgba(148,163,184,0.2);color:#cbd5e1;white-space:nowrap;
        }
        .lp-rmile.done .lp-rmile-tag { background:rgba(16,185,129,0.3);color:#6ee7b7; }
      `;
      document.head.appendChild(st);
    }

    const mask = document.createElement('div');
    mask.id = 'lpRefMask';
    mask.innerHTML = `<div class="lp-rcard" id="lpRefCard"></div>`;
    document.body.appendChild(mask);
    mask.addEventListener('click', (e) => { if (e.target === mask) mask.classList.remove('show'); });
    modalEl = mask;
    return mask;
  }

  function openModal(opts) {
    const { game = 'home', score = 0 } = opts || {};
    const mask = ensureModal();
    const card = mask.querySelector('#lpRefCard');
    const link = buildShareLink(game);
    const total = profile.totalReferrals || 0;

    card.innerHTML = `
      <button class="lp-rclose" id="lpRClose" type="button" aria-label="关闭">✕</button>
      <div class="lp-rhead">
        <h3>🎁 邀请好友 · 双向领福利</h3>
        <p>好友点链接试玩即领开局见面礼，你同步获得跨局道具与复活之心</p>
      </div>
      <div class="lp-rbag">
        <div class="lp-rbag-item"><span>❤️ 复活之心</span><b>${profile.rewards.reviveHearts || 0}</b></div>
        <div class="lp-rbag-item"><span>🪄 进化魔杖</span><b>${profile.rewards.melonUpgrade || 0}</b></div>
        <div class="lp-rbag-item"><span>🤝 已邀请好友</span><b>${total} 人</b></div>
      </div>
      <div class="lp-rlink-box">
        <input id="lpRLinkInp" readonly value="${link}" />
      </div>
      <button class="lp-rbtn" id="lpRShareBtn" type="button">📋 一键复制专属分享文案</button>
      <div class="lp-rmiles">
        ${MILESTONES.map(m => `
          <div class="lp-rmile ${total >= m.count ? 'done' : ''}">
            <div>
              <div class="lp-rmile-t">邀请 ${m.count} 人 · ${m.title}</div>
              <div class="lp-rmile-d">${m.desc}</div>
            </div>
            <span class="lp-rmile-tag">${total >= m.count ? '已达成' : `${total}/${m.count}`}</span>
          </div>
        `).join('')}
      </div>
    `;

    card.querySelector('#lpRClose').onclick = () => mask.classList.remove('show');
    card.querySelector('#lpRLinkInp').onclick = (e) => e.target.select();
    card.querySelector('#lpRShareBtn').onclick = () => shareNow({ game, score });
    mask.classList.add('show');
    syncProfile(true);
  }

  captureRefFromUrl();
  setTimeout(() => syncProfile(false), 1200);

  global.LEARNPARK_REFERRAL = {
    getProfile: () => profile,
    syncProfile,
    reportActivity,
    claimNewcomerGift,
    consumeReward,
    buildShareLink,
    buildShareText,
    shareNow,
    openModal,
    showGentleToast
  };
})(window);
