// Shared Daily / Weekly / Monthly Leaderboard Module for LearnPark
(() => {
  const DEVICE_KEY = 'lp_device_id_v1';
  const NICK_KEY = 'lp_player_nick_v1';
  const GRADE_MAP = { g1: '1年级', g2: '2年级', g3: '3年级', g4: '4年级', g5: '5年级', g6: '6年级' };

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

  function getNickname() {
    try {
      let nick = localStorage.getItem(NICK_KEY);
      if (!nick) {
        nick = '小飞侠' + (100 + Math.floor(Math.random() * 900));
        localStorage.setItem(NICK_KEY, nick);
      }
      return nick;
    } catch (_) {
      return '神秘小飞侠';
    }
  }

  async function setNickname(raw) {
    const clean = String(raw || '').replace(/[\r\n\t<>]/g, '').trim().slice(0, 12);
    if (!clean) return false;
    try { localStorage.setItem(NICK_KEY, clean); } catch (_) {}
    try {
      await fetch('/api/profile', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ deviceId: getDeviceId(), nickname: clean })
      });
    } catch (_) {}
    window.dispatchEvent(new CustomEvent('lp-nick-changed', { detail: { nickname: clean } }));
    return true;
  }

  async function submitScore({ game, grade = '', score = 0, kills = 0, wpm = 0, acc = 100, maxCombo = 0 }) {
    if (!score || score <= 0) return { ok: false };
    try {
      const res = await fetch('/api/score', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          game,
          deviceId: getDeviceId(),
          nickname: getNickname(),
          grade,
          score: Math.round(score),
          kills: Math.round(kills),
          wpm: Math.round(wpm),
          acc: Math.round(acc),
          maxCombo: Math.round(maxCombo)
        })
      });
      return await res.json();
    } catch (_) {
      return { ok: false };
    }
  }

  function escHtml(s) {
    return String(s || '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  let modalEl = null;
  let curGame = 'english';
  let curPeriod = 'day';

  function ensureModal() {
    if (modalEl) return modalEl;
    if (!document.getElementById('lp-board-style')) {
      const st = document.createElement('style');
      st.id = 'lp-board-style';
      st.textContent = `
        #lpBoardMask {
          position: fixed; inset: 0; z-index: 9998;
          background: rgba(2, 6, 23, 0.84);
          backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px);
          display: none; align-items: center; justify-content: center;
          padding: 14px; font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
        }
        #lpBoardMask.show { display: flex; }
        .lp-bcard {
          width: 100%; max-width: 440px; max-height: 86dvh;
          background: rgba(15, 23, 42, 0.98);
          border: 1.5px solid rgba(56, 189, 248, 0.42);
          border-radius: 20px; padding: 16px;
          color: #f8fafc; box-shadow: 0 24px 60px rgba(0,0,0,0.65);
          display: flex; flex-direction: column; gap: 11px; position: relative;
        }
        .lp-bclose {
          position: absolute; top: 12px; right: 12px;
          width: 30px; height: 30px; border-radius: 50%;
          border: 1px solid rgba(148,163,184,0.3);
          background: rgba(30,41,59,0.9); color: #cbd5e1;
          font-size: 15px; cursor: pointer; display: grid; place-items: center;
        }
        .lp-bhead { text-align: center; }
        .lp-bhead h2 {
          font-size: 19px; font-weight: 900; margin: 0;
          background: linear-gradient(90deg, #fde047, #38bdf8, #c084fc);
          -webkit-background-clip: text; -webkit-text-fill-color: transparent;
        }
        .lp-bnickRow {
          display: flex; align-items: center; justify-content: space-between; gap: 8px;
          background: rgba(30, 41, 59, 0.68); border: 1px solid rgba(148,163,184,0.2);
          border-radius: 10px; padding: 7px 10px; font-size: 12px; color: #cbd5e1;
        }
        .lp-bnickRow b { color: #fde047; }
        .lp-bnickEdit {
          display: flex; align-items: center; gap: 6px; flex: 1;
        }
        .lp-bnickInput {
          flex: 1; min-width: 0; background: #0f172a; color: #fff;
          border: 1px solid #38bdf8; border-radius: 7px; padding: 4px 8px; font-size: 12px; outline: none;
        }
        .lp-bminiBtn {
          background: rgba(56, 189, 248, 0.2); color: #7dd3fc;
          border: 1px solid rgba(56, 189, 248, 0.4); border-radius: 7px;
          padding: 4px 9px; font-size: 11px; font-weight: 800; cursor: pointer; white-space: nowrap;
        }
        .lp-btabs {
          display: grid; gap: 6px;
        }
        .lp-btabs.cols-2 { grid-template-columns: 1fr 1fr; }
        .lp-btabs.cols-3 { grid-template-columns: 1fr 1fr 1fr; }
        .lp-btabs.cols-4 { grid-template-columns: repeat(4, 1fr); }
        .lp-btabs.cols-5 { grid-template-columns: repeat(5, 1fr); }
        .lp-btabs.cols-6 { grid-template-columns: repeat(3, 1fr); }
        @media (min-width: 520px) { .lp-btabs.cols-6 { grid-template-columns: repeat(4, 1fr); } }
        .lp-btab {
          background: rgba(30, 41, 59, 0.85); color: #94a3b8;
          border: 1.5px solid rgba(148,163,184,0.2); border-radius: 10px;
          padding: 7px 6px; font-size: 13px; font-weight: 800; cursor: pointer;
          transition: all 0.12s;
        }
        .lp-btab.active {
          background: rgba(14, 165, 233, 0.22); border-color: #38bdf8; color: #fff;
        }
        .lp-btab.active-gold {
          background: rgba(250, 204, 21, 0.18); border-color: #facc15; color: #fde047;
        }
        .lp-blist {
          flex: 1; overflow-y: auto; display: flex; flex-direction: column; gap: 6px;
          min-height: 180px; max-height: 360px; padding-right: 2px;
        }
        .lp-brow {
          display: flex; align-items: center; gap: 10px;
          background: rgba(30, 41, 59, 0.65); border: 1px solid rgba(148,163,184,0.14);
          border-radius: 11px; padding: 8px 11px;
        }
        .lp-brow.me {
          background: rgba(56, 189, 248, 0.16); border-color: rgba(56, 189, 248, 0.55);
        }
        .lp-brank {
          width: 28px; text-align: center; font-size: 15px; font-weight: 900; color: #94a3b8; flex-shrink: 0;
        }
        .lp-binfo { flex: 1; min-width: 0; }
        .lp-bname {
          font-size: 13.5px; font-weight: 800; color: #f8fafc;
          display: flex; align-items: center; gap: 5px;
        }
        .lp-bname span.txt { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .lp-btag {
          font-size: 10px; padding: 1px 6px; border-radius: 999px;
          background: rgba(148,163,184,0.18); color: #cbd5e1; flex-shrink: 0;
        }
        .lp-btag.meTag { background: rgba(56,189,248,0.28); color: #7dd3fc; }
        .lp-bsub { font-size: 11px; color: #94a3b8; margin-top: 2px; }
        .lp-bscore {
          font-size: 16px; font-weight: 900; color: #fde047;
          font-variant-numeric: tabular-nums; flex-shrink: 0;
        }
        .lp-bempty {
          text-align: center; color: #64748b; font-size: 13px; padding: 48px 12px; line-height: 1.7;
        }
        .lp-bfoot {
          background: rgba(15, 23, 42, 0.9); border: 1px solid rgba(250, 204, 21, 0.28);
          border-radius: 11px; padding: 8px 12px;
          display: flex; align-items: center; justify-content: space-between;
          font-size: 12px; color: #e2e8f0; font-weight: 700;
        }
        .lp-bfoot b { color: #fde047; }
      `;
      document.head.appendChild(st);
    }

    const mask = document.createElement('div');
    mask.id = 'lpBoardMask';
    mask.innerHTML = `
      <div class="lp-bcard">
        <button class="lp-bclose" id="lpBClose" type="button" aria-label="关闭">✕</button>
        <div class="lp-bhead"><h2>🏆 LearnPark 荣耀排行榜</h2></div>

        <div class="lp-bnickRow" id="lpBNickRow">
          <span>我的昵称：<b id="lpBNickText"></b></span>
          <button class="lp-bminiBtn" id="lpBEditNick" type="button">✏️ 改名</button>
        </div>

        <div class="lp-btabs cols-6" id="lpBGameTabs">
          <button class="lp-btab" data-game="melon" type="button">🍉 西瓜</button>
          <button class="lp-btab" data-game="survivor" type="button">💠 幸存</button>
          <button class="lp-btab" data-game="poetry" type="button">🏮 飞花</button>
          <button class="lp-btab" data-game="chinese" type="button">📜 成语</button>
          <button class="lp-btab" data-game="math" type="button">🧮 口算</button>
          <button class="lp-btab" data-game="english" type="button">🎙️ 英语</button>
          <button class="lp-btab" data-game="typing" type="button">⚡ 打字</button>
        </div>

        <div class="lp-btabs cols-3" id="lpBPeriodTabs">
          <button class="lp-btab" data-period="day" type="button">🔥 日榜</button>
          <button class="lp-btab" data-period="week" type="button">📅 周榜</button>
          <button class="lp-btab" data-period="month" type="button">🏆 月榜</button>
        </div>

        <div class="lp-blist" id="lpBList"><div class="lp-bempty">加载榜单中...</div></div>
        <div class="lp-bfoot" id="lpBFoot"><span>我的排名：-</span><span>共 0 人上榜</span></div>
      </div>
    `;
    document.body.appendChild(mask);

    const close = () => mask.classList.remove('show');
    mask.querySelector('#lpBClose').addEventListener('click', close);
    mask.addEventListener('click', (e) => { if (e.target === mask) close(); });

    mask.querySelector('#lpBGameTabs').addEventListener('click', (e) => {
      const b = e.target.closest('[data-game]');
      if (!b) return;
      curGame = b.dataset.game;
      loadAndRender();
    });
    mask.querySelector('#lpBPeriodTabs').addEventListener('click', (e) => {
      const b = e.target.closest('[data-period]');
      if (!b) return;
      curPeriod = b.dataset.period;
      loadAndRender();
    });

    const nickRow = mask.querySelector('#lpBNickRow');
    function renderNickDisplay() {
      nickRow.innerHTML = `
        <span>我的昵称：<b id="lpBNickText">${escHtml(getNickname())}</b></span>
        <button class="lp-bminiBtn" id="lpBEditNick" type="button">✏️ 改名</button>
      `;
      nickRow.querySelector('#lpBEditNick').addEventListener('click', () => {
        nickRow.innerHTML = `
          <div class="lp-bnickEdit">
            <input class="lp-bnickInput" id="lpBNickInp" maxlength="12" value="${escHtml(getNickname())}" placeholder="输入 1~12 字昵称" />
            <button class="lp-bminiBtn" id="lpBSaveNick" type="button">保存</button>
          </div>
        `;
        const inp = nickRow.querySelector('#lpBNickInp');
        inp.focus(); inp.select();
        const save = async () => {
          const v = inp.value.trim();
          if (v) await setNickname(v);
          renderNickDisplay();
          loadAndRender();
        };
        nickRow.querySelector('#lpBSaveNick').addEventListener('click', save);
        inp.addEventListener('keydown', (ev) => { ev.stopPropagation(); if (ev.key === 'Enter') save(); });
      });
    }
    mask._renderNickDisplay = renderNickDisplay;
    renderNickDisplay();

    modalEl = mask;
    return mask;
  }

  async function loadAndRender() {
    const mask = ensureModal();
    mask.querySelectorAll('#lpBGameTabs .lp-btab').forEach(b => {
      b.classList.toggle('active', b.dataset.game === curGame);
    });
    mask.querySelectorAll('#lpBPeriodTabs .lp-btab').forEach(b => {
      b.classList.toggle('active-gold', b.dataset.period === curPeriod);
    });

    const listEl = mask.querySelector('#lpBList');
    const footEl = mask.querySelector('#lpBFoot');
    listEl.innerHTML = '<div class="lp-bempty">加载榜单中...</div>';

    try {
      const url = `/api/leaderboard?game=${encodeURIComponent(curGame)}&period=${encodeURIComponent(curPeriod)}&deviceId=${encodeURIComponent(getDeviceId())}`;
      const res = await fetch(url);
      const data = await res.json();
      if (!data || !data.ok) throw new Error('load failed');

      const items = data.items || [];
      if (items.length === 0) {
        const pLabel = { day: '今日', week: '本周', month: '本月' }[curPeriod];
        listEl.innerHTML = `<div class="lp-bempty">✨ ${pLabel}还没有人上榜<br/>快去打一局抢占榜首吧！</div>`;
      } else {
        listEl.innerHTML = items.map(it => {
          const medal = it.rank === 1 ? '🥇' : (it.rank === 2 ? '🥈' : (it.rank === 3 ? '🥉' : it.rank));
          const gLabel = GRADE_MAP[it.grade] || '';
          const sub = curGame === 'typing'
            ? `击毁 ${it.kills} · ${it.wpm} 字/分 · 准 ${it.acc}%`
            : (curGame === 'melon'
              ? `合成 ${it.kills} 次 · 最高 ${it.maxCombo} 连击`
              : (curGame === 'survivor'
                ? `击败 ${it.kills} 敌 · 最高 ${it.maxCombo} 连破`
                : (curGame === 'math'
                  ? `答对 ${it.kills} 题 · 正确率 ${it.acc}% · 连击 ${it.maxCombo}`
                  : (curGame === 'chinese'
                    ? `解锁 ${it.kills} 成语 · 正确率 ${it.acc}%`
                    : (curGame === 'poetry'
                      ? `答对 ${it.kills} 联 · 最高连击 ${it.maxCombo}`
                      : `击毁 ${it.kills} 词 · 最高连击 ${it.maxCombo}`)))));
          return `
            <div class="lp-brow ${it.isMe ? 'me' : ''}">
              <div class="lp-brank">${medal}</div>
              <div class="lp-binfo">
                <div class="lp-bname">
                  <span class="txt">${escHtml(it.nickname)}</span>
                  ${it.isMe ? '<span class="lp-btag meTag">我</span>' : ''}
                  ${gLabel ? `<span class="lp-btag">${gLabel}</span>` : ''}
                </div>
                <div class="lp-bsub">${sub}</div>
              </div>
              <div class="lp-bscore">${it.score}</div>
            </div>
          `;
        }).join('');
      }

      const myText = data.myRank
        ? `我的排名：第 <b>${data.myRank}</b> 名（<b>${data.myEntry.score}</b> 分）`
        : '暂未上榜，打完一局自动上榜';
      footEl.innerHTML = `<span>${myText}</span><span>共 ${data.totalPlayers || 0} 人</span>`;
    } catch (_) {
      listEl.innerHTML = '<div class="lp-bempty">榜单加载失败，请稍后重试</div>';
    }
  }

  function openBoardModal(opts = {}) {
    if (opts.game) curGame = opts.game;
    if (opts.period) curPeriod = opts.period;
    const mask = ensureModal();
    if (mask._renderNickDisplay) mask._renderNickDisplay();
    mask.classList.add('show');
    loadAndRender();
  }

  window.LEARNPARK_BOARD = {
    getDeviceId,
    getNickname,
    setNickname,
    submitScore,
    openBoardModal
  };
})();
