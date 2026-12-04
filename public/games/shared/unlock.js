// Shared Course Unlock & VIP Activation Module for LearnPark
// Free: Grade 1 (g1) + alpha / home / pinyin
// Paid: Grades 2-6 (g2..g6) — unlocked once, shared across all games on this domain.
(() => {
  // 一键开关：设为 true 即可重新开启 2~6 年级付费激活码解锁
  const PAYWALL_ENABLED = false;
  const STORAGE_KEY = 'lp_vip_unlocked_v1';
  const DEVICE_KEY = 'lp_device_id_v1';
  const FREE_GRADES = new Set(['g1']);

  // Customizable payment display config
  const CONFIG = {
    price: '¥19.9',
    originPrice: '¥59',
    wechatQrUrl: '/pay-wechat.png',
    alipayQrUrl: '/pay-alipay.png',
    wechatId: '', // Fill in your WeChat ID here if you want a 1-tap copy button
    contactText: '扫码付款后，将付款截图发给老师领取专属激活码'
  };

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

  function normalizeCode(raw) {
    return String(raw || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
  }

  function isUnlocked() {
    if (!PAYWALL_ENABLED) return true;
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return false;
      const obj = JSON.parse(raw);
      return !!(obj && obj.unlocked === true);
    } catch (_) {
      return false;
    }
  }

  function isGradeUnlocked(gradeId) {
    if (!PAYWALL_ENABLED) return true;
    if (FREE_GRADES.has(gradeId)) return true;
    return isUnlocked();
  }

  async function activate(rawCode) {
    const code = normalizeCode(rawCode);
    if (!code) return { ok: false, error: '请输入激活码' };
    try {
      const res = await fetch('/api/redeem', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code, deviceId: getDeviceId() })
      });
      const data = await res.json();
      if (data && data.ok) {
        try {
          localStorage.setItem(STORAGE_KEY, JSON.stringify({
            unlocked: true,
            code,
            at: Date.now()
          }));
        } catch (_) {}
        window.dispatchEvent(new CustomEvent('lp-vip-changed', { detail: { unlocked: true } }));
        return { ok: true, remaining: data.remaining };
      }
      return { ok: false, error: (data && data.error) || '激活码无效，请核对后重试' };
    } catch (_) {
      return { ok: false, error: '网络校验失败，请稍后重试' };
    }
  }

  // Inject clean unlock modal styles & DOM on demand
  let modalEl = null;
  let onSuccessCb = null;

  function ensureModal() {
    if (modalEl) return modalEl;
    if (!document.getElementById('lp-unlock-style')) {
      const st = document.createElement('style');
      st.id = 'lp-unlock-style';
      st.textContent = `
        #lpUnlockMask {
          position: fixed; inset: 0; z-index: 9999;
          background: rgba(2, 6, 23, 0.84);
          backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px);
          display: none; align-items: center; justify-content: center;
          padding: 16px; font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
        }
        #lpUnlockMask.show { display: flex; }
        .lp-ucard {
          width: 100%; max-width: 390px;
          background: rgba(15, 23, 42, 0.98);
          border: 1.5px solid rgba(250, 204, 21, 0.45);
          border-radius: 20px; padding: 20px 18px;
          color: #f8fafc; box-shadow: 0 24px 60px rgba(0,0,0,0.65);
          display: flex; flex-direction: column; gap: 13px;
          position: relative;
        }
        .lp-uclose {
          position: absolute; top: 12px; right: 12px;
          width: 30px; height: 30px; border-radius: 50%;
          border: 1px solid rgba(148,163,184,0.3);
          background: rgba(30,41,59,0.9); color: #cbd5e1;
          font-size: 16px; cursor: pointer; display: grid; place-items: center;
        }
        .lp-uhead { text-align: center; }
        .lp-ubadge {
          display: inline-block; font-size: 11px; font-weight: 800;
          padding: 3px 10px; border-radius: 999px;
          background: rgba(250, 204, 21, 0.16); color: #fde047;
          border: 1px solid rgba(250, 204, 21, 0.4); margin-bottom: 6px;
        }
        .lp-uhead h2 { font-size: 19px; font-weight: 900; color: #fff; margin: 0; }
        .lp-uhead p { font-size: 12px; color: #94a3b8; margin-top: 4px; line-height: 1.5; }
        .lp-uperks {
          display: grid; grid-template-columns: 1fr 1fr; gap: 6px;
          background: rgba(30, 41, 59, 0.65); border-radius: 12px; padding: 10px 12px;
          font-size: 12px; color: #e2e8f0;
        }
        .lp-uqrWrap {
          display: flex; flex-direction: column; align-items: center; gap: 10px;
          background: rgba(30, 41, 59, 0.78);
          border: 1px solid rgba(148, 163, 184, 0.22);
          border-radius: 14px; padding: 12px;
        }
        .lp-upayTop {
          width: 100%; display: flex; align-items: center; justify-content: space-between; gap: 8px;
        }
        .lp-utabs {
          display: inline-flex; gap: 4px; background: rgba(15, 23, 42, 0.85);
          padding: 3px; border-radius: 10px; border: 1px solid rgba(148, 163, 184, 0.2);
        }
        .lp-utab {
          border: none; background: transparent; color: #94a3b8;
          padding: 5px 11px; border-radius: 7px; font-size: 12px; font-weight: 800;
          cursor: pointer; transition: all 0.12s;
        }
        .lp-utab.active-wx { background: #16a34a; color: #fff; }
        .lp-utab.active-ali { background: #0284c7; color: #fff; }
        .lp-uqrBox {
          width: 164px; height: 164px; flex-shrink: 0;
          border-radius: 12px; background: #fff; overflow: hidden;
          display: flex; align-items: center; justify-content: center;
          box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
        }
        .lp-uqrBox img { width: 100%; height: 100%; object-fit: contain; display: block; }
        .lp-upriceRow { display: flex; align-items: baseline; gap: 6px; }
        .lp-uprice { font-size: 22px; font-weight: 900; color: #fde047; }
        .lp-uorigin { font-size: 12px; color: #64748b; text-decoration: line-through; }
        .lp-uqrTip { font-size: 12px; color: #cbd5e1; text-align: center; line-height: 1.45; }
        .lp-uform { display: flex; gap: 8px; }
        .lp-uinput {
          flex: 1; min-width: 0;
          background: #0f172a; color: #fde047;
          border: 1.5px solid rgba(56, 189, 248, 0.45);
          border-radius: 10px; padding: 10px 12px;
          font-size: 14px; font-weight: 800; letter-spacing: 1px;
          outline: none; text-transform: uppercase;
        }
        .lp-uinput::placeholder { color: #64748b; font-weight: 500; letter-spacing: 0; text-transform: none; }
        .lp-usubmit {
          background: linear-gradient(135deg, #f59e0b, #ea580c);
          color: #fff; border: none; border-radius: 10px;
          padding: 0 16px; font-size: 14px; font-weight: 800; cursor: pointer;
          white-space: nowrap;
        }
        .lp-umsg { font-size: 12px; min-height: 16px; text-align: center; font-weight: 700; }
        .lp-umsg.err { color: #fb7185; }
        .lp-umsg.ok { color: #4ade80; }
      `;
      document.head.appendChild(st);
    }

    const mask = document.createElement('div');
    mask.id = 'lpUnlockMask';
    mask.innerHTML = `
      <div class="lp-ucard">
        <button class="lp-uclose" id="lpUClose" type="button" aria-label="关闭">✕</button>
        <div class="lp-uhead">
          <div class="lp-ubadge">👑 完整课程解锁</div>
          <h2 id="lpUTitle">解锁小学 2~6 年级全部课程</h2>
          <p>一年级永久免费 · 一次解锁口算塔防、读英语与打字全站通用</p>
        </div>
        <div class="lp-uperks">
          <div>✅ 2~6 年级口算塔防题库</div>
          <div>✅ 2~6 年级英语单词短语</div>
          <div>✅ 三大游戏全站通用</div>
          <div>✅ 本设备永久有效</div>
        </div>
        <div class="lp-uqrWrap">
          <div class="lp-upayTop">
            <div class="lp-upriceRow">
              <span class="lp-uprice">${CONFIG.price}</span>
              <span class="lp-uorigin">${CONFIG.originPrice}</span>
            </div>
            <div class="lp-utabs">
              <button class="lp-utab active-wx" id="lpTabWx" type="button">微信支付</button>
              <button class="lp-utab" id="lpTabAli" type="button">支付宝</button>
            </div>
          </div>
          <div class="lp-uqrBox">
            <img id="lpUQrImg" src="${CONFIG.wechatQrUrl}" alt="微信收款码" />
          </div>
          <div class="lp-uqrTip" id="lpUQrTip">微信长按或扫一扫付款 · ${CONFIG.contactText}</div>
        </div>
        <div class="lp-uform">
          <input class="lp-uinput" id="lpUInput" type="text" placeholder="输入课程激活码（如 LP-2026-VIP）" autocomplete="off" />
          <button class="lp-usubmit" id="lpUSubmit" type="button">立即解锁</button>
        </div>
        <div class="lp-umsg" id="lpUMsg"></div>
      </div>
    `;
    document.body.appendChild(mask);

    const input = mask.querySelector('#lpUInput');
    const msg = mask.querySelector('#lpUMsg');
    const qrImg = mask.querySelector('#lpUQrImg');
    const qrTip = mask.querySelector('#lpUQrTip');
    const tabWx = mask.querySelector('#lpTabWx');
    const tabAli = mask.querySelector('#lpTabAli');
    const close = () => mask.classList.remove('show');

    tabWx.addEventListener('click', () => {
      tabWx.className = 'lp-utab active-wx';
      tabAli.className = 'lp-utab';
      qrImg.src = CONFIG.wechatQrUrl;
      qrImg.alt = '微信收款码';
      qrTip.textContent = `微信长按或扫一扫付款 · ${CONFIG.contactText}`;
    });
    tabAli.addEventListener('click', () => {
      tabWx.className = 'lp-utab';
      tabAli.className = 'lp-utab active-ali';
      qrImg.src = CONFIG.alipayQrUrl;
      qrImg.alt = '支付宝收款码';
      qrTip.textContent = `支付宝扫一扫付款 · ${CONFIG.contactText}`;
    });

    mask.querySelector('#lpUClose').addEventListener('click', close);
    mask.addEventListener('click', (e) => { if (e.target === mask) close(); });

    const submitBtn = mask.querySelector('#lpUSubmit');
    const doActivate = async () => {
      const val = input.value.trim();
      if (!val) {
        msg.className = 'lp-umsg err';
        msg.textContent = '请输入激活码';
        return;
      }
      submitBtn.disabled = true;
      submitBtn.textContent = '验证中...';
      msg.className = 'lp-umsg';
      msg.textContent = '';
      const result = await activate(val);
      submitBtn.disabled = false;
      submitBtn.textContent = '立即解锁';
      if (result.ok) {
        msg.className = 'lp-umsg ok';
        msg.textContent = '🎉 激活成功！2~6 年级全部课程已解锁';
        setTimeout(() => {
          close();
          if (typeof onSuccessCb === 'function') onSuccessCb();
        }, 650);
      } else {
        msg.className = 'lp-umsg err';
        msg.textContent = result.error || '激活码无效，请核对后重试';
      }
    };

    submitBtn.addEventListener('click', doActivate);
    input.addEventListener('keydown', (e) => {
      e.stopPropagation();
      if (e.key === 'Enter') doActivate();
    });

    modalEl = mask;
    return mask;
  }

  function openUnlockModal(gradeLabel, onSuccess) {
    if (!PAYWALL_ENABLED) {
      if (typeof onSuccess === 'function') onSuccess();
      return;
    }
    const mask = ensureModal();
    onSuccessCb = onSuccess || null;
    const titleEl = mask.querySelector('#lpUTitle');
    const msgEl = mask.querySelector('#lpUMsg');
    const inputEl = mask.querySelector('#lpUInput');
    titleEl.textContent = gradeLabel
      ? `解锁「${gradeLabel}」及全部 2~6 年级课程`
      : '解锁小学 2~6 年级全部课程';
    msgEl.textContent = '';
    msgEl.className = 'lp-umsg';
    inputEl.value = '';
    mask.classList.add('show');
    setTimeout(() => inputEl.focus(), 60);
  }

  window.LEARNPARK_UNLOCK = {
    CONFIG,
    isPaywallEnabled: () => PAYWALL_ENABLED,
    isUnlocked,
    isGradeUnlocked,
    activate,
    openUnlockModal
  };
})();
