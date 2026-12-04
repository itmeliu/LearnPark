/**
 * LearnPark Unified H5 Ad & Platform SDK Adapter
 * Automatically routes ad calls to:
 *   1. CrazyGames SDK v3 (window.CrazyGames.SDK)
 *   2. Poki SDK (window.PokiSDK)
 *   3. Google AdSense H5 Games Ads (window.adBreak / adConfig)
 *   4. Graceful fallback when no ad network is active yet
 */
(function (global) {
  'use strict';

  // Replace with your real Google AdSense Publisher ID once approved (e.g. 'ca-pub-1234567890123456')
  const ADSENSE_CLIENT_ID = '';
  // Set true while testing AdSense H5 Games Ads before production approval
  const ADSENSE_TEST_MODE = false;

  let initialized = false;
  let lastInterstitialAt = 0;
  const MIN_INTERSTITIAL_GAP_MS = 60 * 1000;

  function detectProvider() {
    if (global.CrazyGames && global.CrazyGames.SDK) return 'crazygames';
    if (global.PokiSDK) return 'poki';
    if (typeof global.adBreak === 'function') return 'adsense';
    try {
      if (global.parent && global.parent !== global) {
        if (global.parent.CrazyGames && global.parent.CrazyGames.SDK) return 'crazygames_parent';
        if (global.parent.PokiSDK) return 'poki_parent';
        if (typeof global.parent.adBreak === 'function') return 'adsense_parent';
      }
    } catch (_) {
      // Cross-origin parent, ignore
    }
    return 'none';
  }

  function injectAdSenseH5IfConfigured() {
    if (!ADSENSE_CLIENT_ID || typeof document === 'undefined') return;
    if (document.querySelector('script[data-lp-adsense]')) return;

    global.adsbygoogle = global.adsbygoogle || [];
    global.adBreak = function (o) { global.adsbygoogle.push(o); };
    global.adConfig = function (o) { global.adsbygoogle.push(o); };

    const s = document.createElement('script');
    s.async = true;
    s.dataset.lpAdsense = '1';
    s.setAttribute('data-ad-client', ADSENSE_CLIENT_ID);
    s.setAttribute('data-ad-frequency-hint', '45s');
    if (ADSENSE_TEST_MODE) s.setAttribute('data-adbreak-test', 'on');
    s.crossOrigin = 'anonymous';
    s.src = 'https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js';
    document.head.appendChild(s);

    global.adConfig({ preloadAdBreaks: 'on', sound: 'on' });
  }

  async function init() {
    if (initialized) return;
    initialized = true;
    injectAdSenseH5IfConfigured();

    const provider = detectProvider();
    try {
      if (provider === 'crazygames' && global.CrazyGames.SDK.init) {
        await global.CrazyGames.SDK.init();
      } else if (provider === 'poki' && global.PokiSDK.init) {
        await global.PokiSDK.init();
      }
    } catch (_) {
      // Non-fatal init error
    }
  }

  function gameplayStart() {
    const provider = detectProvider();
    try {
      if (provider === 'crazygames') global.CrazyGames.SDK.game?.gameplayStart?.();
      else if (provider === 'crazygames_parent') global.parent.CrazyGames.SDK.game?.gameplayStart?.();
      else if (provider === 'poki') global.PokiSDK.gameplayStart?.();
      else if (provider === 'poki_parent') global.parent.PokiSDK.gameplayStart?.();
    } catch (_) {}
  }

  function gameplayStop() {
    const provider = detectProvider();
    try {
      if (provider === 'crazygames') global.CrazyGames.SDK.game?.gameplayStop?.();
      else if (provider === 'crazygames_parent') global.parent.CrazyGames.SDK.game?.gameplayStop?.();
      else if (provider === 'poki') global.PokiSDK.gameplayStop?.();
      else if (provider === 'poki_parent') global.parent.PokiSDK.gameplayStop?.();
    } catch (_) {}
  }

  function happytime() {
    const provider = detectProvider();
    try {
      if (provider === 'crazygames') global.CrazyGames.SDK.game?.happytime?.();
      else if (provider === 'crazygames_parent') global.parent.CrazyGames.SDK.game?.happytime?.();
    } catch (_) {}
  }

  /**
   * Show an interstitial / midgame ad at natural breaks (e.g. retry / game over).
   * Always invokes onDone() so gameplay never stalls.
   */
  function showInterstitial(placementName, opts) {
    const { onPause, onResume, onDone } = opts || {};
    const finish = () => {
      try { onResume && onResume(); } catch (_) {}
      try { onDone && onDone(); } catch (_) {}
    };

    const now = Date.now();
    if (now - lastInterstitialAt < MIN_INTERSTITIAL_GAP_MS) {
      finish();
      return;
    }

    const provider = detectProvider();
    if (provider === 'none') {
      finish();
      return;
    }

    lastInterstitialAt = now;
    try {
      if (provider === 'crazygames' || provider === 'crazygames_parent') {
        const sdk = provider === 'crazygames' ? global.CrazyGames.SDK : global.parent.CrazyGames.SDK;
        sdk.ad.requestAd('midgame', {
          adStarted: () => { onPause && onPause(); },
          adFinished: () => finish(),
          adError: () => finish()
        });
        return;
      }

      if (provider === 'poki' || provider === 'poki_parent') {
        const sdk = provider === 'poki' ? global.PokiSDK : global.parent.PokiSDK;
        onPause && onPause();
        Promise.resolve(sdk.commercialBreak()).finally(finish);
        return;
      }

      if (provider === 'adsense' || provider === 'adsense_parent') {
        const adBreakFn = provider === 'adsense' ? global.adBreak : global.parent.adBreak;
        adBreakFn({
          type: 'next',
          name: placementName || 'game_over_retry',
          beforeAd: () => { onPause && onPause(); },
          afterAd: () => { onResume && onResume(); },
          adBreakDone: () => { onDone && onDone(); }
        });
        return;
      }
    } catch (_) {}

    finish();
  }

  /**
   * Show a rewarded video ad (revive, refill prop, bonus powerup).
   * Calls onReward() if watched/granted, otherwise onCancel().
   */
  function showRewarded(placementName, opts) {
    const { onPause, onResume, onReward, onCancel } = opts || {};
    const provider = detectProvider();

    // Before live ad network is approved/active, grant reward smoothly so players aren't blocked
    if (provider === 'none') {
      try { onReward && onReward({ simulated: true }); } catch (_) {}
      return;
    }

    try {
      if (provider === 'crazygames' || provider === 'crazygames_parent') {
        const sdk = provider === 'crazygames' ? global.CrazyGames.SDK : global.parent.CrazyGames.SDK;
        sdk.ad.requestAd('rewarded', {
          adStarted: () => { onPause && onPause(); },
          adFinished: () => {
            onResume && onResume();
            onReward && onReward({ provider });
          },
          adError: () => {
            onResume && onResume();
            onCancel && onCancel('ad_error');
          }
        });
        return;
      }

      if (provider === 'poki' || provider === 'poki_parent') {
        const sdk = provider === 'poki' ? global.PokiSDK : global.parent.PokiSDK;
        onPause && onPause();
        Promise.resolve(sdk.rewardedBreak()).then((success) => {
          onResume && onResume();
          if (success) onReward && onReward({ provider });
          else onCancel && onCancel('dismissed');
        }).catch(() => {
          onResume && onResume();
          onCancel && onCancel('ad_error');
        });
        return;
      }

      if (provider === 'adsense' || provider === 'adsense_parent') {
        const adBreakFn = provider === 'adsense' ? global.adBreak : global.parent.adBreak;
        let rewarded = false;
        adBreakFn({
          type: 'reward',
          name: placementName || 'reward_bonus',
          beforeAd: () => { onPause && onPause(); },
          afterAd: () => { onResume && onResume(); },
          beforeReward: (showAdFn) => { showAdFn(); },
          adDismissed: () => { onCancel && onCancel('dismissed'); },
          adViewed: () => {
            rewarded = true;
            onReward && onReward({ provider });
          },
          adBreakDone: (info) => {
            if (!rewarded && info && info.breakStatus !== 'viewed' && info.breakStatus !== 'dismissed') {
              onCancel && onCancel(info.breakStatus || 'unavailable');
            }
          }
        });
        return;
      }
    } catch (_) {}

    onCancel && onCancel('error');
  }

  global.LEARNPARK_ADS = {
    init,
    detectProvider,
    gameplayStart,
    gameplayStop,
    happytime,
    showInterstitial,
    showRewarded
  };

  init();
})(window);
