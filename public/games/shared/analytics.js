/**
 * LearnPark Lightweight Analytics (UV / PV / Foreground Dwell Time / Game Events)
 * - Uses persistent lp_device_id_v1 for UV deduplication
 * - Uses Beijing Time (UTC+8) for daily bucket slicing
 * - Deduplicates parent Hub + child iframe so PV and dwell time are never double-counted
 * - Uses navigator.sendBeacon on visibilitychange / pagehide so closing the browser never drops dwell time
 */
(function (global) {
  'use strict';

  const DEVICE_KEY = 'lp_device_id_v1';
  const SESSION_KEY = 'lp_session_id_v1';
  const LOCAL_SUMMARY_KEY = 'lp_local_analytics_v1';

  // Optional: fill in your GA4 Measurement ID (e.g. 'G-XXXXXXXXXX') to also sync with Google Analytics 4
  const GA4_MEASUREMENT_ID = '';
  const TRACK_ENDPOINT = '/api/track';

  const isEmbeddedInHub = (function () {
    try {
      return Boolean(
        global.self !== global.top &&
        global.top &&
        global.top.LEARNPARK_ANALYTICS
      );
    } catch (_) {
      return false;
    }
  })();

  function getBeijingDateStr(ms) {
    const d = new Date((ms || Date.now()) + 8 * 3600 * 1000);
    return d.toISOString().slice(0, 10);
  }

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

  function getSessionId() {
    try {
      let sid = sessionStorage.getItem(SESSION_KEY);
      if (!sid) {
        sid = 's_' + Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
        sessionStorage.setItem(SESSION_KEY, sid);
      }
      return sid;
    } catch (_) {
      return 's_' + Date.now().toString(36);
    }
  }

  function detectGameId() {
    const p = location.pathname || '/';
    const m = p.match(/\/games\/([a-z0-9-]+)\//i);
    if (m) return m[1].toLowerCase();
    const hashM = (location.hash || '').match(/^#\/game\/([a-z0-9-]+)$/i);
    if (hashM) return hashM[1].toLowerCase();
    const qGame = new URLSearchParams(location.search).get('game');
    if (qGame) return qGame.toLowerCase();
    return 'home';
  }

  // If running inside LearnPark's own Hub iframe, delegate custom events to top window
  // and skip duplicate page_view / dwell timers.
  if (isEmbeddedInHub) {
    const selfGame = detectGameId();
    global.LEARNPARK_ANALYTICS = {
      track: function (eventName, extra) {
        if (
          eventName === 'page_view' ||
          eventName === 'dwell_heartbeat' ||
          eventName === 'page_leave'
        ) {
          return;
        }
        try {
          global.top.LEARNPARK_ANALYTICS.track(
            eventName,
            Object.assign({ game: selfGame }, extra || {})
          );
        } catch (_) {}
      },
      flushDwell: function () {},
      getDeviceId: getDeviceId,
      getSessionId: getSessionId,
      getLocalSummary: function () {
        try {
          return global.top.LEARNPARK_ANALYTICS.getLocalSummary();
        } catch (_) {
          return {};
        }
      }
    };
    return;
  }

  function injectGA4IfConfigured() {
    if (!GA4_MEASUREMENT_ID || typeof document === 'undefined') return;
    if (document.querySelector('script[data-lp-ga4]')) return;

    global.dataLayer = global.dataLayer || [];
    global.gtag = function () { global.dataLayer.push(arguments); };
    global.gtag('js', new Date());
    global.gtag('config', GA4_MEASUREMENT_ID, { send_page_view: true });

    const s = document.createElement('script');
    s.async = true;
    s.dataset.lpGa4 = '1';
    s.src = 'https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(GA4_MEASUREMENT_ID);
    document.head.appendChild(s);
  }

  function updateLocalSummary(eventName, game, dwellSec) {
    try {
      const today = getBeijingDateStr();
      const data = JSON.parse(localStorage.getItem(LOCAL_SUMMARY_KEY) || '{}');
      if (!data.days) data.days = {};
      if (!data.days[today]) data.days[today] = { pv: 0, dwellSec: 0, games: {} };
      if (eventName === 'page_view' || eventName === 'game_open') {
        data.days[today].pv += 1;
        data.days[today].games[game] = (data.days[today].games[game] || 0) + 1;
      }
      if (dwellSec > 0) {
        data.days[today].dwellSec = Math.round((data.days[today].dwellSec + dwellSec) * 10) / 10;
      }
      const keys = Object.keys(data.days).sort();
      while (keys.length > 14) delete data.days[keys.shift()];
      localStorage.setItem(LOCAL_SUMMARY_KEY, JSON.stringify(data));
    } catch (_) {}
  }

  function sendPayload(payload, preferBeacon) {
    const body = JSON.stringify(payload);
    if (preferBeacon && navigator.sendBeacon) {
      try {
        const blob = new Blob([body], { type: 'application/json' });
        if (navigator.sendBeacon(TRACK_ENDPOINT, blob)) return;
      } catch (_) {}
    }
    try {
      fetch(TRACK_ENDPOINT, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body,
        keepalive: true
      }).catch(() => {});
    } catch (_) {}
  }

  let currentGame = detectGameId();
  let visibleSince = document.visibilityState === 'hidden' ? null : Date.now();
  let accumulatedMs = 0;

  function emitPayload(eventName, extra) {
    const game = (extra && extra.game) || currentGame || detectGameId();
    const payload = Object.assign(
      {
        event: eventName,
        deviceId: getDeviceId(),
        sessionId: getSessionId(),
        game,
        path: location.pathname + location.search + location.hash,
        referrer: document.referrer || '',
        screen: `${window.screen?.width || 0}x${window.screen?.height || 0}`,
        ts: Date.now()
      },
      extra || {}
    );

    if (eventName === 'page_view' || eventName === 'game_open') {
      updateLocalSummary(eventName, game, 0);
    }
    if (payload.dwellSec > 0) {
      updateLocalSummary('dwell', game, payload.dwellSec);
    }

    sendPayload(payload, eventName === 'page_leave' || eventName === 'dwell_heartbeat');

    if (typeof global.gtag === 'function') {
      try {
        global.gtag('event', eventName, Object.assign({ game_id: game }, extra || {}));
      } catch (_) {}
    }
  }

  function flushDwell(reason, targetGame) {
    if (visibleSince !== null) {
      accumulatedMs += Math.max(0, Date.now() - visibleSince);
      visibleSince = document.visibilityState === 'hidden' ? null : Date.now();
    }
    const sec = Math.round(accumulatedMs / 1000);
    if (sec >= 1) {
      accumulatedMs = 0;
      emitPayload(reason || 'dwell_heartbeat', {
        game: targetGame || currentGame,
        dwellSec: sec
      });
    }
  }

  function track(eventName, extra) {
    if (eventName === 'game_open' && extra && extra.game) {
      const nextGame = String(extra.game).toLowerCase();
      if (nextGame !== currentGame) {
        flushDwell('dwell_heartbeat', currentGame);
        currentGame = nextGame;
      }
    }
    emitPayload(eventName, extra);
  }

  window.addEventListener('hashchange', () => {
    const nextGame = detectGameId();
    if (nextGame !== currentGame) {
      flushDwell('dwell_heartbeat', currentGame);
      const prevGame = currentGame;
      currentGame = nextGame;
      if (nextGame !== 'home' && nextGame !== prevGame) {
        emitPayload('game_open', { game: nextGame });
      }
    }
  });

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') {
      flushDwell('page_leave', currentGame);
      visibleSince = null;
    } else {
      visibleSince = Date.now();
    }
  });

  window.addEventListener('pagehide', () => flushDwell('page_leave', currentGame));
  setInterval(() => {
    if (document.visibilityState === 'visible') flushDwell('dwell_heartbeat', currentGame);
  }, 30000);

  injectGA4IfConfigured();
  emitPayload('page_view', { game: currentGame });

  global.LEARNPARK_ANALYTICS = {
    track,
    flushDwell,
    getDeviceId,
    getSessionId,
    getLocalSummary: () => {
      try { return JSON.parse(localStorage.getItem(LOCAL_SUMMARY_KEY) || '{}'); }
      catch (_) { return {}; }
    }
  };
})(window);
