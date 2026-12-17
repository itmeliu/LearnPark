<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { GAMES } from './data/games'

const PUBLIC_GAMES = GAMES.filter((g) => !g.hidden)

const selectedIndex = ref(0)
const activeGame = ref(null)
const iframeRef = ref(null)
const legalModal = ref(null)
const isVip = ref(false)
const paywallEnabled = ref(false)
const nickname = ref('小飞侠')
const clockStr = ref('')
const enStats = ref({ bestScore: 0, totalWords: 0 })
const mathStats = ref({ bestScore: 0, totalSolved: 0 })
const cnStats = ref({ bestScore: 0, totalIdioms: 0, totalStars: 0 })
const poetryStats = ref({ bestScore: 0, totalPoems: 0 })
const survivorStats = ref({ bestScore: 0, bestKills: 0 })
const melonStats = ref({ bestScore: 0, melons: 0 })
const fruitStats = ref({ credit: 200, bestWin: 0, totalSpins: 0 })
const typingStats = ref({ bestScore: 0, bestWpm: 0, totalKills: 0 })

const currentGame = computed(() => PUBLIC_GAMES[selectedIndex.value] || PUBLIC_GAMES[0])

// Subtle PS5-style UI audio chime
let uiAc = null
function playUiTone(freq = 540, dur = 0.055, freq2 = 720, vol = 0.045) {
  try {
    if (!uiAc) {
      const AC = window.AudioContext || window.webkitAudioContext
      if (AC) uiAc = new AC()
    }
    if (!uiAc) return
    if (uiAc.state === 'suspended') uiAc.resume().catch(() => {})
    const t = uiAc.currentTime
    const o = uiAc.createOscillator()
    const g = uiAc.createGain()
    o.type = 'sine'
    o.frequency.setValueAtTime(freq, t)
    o.frequency.exponentialRampToValueAtTime(freq2, t + dur)
    g.gain.setValueAtTime(0.001, t)
    g.gain.linearRampToValueAtTime(vol, t + 0.008)
    g.gain.exponentialRampToValueAtTime(0.001, t + dur)
    o.connect(g)
    g.connect(uiAc.destination)
    o.start(t)
    o.stop(t + dur + 0.01)
  } catch { /* ignore */ }
}

function updateClock() {
  const now = new Date()
  clockStr.value = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
}

function refreshState() {
  paywallEnabled.value = !!window.LEARNPARK_UNLOCK?.isPaywallEnabled?.()
  isVip.value = !!window.LEARNPARK_UNLOCK?.isUnlocked()
  if (window.LEARNPARK_BOARD?.getNickname) {
    nickname.value = window.LEARNPARK_BOARD.getNickname()
  }
  try {
    enStats.value = JSON.parse(localStorage.getItem('lp_en_stats_v1') || '{"bestScore":0,"totalWords":0}')
  } catch { /* ignore */ }
  try {
    mathStats.value = JSON.parse(localStorage.getItem('lp_math_stats_v1') || '{"bestScore":0,"totalSolved":0}')
  } catch { /* ignore */ }
  try {
    cnStats.value = JSON.parse(localStorage.getItem('lp_cn_stats_v1') || '{"bestScore":0,"totalIdioms":0,"totalStars":0}')
  } catch { /* ignore */ }
  try {
    poetryStats.value = JSON.parse(localStorage.getItem('lp_poetry_stats_v1') || '{"bestScore":0,"totalPoems":0}')
  } catch { /* ignore */ }
  try {
    survivorStats.value = JSON.parse(localStorage.getItem('lp_survivor_stats_v1') || '{"bestScore":0,"bestKills":0}')
  } catch { /* ignore */ }
  try {
    melonStats.value = JSON.parse(localStorage.getItem('lp_melon_stats_v1') || '{"bestScore":0,"melons":0}')
  } catch { /* ignore */ }
  try {
    fruitStats.value = JSON.parse(localStorage.getItem('lp_fruit_slot_v1') || '{}') ?? {}
  } catch { /* ignore */ }
  try {
    typingStats.value = JSON.parse(localStorage.getItem('lp_typing_stats_v1') || '{"bestScore":0,"bestWpm":0,"totalKills":0}')
  } catch { /* ignore */ }
}

function selectGame(idx) {
  if (idx === selectedIndex.value) return
  selectedIndex.value = idx
  playUiTone(520, 0.05, 680, 0.038)
}

function openVipModal() {
  playUiTone(620, 0.06, 860, 0.04)
  window.LEARNPARK_UNLOCK?.openUnlockModal('', () => {
    refreshState()
  })
}

function openLeaderboard(gameKey) {
  playUiTone(580, 0.06, 780, 0.04)
  window.LEARNPARK_BOARD?.openBoardModal({
    game: gameKey || currentGame.value.boardKey || 'math',
    period: 'day'
  })
}

function openReferralHub() {
  playUiTone(620, 0.06, 860, 0.04)
  window.LEARNPARK_REFERRAL?.openModal({
    game: currentGame.value?.id || 'home'
  })
}

const currentMetrics = computed(() => {
  const id = currentGame.value?.id
  if (id === 'fruit-slot') {
    return {
      bestLabel: '单局最高赢得',
      bestVal: `${fruitStats.value.bestWin || 0} 币`,
      statLabel: '当前欢乐币',
      statVal: `${fruitStats.value.credit ?? 200} 币`,
      roundCount: `${fruitStats.value.totalSpins || 0} 局`
    }
  }
  if (id === 'melon-merge') {
    return {
      bestLabel: '最高得分',
      bestVal: `${melonStats.value.bestScore || 0} 分`,
      statLabel: '合成大西瓜',
      statVal: `${melonStats.value.melons || 0} 个`,
      progressPct: Math.min(100, Math.round(((melonStats.value.bestScore || 0) / 3000) * 100))
    }
  }
  if (id === 'star-survivor') {
    return {
      bestLabel: '最高战绩',
      bestVal: `${survivorStats.value.bestScore || 0} 分`,
      statLabel: '最高击破',
      statVal: `${survivorStats.value.bestKills || 0} 敌`,
      progressPct: Math.min(100, Math.round(((survivorStats.value.bestKills || 0) / 150) * 100))
    }
  }
  if (id === 'poetry-feihua') {
    return {
      bestLabel: '最高战绩',
      bestVal: `${poetryStats.value.bestScore || 0} 分`,
      statLabel: '点亮古诗',
      statVal: `${poetryStats.value.totalPoems || 0} / 60 首`,
      progressPct: Math.min(100, Math.round(((poetryStats.value.totalPoems || 0) / 60) * 100))
    }
  }
  if (id === 'chinese-idiom') {
    return {
      bestLabel: '今日最高',
      bestVal: `${cnStats.value.bestScore || 0} 分`,
      statLabel: '收集成语',
      statVal: `${cnStats.value.totalIdioms || 0} 个`,
      progressPct: Math.min(100, Math.round(((cnStats.value.totalIdioms || 0) / 100) * 100))
    }
  }
  if (id === 'math-defense') {
    return {
      bestLabel: '最高战绩',
      bestVal: `${mathStats.value.bestScore || 0} 分`,
      statLabel: '累计答对',
      statVal: `${mathStats.value.totalSolved || 0} 题`,
      progressPct: Math.min(100, Math.round(((mathStats.value.totalSolved || 0) / 100) * 100))
    }
  }
  if (id === 'english-raiden') {
    return {
      bestLabel: '最高战绩',
      bestVal: `${enStats.value.bestScore || 0} 分`,
      statLabel: '累计掌握',
      statVal: `${enStats.value.totalWords || 0} 词`,
      progressPct: Math.min(100, Math.round(((enStats.value.totalWords || 0) / 100) * 100))
    }
  }
  return {
    bestLabel: '最高战绩',
    bestVal: `${typingStats.value.bestScore || 0} 分`,
    statLabel: '极速纪录',
    statVal: `${typingStats.value.bestWpm || 0} 字/分`,
    progressPct: Math.min(100, Math.round(((typingStats.value.totalKills || 0) / 100) * 100))
  }
})

function syncFromHash() {
  const hashMatch = window.location.hash.match(/^#\/game\/([a-z0-9-]+)$/i)
  const queryGame = new URLSearchParams(window.location.search).get('game')
  const targetId = hashMatch ? hashMatch[1] : queryGame
  if (!targetId) {
    activeGame.value = null
    refreshState()
    return
  }
  const idx = PUBLIC_GAMES.findIndex((g) => g.id === targetId)
  if (idx !== -1) {
    selectedIndex.value = idx
    activeGame.value = PUBLIC_GAMES[idx]
  } else {
    activeGame.value = null
  }
}

function openGame(game) {
  playUiTone(440, 0.09, 880, 0.055)
  activeGame.value = game
  window.location.hash = `#/game/${game.id}`
  window.LEARNPARK_ANALYTICS?.track?.('game_open', { game: game.id })
}

function closeGame() {
  activeGame.value = null
  if (window.location.search.includes('game=')) {
    const url = new URL(window.location.href)
    url.searchParams.delete('game')
    window.history.replaceState({}, '', url.pathname + url.search)
  }
  window.location.hash = ''
  refreshState()
}

function focusGameFrame() {
  try {
    iframeRef.value?.contentWindow?.focus()
  } catch { /* ignore */ }
}

function onKeyDown(e) {
  if (activeGame.value) return
  if (legalModal.value) {
    if (e.key === 'Escape') legalModal.value = null
    return
  }
  if (document.querySelector('#lpUnlockMask.show, #lpBoardMask.show')) return
  if (e.key === 'ArrowRight') {
    e.preventDefault()
    selectGame((selectedIndex.value + 1) % PUBLIC_GAMES.length)
  } else if (e.key === 'ArrowLeft') {
    e.preventDefault()
    selectGame((selectedIndex.value - 1 + PUBLIC_GAMES.length) % PUBLIC_GAMES.length)
  } else if (e.key === 'Enter') {
    e.preventDefault()
    openGame(currentGame.value)
  }
}

function onWindowMessage(e) {
  if (e?.data?.type === 'learnpark:back' && activeGame.value) {
    closeGame()
  }
}

let clockTimer = null
onMounted(() => {
  syncFromHash()
  refreshState()
  updateClock()
  clockTimer = setInterval(updateClock, 15000)
  window.addEventListener('hashchange', syncFromHash)
  window.addEventListener('lp-vip-changed', refreshState)
  window.addEventListener('lp-nick-changed', refreshState)
  window.addEventListener('storage', refreshState)
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('message', onWindowMessage)
})

onUnmounted(() => {
  if (clockTimer) clearInterval(clockTimer)
  window.removeEventListener('hashchange', syncFromHash)
  window.removeEventListener('lp-vip-changed', refreshState)
  window.removeEventListener('lp-nick-changed', refreshState)
  window.removeEventListener('storage', refreshState)
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('message', onWindowMessage)
})
</script>

<template>
  <!-- 游戏真正全屏无遮挡运行容器（返回由游戏内 ← 乐园按钮接管） -->
  <div v-if="activeGame" class="player-shell">
    <iframe
      ref="iframeRef"
      class="player-frame"
      :src="activeGame.path"
      :title="activeGame.title"
      allow="microphone; camera; fullscreen; autoplay; clipboard-write; web-share"
      allowfullscreen
      @load="focusGameFrame"
    />
  </div>

  <!-- PlayStation 风格沉浸式游戏选择主页 -->
  <div v-else class="ps-home">
    <!-- 动态全屏主题背景 -->
    <div
      class="ps-backdrop"
      :style="{ background: currentGame.themeBg }"
    />
    <div class="ps-particles" aria-hidden="true">
      <span v-for="n in 14" :key="n" class="mote" :style="{ '--i': n }" />
    </div>

    <!-- 动态右侧主视觉艺术装饰（随选中游戏丝滑切换） -->
    <div class="ps-hero-art" :key="currentGame.id" aria-hidden="true">
      <!-- 怀旧水果机主题艺术 -->
      <svg v-if="currentGame.id === 'fruit-slot'" viewBox="0 0 560 440" class="art-svg">
        <defs>
          <radialGradient id="gFruit" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stop-color="#f4d797" stop-opacity="0.52" />
            <stop offset="55%" stop-color="#94d4c5" stop-opacity="0.28" />
            <stop offset="100%" stop-color="#a7d8e7" stop-opacity="0" />
          </radialGradient>
        </defs>
        <circle cx="330" cy="215" r="195" fill="url(#gFruit)" />
        <rect x="210" y="85" width="240" height="260" rx="24" fill="#f7fcf6" stroke="#f4d797" stroke-width="5" />
        <rect x="236" y="110" width="188" height="42" rx="8" fill="#ddf1ee" stroke="#86bcb3" stroke-width="2.5" />
        <text x="330" y="139" fill="#175d49" font-family="monospace" font-size="28" font-weight="900" text-anchor="middle">BAR ×120</text>
        <circle cx="330" cy="235" r="62" fill="#d8eee8" stroke="#8fbaa9" stroke-width="4" stroke-dasharray="8 6" />
        <text x="330" y="245" fill="#1f6756" font-size="30" font-weight="900" text-anchor="middle">大满贯</text>
      </svg>

      <!-- 萌果大合成主题艺术 -->
      <svg v-else-if="currentGame.id === 'melon-merge'" viewBox="0 0 560 440" class="art-svg">
        <defs>
          <radialGradient id="gMelon" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stop-color="#facc15" stop-opacity="0.46" />
            <stop offset="55%" stop-color="#fb7185" stop-opacity="0.24" />
            <stop offset="100%" stop-color="#160a06" stop-opacity="0" />
          </radialGradient>
        </defs>
        <circle cx="330" cy="215" r="195" fill="url(#gMelon)" />
        <!-- Big glossy watermelon -->
        <circle cx="335" cy="235" r="82" fill="#22c55e" stroke="#14532d" stroke-width="6" />
        <ellipse cx="305" cy="202" rx="22" ry="11" fill="rgba(255,255,255,0.55)" transform="rotate(-32 305 202)" />
        <circle cx="313" cy="240" r="8" fill="#3b1c0a" /><circle cx="357" cy="240" r="8" fill="#3b1c0a" />
        <path d="M326 254 Q335 266 344 254" fill="none" stroke="#3b1c0a" stroke-width="5" stroke-linecap="round" />
        <!-- Cute peach & orange floating nearby -->
        <circle cx="228" cy="185" r="40" fill="#f472b6" stroke="#be185d" stroke-width="4" />
        <circle cx="436" cy="162" r="32" fill="#fb923c" stroke="#c2410c" stroke-width="4" />
        <circle cx="252" cy="112" r="22" fill="#c084fc" stroke="#581c87" stroke-width="3" />
      </svg>

      <!-- 古诗飞花令主题艺术 -->
      <svg v-else-if="currentGame.id === 'poetry-feihua'" viewBox="0 0 560 440" class="art-svg">
        <defs>
          <radialGradient id="gPoem" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stop-color="#fde047" stop-opacity="0.52" />
            <stop offset="100%" stop-color="#c93522" stop-opacity="0" />
          </radialGradient>
        </defs>
        <circle cx="340" cy="185" r="185" fill="url(#gPoem)" />
        <circle cx="340" cy="175" r="68" fill="#fef3c7" fill-opacity="0.92" />
        <path d="M140 355 Q235 245 335 305 T530 260 L530 390 L140 390 Z" fill="rgba(30, 58, 95, 0.72)" />
        <rect x="296" y="132" width="88" height="88" rx="22" fill="#c93522" stroke="#fde047" stroke-width="4" />
        <text x="340" y="191" fill="#fffbeb" font-size="48" font-weight="900" text-anchor="middle">诗</text>
        <text x="200" y="165" fill="rgba(254,240,138,0.42)" font-size="30" font-weight="900">花 · 月</text>
        <text x="415" y="290" fill="rgba(255,251,235,0.45)" font-size="28" font-weight="900">春 · 山</text>
      </svg>

      <!-- 国风成语主题艺术 -->
      <svg v-else-if="currentGame.id === 'chinese-idiom'" viewBox="0 0 560 440" class="art-svg">
        <defs>
          <radialGradient id="gCn" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stop-color="#f5b83d" stop-opacity="0.46" />
            <stop offset="100%" stop-color="#d9412b" stop-opacity="0" />
          </radialGradient>
        </defs>
        <circle cx="330" cy="210" r="195" fill="url(#gCn)" />
        <circle cx="330" cy="210" r="138" fill="none" stroke="rgba(245,184,61,0.34)" stroke-width="2" />
        <g transform="translate(215 110)">
          <rect x="0" y="64" width="56" height="56" rx="12" fill="rgba(255,248,234,0.9)" stroke="#d9412b" stroke-width="3" />
          <rect x="64" y="64" width="56" height="56" rx="12" fill="rgba(255,235,175,0.95)" stroke="#f5b83d" stroke-width="3" />
          <rect x="128" y="64" width="56" height="56" rx="12" fill="rgba(255,248,234,0.9)" stroke="#d9412b" stroke-width="3" />
          <rect x="192" y="64" width="56" height="56" rx="12" fill="rgba(255,248,234,0.9)" stroke="#d9412b" stroke-width="3" />
          <rect x="64" y="0" width="56" height="56" rx="12" fill="rgba(255,248,234,0.9)" stroke="#2f9a74" stroke-width="3" />
          <rect x="64" y="128" width="56" height="56" rx="12" fill="rgba(255,248,234,0.9)" stroke="#2f9a74" stroke-width="3" />
          <rect x="64" y="192" width="56" height="56" rx="12" fill="rgba(255,248,234,0.9)" stroke="#2f9a74" stroke-width="3" />
          <g fill="#5a2310" font-size="30" font-weight="900" text-anchor="middle">
            <text x="28" y="103">鸟</text>
            <text x="92" y="103" fill="#c93522">语</text>
            <text x="156" y="103">花</text>
            <text x="220" y="103">香</text>
            <text x="92" y="39">千</text>
            <text x="92" y="167">万</text>
            <text x="92" y="231">言</text>
          </g>
        </g>
      </svg>

      <!-- 口算塔防主题艺术 -->
      <svg v-else-if="currentGame.id === 'math-defense'" viewBox="0 0 560 440" class="art-svg">
        <defs>
          <radialGradient id="gMath" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stop-color="#10b981" stop-opacity="0.45" />
            <stop offset="100%" stop-color="#0ea5e9" stop-opacity="0" />
          </radialGradient>
        </defs>
        <circle cx="320" cy="210" r="190" fill="url(#gMath)" />
        <circle cx="320" cy="210" r="145" fill="none" stroke="rgba(56,189,248,0.28)" stroke-width="1.5" stroke-dasharray="8 8" />
        <circle cx="320" cy="210" r="95" fill="none" stroke="rgba(16,185,129,0.45)" stroke-width="2" />
        <path d="M120 310 Q240 240 320 210 T510 110" fill="none" stroke="rgba(56,189,248,0.55)" stroke-width="3" stroke-linecap="round" />
        <circle cx="320" cy="210" r="34" fill="rgba(15,23,42,0.85)" stroke="#38bdf8" stroke-width="3" />
        <rect x="318" y="198" width="44" height="14" rx="7" fill="#10b981" transform="rotate(-24 320 210)" />
        <circle cx="320" cy="210" r="12" fill="#f8fafc" />
        <text x="175" y="135" fill="rgba(255,255,255,0.24)" font-size="38" font-weight="900">25 × 4</text>
        <text x="385" y="330" fill="rgba(56,189,248,0.34)" font-size="44" font-weight="900">100</text>
        <text x="425" y="130" fill="rgba(250,204,21,0.32)" font-size="30" font-weight="900">12²</text>
      </svg>

      <!-- 语音英语主题艺术 -->
      <svg v-else-if="currentGame.id === 'english-raiden'" viewBox="0 0 560 440" class="art-svg">
        <defs>
          <radialGradient id="gEng" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stop-color="#f59e0b" stop-opacity="0.45" />
            <stop offset="100%" stop-color="#ef4444" stop-opacity="0" />
          </radialGradient>
        </defs>
        <circle cx="330" cy="210" r="195" fill="url(#gEng)" />
        <circle cx="330" cy="210" r="130" fill="none" stroke="rgba(251,191,36,0.3)" stroke-width="2" />
        <circle cx="330" cy="210" r="88" fill="none" stroke="rgba(248,113,113,0.4)" stroke-width="2" stroke-dasharray="10 6" />
        <g transform="translate(330 210) rotate(-18)">
          <polygon points="0,-78 68,28 52,44 18,28 -18,28 -52,44 -68,28" fill="#f8fafc" />
          <polygon points="-24,-18 -60,26 -42,35 -16,6" fill="#ef4444" />
          <polygon points="24,-18 60,26 42,35 16,6" fill="#ef4444" />
          <ellipse cx="0" cy="-10" rx="11" ry="26" fill="#38bdf8" />
        </g>
        <text x="160" y="135" fill="rgba(254,240,138,0.28)" font-size="36" font-weight="900">Hello!</text>
        <text x="395" y="340" fill="rgba(251,146,60,0.34)" font-size="34" font-weight="900">ABC</text>
      </svg>

      <!-- 星穹幸存者主题艺术 -->
      <svg v-else-if="currentGame.id === 'star-survivor'" viewBox="0 0 560 440" class="art-svg">
        <defs>
          <radialGradient id="gSurv" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stop-color="#22d3ee" stop-opacity="0.52" />
            <stop offset="55%" stop-color="#8b5cf6" stop-opacity="0.24" />
            <stop offset="100%" stop-color="#050814" stop-opacity="0" />
          </radialGradient>
        </defs>
        <circle cx="330" cy="210" r="195" fill="url(#gSurv)" />
        <circle cx="330" cy="210" r="146" fill="none" stroke="rgba(34,211,238,0.34)" stroke-width="2" />
        <circle cx="330" cy="210" r="98" fill="none" stroke="rgba(192,132,252,0.5)" stroke-width="2.5" stroke-dasharray="10 8" />
        <g transform="translate(330 210) rotate(-32)">
          <polygon points="56,0 -34,36 -16,8 -42,0 -16,-8 -34,-36" fill="#f8fafc" stroke="#22d3ee" stroke-width="4" />
          <circle cx="6" cy="0" r="11" fill="#38bdf8" />
        </g>
        <polygon points="446,128 462,144 446,160 430,144" fill="#fde047" />
        <polygon points="205,134 218,147 205,160 192,147" fill="#fb7185" />
        <polygon points="435,302 451,318 435,334 419,318" fill="#34d399" />
      </svg>
      <!-- 太空打字主题艺术 -->
      <svg v-else viewBox="0 0 560 440" class="art-svg">
        <defs>
          <radialGradient id="gTyp" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stop-color="#6366f1" stop-opacity="0.48" />
            <stop offset="100%" stop-color="#38bdf8" stop-opacity="0" />
          </radialGradient>
        </defs>
        <circle cx="330" cy="210" r="195" fill="url(#gTyp)" />
        <line x1="170" y1="330" x2="450" y2="105" stroke="#38bdf8" stroke-width="4" stroke-opacity="0.6" />
        <line x1="205" y1="350" x2="475" y2="135" stroke="#c084fc" stroke-width="3" stroke-opacity="0.55" />
        <g transform="translate(220 155)" fill="rgba(15,23,42,0.8)" stroke="rgba(125,211,252,0.55)" stroke-width="2">
          <rect x="0" y="0" width="54" height="54" rx="12" />
          <rect x="68" y="0" width="54" height="54" rx="12" stroke="#facc15" />
          <rect x="136" y="0" width="54" height="54" rx="12" />
          <rect x="34" y="68" width="54" height="54" rx="12" stroke="#c084fc" />
          <rect x="102" y="68" width="54" height="54" rx="12" />
        </g>
        <g fill="#f8fafc" font-size="22" font-weight="900" text-anchor="middle">
          <text x="247" y="190">A</text>
          <text x="315" y="190" fill="#fde047">S</text>
          <text x="383" y="190">D</text>
          <text x="281" y="258" fill="#e9d5ff">F</text>
          <text x="349" y="258">J</text>
        </g>
      </svg>
    </div>

    <!-- PS5 顶部导航栏 -->
    <header class="ps-topbar">
      <nav class="ps-nav">
        <span class="ps-brand">LearnPark</span>
        <button type="button" class="ps-nav-tab active">游戏</button>
        <button type="button" class="ps-nav-tab" @click="openLeaderboard()">排行榜</button>
        <button type="button" class="ps-nav-tab" @click="openReferralHub()">🎁 邀请有礼</button>
        <button v-if="paywallEnabled" type="button" class="ps-nav-tab" @click="openVipModal">
          {{ isVip ? '👑 会员已解锁' : '解锁全年级' }}
        </button>
      </nav>

      <div class="ps-status">
        <button
          type="button"
          class="ps-profile-btn"
          title="查看排行榜与修改昵称"
          @click="openLeaderboard()"
        >
          <span class="ps-avatar">🧑‍🚀</span>
          <span class="ps-nick">{{ nickname }}</span>
          <span v-if="paywallEnabled && isVip" class="ps-vip-dot">VIP</span>
        </button>
        <span class="ps-clock">{{ clockStr }}</span>
      </div>
    </header>

    <!-- PS5 顶部横向游戏图标栏 -->
    <section class="ps-shelf-wrap" aria-label="游戏列表">
      <div class="ps-shelf">
        <button
          v-for="(game, idx) in PUBLIC_GAMES"
          :key="game.id"
          type="button"
          class="ps-tile"
          :class="{ selected: idx === selectedIndex }"
          @click="idx === selectedIndex ? openGame(game) : selectGame(idx)"
          @mouseenter="selectGame(idx)"
        >
          <div class="ps-tile-art" :style="{ background: game.accent }">
            <span class="ps-tile-icon">{{ game.icon }}</span>
            <span class="ps-tile-cat">{{ game.categoryLabel }}</span>
          </div>
          <span class="ps-tile-name">{{ game.shortTitle }}</span>
        </button>

        <!-- 排行榜快捷磁贴 -->
        <button
          type="button"
          class="ps-tile ps-tile-utility"
          @click="openLeaderboard()"
        >
          <div class="ps-tile-art ps-tile-rank">
            <span class="ps-tile-icon">🏆</span>
            <span class="ps-tile-cat">日/周/月榜</span>
          </div>
          <span class="ps-tile-name">荣耀榜</span>
        </button>
      </div>
    </section>

    <!-- PS5 下半屏主视觉信息区（左：标题与游玩按钮 / 右：奖杯进度卡片） -->
    <main class="ps-stage">
      <div class="ps-hero-info" :key="currentGame.id">
        <div class="ps-hero-kicker">
          <span class="ps-dot" :style="{ background: currentGame.themeGlow }" />
          <span>{{ currentGame.heroTag }}</span>
        </div>

        <h1 class="ps-hero-title" :class="{ 'ps-hero-title--fruit': currentGame.id === 'fruit-slot' }">{{ currentGame.title }}</h1>
        <p class="ps-hero-desc">{{ currentGame.description }}</p>

        <div class="ps-tags">
          <span v-for="tag in currentGame.tags" :key="tag" class="ps-tag">{{ tag }}</span>
        </div>

        <div class="ps-cta-row">
          <button type="button" class="ps-play-btn" @click="openGame(currentGame)">
            <span class="play-tri">▶</span>
            <span>游玩</span>
          </button>

          <button
            type="button"
            class="ps-circle-btn"
            v-if="currentGame.boardKey"
            title="查看本游戏排行榜"
            @click="openLeaderboard(currentGame.boardKey)"
          >
            🏆
          </button>

          <button
            v-if="paywallEnabled && !isVip && currentGame.id !== 'star-survivor' && currentGame.id !== 'fruit-slot'"
            type="button"
            class="ps-vip-pill"
            @click="openVipModal"
          >
            👑 解锁 2~6 年级
          </button>
        </div>
      </div>

      <!-- 右下角 PS5 风格奖杯/进度卡片 -->
      <aside class="ps-trophy-card">
        <div class="trophy-head">
          <span class="trophy-title">🏆 个人战绩</span>
          <span class="trophy-grade">{{ (currentGame.id === 'star-survivor' || currentGame.id === 'melon-merge' || currentGame.id === 'fruit-slot') ? '休闲畅玩 · 怀旧街机' : '1~6 年级畅玩' }}</span>
        </div>

        <div class="trophy-grid">
          <div class="trophy-stat">
            <span class="t-label">{{ currentMetrics.bestLabel }}</span>
            <strong class="t-val">{{ currentMetrics.bestVal }}</strong>
          </div>
          <div class="trophy-stat">
            <span class="t-label">{{ currentMetrics.statLabel }}</span>
            <strong class="t-val">{{ currentMetrics.statVal }}</strong>
          </div>
        </div>

        <div v-if="currentGame.id === 'fruit-slot'" class="trophy-bar-head">
          <span>已游玩</span>
          <span>{{ currentMetrics.roundCount }}</span>
        </div>
        <div v-else class="trophy-bar-wrap">
          <div class="trophy-bar-head">
            <span>精通进度</span>
            <span>{{ currentMetrics.progressPct }}%</span>
          </div>
          <div class="trophy-bar-track">
            <div
              class="trophy-bar-fill"
              :style="{ width: currentMetrics.progressPct + '%', background: currentGame.accent }"
            />
          </div>
        </div>
      </aside>
    </main>

    <!-- 底部主机风格快捷键提示与合规链接 -->
    <footer class="ps-footer">
      <span class="ps-keys">← → 切换游戏 · Enter 开始游玩</span>
      <div class="ps-footer-right">
        <button type="button" class="ps-footer-link" @click="legalModal = 'about'">关于我们</button>
        <span class="ps-footer-sep">·</span>
        <button type="button" class="ps-footer-link" @click="legalModal = 'privacy'">隐私政策</button>
        <span class="ps-footer-sep">·</span>
        <span class="ps-copy">LearnPark (learnboy.cn)</span>
      </div>
    </footer>

    <!-- 隐私政策与关于我们弹窗（满足 Google AdSense 合规要求） -->
    <div v-if="legalModal" class="legal-mask" @click.self="legalModal = null">
      <div class="legal-modal" role="dialog" aria-modal="true">
        <div class="legal-head">
          <h3>{{ legalModal === 'privacy' ? '🔒 隐私政策（Privacy Policy）' : '🎮 关于 LearnPark 趣学游戏乐园' }}</h3>
          <button type="button" class="legal-close" aria-label="关闭" @click="legalModal = null">✕</button>
        </div>

        <div v-if="legalModal === 'privacy'" class="legal-body">
          <p><strong>适用站点：</strong>LearnPark 趣学游戏乐园（https://learnboy.cn/）。我们非常重视您的隐私与数据安全。</p>
          <h4>1. 本地数据与信息收集</h4>
          <p>本站游戏运行过程中仅使用浏览器本地存储（<code>localStorage</code>）保存您的最高得分、成就进度、自定义昵称及音效偏好，不会主动收集您的姓名、身份证件或敏感个人身份信息。若您参与云端排行榜，系统仅记录您自行设置的展示昵称与游戏战绩。</p>
          <h4>2. Cookie 与第三方广告（Google AdSense）</h4>
          <p>本站可能接入 Google AdSense 等第三方广告服务以维持免费运营。第三方供应商（包括 Google）会使用 Cookie 根据您此前对本网站或其他网站的访问记录来投放广告。</p>
          <p>Google 对广告 Cookie 的使用使其及其合作伙伴能够根据您对本网站和/或互联网上其他网站的访问情况向您展示广告。您可以随时访问 <a href="https://adssettings.google.com/" target="_blank" rel="noopener noreferrer">Google 广告设置</a> 停用个性化广告，也可前往 <a href="https://www.aboutads.info/" target="_blank" rel="noopener noreferrer">aboutads.info</a> 了解如何停用第三方供应商用于个性化广告的 Cookie。</p>
          <h4>3. 未成年人保护</h4>
          <p>本站提供健康向上的休闲与学科益智互动内容，建议未成年人在家长或监护人指导下合理安排游玩时间。</p>
          <h4>4. 隐私条款更新与联系</h4>
          <p>如对本隐私政策有任何疑问，请通过邮箱 <a href="mailto:contact@learnboy.cn">contact@learnboy.cn</a> 与我们联系。</p>
        </div>

        <div v-else class="legal-body">
          <p><strong>LearnPark 趣学游戏乐园（learnboy.cn）</strong>是一个专注于轻量级、免下载、即点即玩的 HTML5 休闲与益智小游戏集合站。</p>
          <h4>我们在做什么</h4>
          <ul>
            <li><strong>原创休闲街机</strong>：《萌果大合成 · 缤纷大西瓜》《星穹幸存者 · 幻光战纪》，兼顾电脑键盘与手机触屏操作。</li>
            <li><strong>趣味学科互动</strong>：《古诗飞花令》《成语小状元》《算力防线》《天空之城 · 语音英语》《雷电太空打字》，覆盖小学 1~6 年级核心知识巩固。</li>
          </ul>
          <h4>跨端体验</h4>
          <p>本站支持 PWA 渐进式网页应用技术，您可以在手机浏览器菜单中选择「添加到主屏幕」，获得接近原生 App 的全屏游玩体验。</p>
          <h4>联系与反馈</h4>
          <p>如果您有任何游戏建议、商务合作或版权咨询，欢迎发送邮件至：<a href="mailto:contact@learnboy.cn">contact@learnboy.cn</a>。</p>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* ===== PlayStation 5 Style Home Hub ===== */
.ps-home {
  position: relative;
  width: 100vw;
  min-height: 100vh;
  min-height: 100dvh;
  overflow: hidden;
  background: #040712;
  color: #f8fafc;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: calc(18px + env(safe-area-inset-top)) clamp(18px, 4.5vw, 56px) calc(18px + env(safe-area-inset-bottom));
}

.ps-backdrop {
  position: fixed;
  inset: 0;
  z-index: 0;
  transition: background 0.55s ease;
}

/* PS5 Subtle Floating Dust Motes */
.ps-particles {
  position: fixed;
  inset: 0;
  z-index: 1;
  pointer-events: none;
  overflow: hidden;
}
.mote {
  position: absolute;
  left: calc(var(--i) * 7.2%);
  top: calc(10% + (var(--i) * 19% % 80%));
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.32);
  box-shadow: 0 0 8px rgba(255, 255, 255, 0.45);
  animation: drift calc(12s + var(--i) * 1.1s) ease-in-out infinite alternate;
}
@keyframes drift {
  from { transform: translateY(0px) translateX(0px); opacity: 0.2; }
  to { transform: translateY(-28px) translateX(18px); opacity: 0.7; }
}

/* Dynamic Hero Art */
.ps-hero-art {
  position: fixed;
  right: clamp(-60px, 3vw, 60px);
  top: 50%;
  transform: translateY(-50%);
  width: min(56vw, 620px);
  z-index: 1;
  pointer-events: none;
  animation: artFade 0.45s cubic-bezier(0.22, 1, 0.36, 1);
}
.art-svg {
  width: 100%;
  height: auto;
  display: block;
  filter: drop-shadow(0 24px 48px rgba(0, 0, 0, 0.45));
}
@keyframes artFade {
  from { opacity: 0; transform: translateY(-46%) scale(0.96); }
  to { opacity: 1; transform: translateY(-50%) scale(1); }
}

/* Top Navigation Bar */
.ps-topbar {
  position: relative;
  z-index: 4;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}
.ps-nav {
  display: flex;
  align-items: center;
  gap: clamp(14px, 2.4vw, 28px);
}
.ps-brand {
  font-size: 0.92rem;
  font-weight: 900;
  letter-spacing: 1.5px;
  text-transform: uppercase;
  color: rgba(255, 255, 255, 0.52);
  margin-right: 6px;
}
.ps-nav-tab {
  background: none;
  border: none;
  color: rgba(255, 255, 255, 0.56);
  font-size: clamp(1rem, 1.4vw, 1.18rem);
  font-weight: 700;
  cursor: pointer;
  padding: 4px 0;
  transition: color 0.18s ease, transform 0.18s ease;
  white-space: nowrap;
}
.ps-nav-tab:hover {
  color: #fff;
}
.ps-nav-tab.active {
  color: #fff;
  text-shadow: 0 0 18px rgba(255, 255, 255, 0.45);
}

.ps-status {
  display: flex;
  align-items: center;
  gap: 14px;
}
.ps-profile-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 999px;
  padding: 5px 12px 5px 6px;
  color: #f8fafc;
  font-size: 0.85rem;
  font-weight: 700;
  cursor: pointer;
  backdrop-filter: blur(10px);
  transition: background 0.15s, border-color 0.15s;
}
.ps-profile-btn:hover {
  background: rgba(255, 255, 255, 0.16);
  border-color: rgba(255, 255, 255, 0.4);
}
.ps-avatar {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: linear-gradient(135deg, #38bdf8, #6366f1);
  display: grid;
  place-items: center;
  font-size: 0.9rem;
}
.ps-vip-dot {
  font-size: 0.68rem;
  font-weight: 900;
  padding: 1px 6px;
  border-radius: 999px;
  background: linear-gradient(135deg, #f59e0b, #eab308);
  color: #0f172a;
}
.ps-clock {
  font-size: 1.05rem;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.85);
  font-variant-numeric: tabular-nums;
}

/* PS5 Horizontal Game Tile Shelf */
.ps-shelf-wrap {
  position: relative;
  z-index: 4;
  margin-top: clamp(16px, 3vh, 30px);
}
.ps-shelf {
  display: flex;
  align-items: flex-start;
  gap: clamp(12px, 1.8vw, 20px);
  overflow-x: auto;
  padding: 12px 6px 14px;
  scrollbar-width: none;
}
.ps-shelf::-webkit-scrollbar { display: none; }

.ps-tile {
  background: none;
  border: none;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  transition: transform 0.24s cubic-bezier(0.22, 1, 0.36, 1);
}
.ps-tile-art {
  width: clamp(78px, 8.8vw, 106px);
  height: clamp(78px, 8.8vw, 106px);
  border-radius: 22px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  position: relative;
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.42);
  border: 2px solid rgba(255, 255, 255, 0.14);
  transition: all 0.24s cubic-bezier(0.22, 1, 0.36, 1);
  opacity: 0.78;
}
.ps-tile-rank {
  background: linear-gradient(145deg, rgba(30, 41, 59, 0.92), rgba(15, 23, 42, 0.95));
  border-color: rgba(250, 204, 21, 0.32);
}
.ps-tile-icon {
  font-size: clamp(2rem, 3vw, 2.55rem);
  line-height: 1;
  filter: drop-shadow(0 4px 10px rgba(0, 0, 0, 0.3));
}
.ps-tile-cat {
  font-size: 0.68rem;
  font-weight: 800;
  color: rgba(255, 255, 255, 0.92);
  background: rgba(0, 0, 0, 0.28);
  padding: 2px 7px;
  border-radius: 999px;
}
.ps-tile-name {
  font-size: 0.82rem;
  font-weight: 700;
  color: rgba(255, 255, 255, 0.65);
  transition: color 0.2s;
}

.ps-tile.selected {
  transform: scale(1.1);
}
.ps-tile.selected .ps-tile-art {
  opacity: 1;
  border: 2.5px solid #ffffff;
  box-shadow:
    0 0 0 5px rgba(255, 255, 255, 0.16),
    0 18px 42px rgba(0, 0, 0, 0.65);
}
.ps-tile.selected .ps-tile-name {
  color: #ffffff;
}

/* Lower Hero Stage */
.ps-stage {
  position: relative;
  z-index: 4;
  flex: 1;
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 28px;
  padding: 18px 0 clamp(14px, 3vh, 28px);
}
.ps-hero-info {
  max-width: 560px;
  animation: infoRise 0.35s cubic-bezier(0.22, 1, 0.36, 1);
}
@keyframes infoRise {
  from { opacity: 0; transform: translateY(12px); }
  to { opacity: 1; transform: translateY(0); }
}
.ps-hero-kicker {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 0.85rem;
  font-weight: 700;
  color: rgba(255, 255, 255, 0.82);
  letter-spacing: 0.5px;
  margin-bottom: 10px;
}
.ps-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  box-shadow: 0 0 12px currentColor;
}
.ps-hero-title {
  font-size: clamp(2rem, 4.4vw, 3.35rem);
  font-weight: 900;
  line-height: 1.12;
  letter-spacing: 0.5px;
  margin-bottom: 12px;
  text-shadow: 0 8px 32px rgba(0, 0, 0, 0.5);
}
.ps-hero-title--fruit {
  font-size: clamp(1.9rem, 3.7vw, 3.1rem);
  text-wrap: balance;
}
.ps-hero-desc {
  font-size: clamp(0.92rem, 1.25vw, 1.04rem);
  color: rgba(226, 232, 240, 0.86);
  line-height: 1.65;
  margin-bottom: 16px;
}
.ps-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 24px;
}
.ps-tag {
  font-size: 0.78rem;
  font-weight: 700;
  color: rgba(255, 255, 255, 0.88);
  background: rgba(255, 255, 255, 0.1);
  border: 1px solid rgba(255, 255, 255, 0.14);
  backdrop-filter: blur(8px);
  padding: 4px 11px;
  border-radius: 999px;
}

/* PS5 Iconic White Play Pill CTA */
.ps-cta-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}
.ps-play-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-width: 176px;
  height: 52px;
  padding: 0 32px;
  border-radius: 999px;
  border: 2px solid #ffffff;
  background: #ffffff;
  color: #0b1120;
  font-size: 1.08rem;
  font-weight: 900;
  letter-spacing: 1px;
  cursor: pointer;
  box-shadow: 0 0 0 4px rgba(255, 255, 255, 0.16), 0 12px 32px rgba(0, 0, 0, 0.45);
  transition: transform 0.16s ease, box-shadow 0.16s ease;
}
.ps-play-btn:hover {
  transform: scale(1.04);
  box-shadow: 0 0 0 6px rgba(255, 255, 255, 0.24), 0 16px 38px rgba(0, 0, 0, 0.55);
}
.ps-play-btn:active {
  transform: scale(0.97);
}
.play-tri {
  font-size: 0.9rem;
}

.ps-circle-btn {
  width: 52px;
  height: 52px;
  border-radius: 50%;
  border: 1.5px solid rgba(255, 255, 255, 0.24);
  background: rgba(255, 255, 255, 0.1);
  color: #fff;
  font-size: 1.25rem;
  cursor: pointer;
  backdrop-filter: blur(12px);
  display: grid;
  place-items: center;
  transition: all 0.16s ease;
}
.ps-circle-btn:hover {
  background: rgba(255, 255, 255, 0.2);
  border-color: #fff;
  transform: scale(1.06);
}

.ps-vip-pill {
  height: 52px;
  padding: 0 22px;
  border-radius: 999px;
  border: 1.5px solid rgba(250, 204, 21, 0.5);
  background: rgba(250, 204, 21, 0.14);
  color: #fde047;
  font-size: 0.92rem;
  font-weight: 800;
  cursor: pointer;
  backdrop-filter: blur(12px);
  transition: all 0.16s ease;
}
.ps-vip-pill:hover {
  background: rgba(250, 204, 21, 0.25);
  border-color: #fde047;
  transform: scale(1.03);
}

/* PS5 Bottom-Right Trophy / Progress Card */
.ps-trophy-card {
  width: min(330px, 100%);
  background: rgba(15, 23, 42, 0.56);
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 22px;
  padding: 18px 20px;
  backdrop-filter: blur(18px);
  -webkit-backdrop-filter: blur(18px);
  box-shadow: 0 18px 44px rgba(0, 0, 0, 0.35);
  flex-shrink: 0;
}
.trophy-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}
.trophy-title {
  font-size: 0.9rem;
  font-weight: 800;
  color: #fff;
}
.trophy-grade {
  font-size: 0.74rem;
  font-weight: 700;
  color: #fde68a;
  background: rgba(250, 204, 21, 0.14);
  padding: 3px 9px;
  border-radius: 999px;
}
.trophy-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  margin-bottom: 14px;
}
.trophy-stat {
  background: rgba(255, 255, 255, 0.06);
  border-radius: 14px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.t-label {
  font-size: 0.72rem;
  color: rgba(203, 213, 225, 0.76);
}
.t-val {
  font-size: 1.05rem;
  font-weight: 900;
  color: #fff;
  font-variant-numeric: tabular-nums;
}
.trophy-bar-head {
  display: flex;
  justify-content: space-between;
  font-size: 0.74rem;
  color: rgba(203, 213, 225, 0.8);
  margin-bottom: 6px;
}
.trophy-bar-track {
  height: 7px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.12);
  overflow: hidden;
}
.trophy-bar-fill {
  height: 100%;
  border-radius: 999px;
  transition: width 0.4s ease;
}

/* Footer */
.ps-footer {
  position: relative;
  z-index: 4;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 0.76rem;
  color: rgba(255, 255, 255, 0.48);
  padding-top: 8px;
}
.ps-footer-right {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
}
.ps-footer-link {
  background: none;
  border: none;
  padding: 0;
  color: rgba(255, 255, 255, 0.72);
  font-size: 0.76rem;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 3px;
  transition: color 0.15s;
}
.ps-footer-link:hover {
  color: #ffffff;
}
.ps-footer-sep {
  opacity: 0.45;
}

/* Legal / About Modal */
.legal-mask {
  position: fixed;
  inset: 0;
  z-index: 50;
  background: rgba(2, 6, 23, 0.78);
  backdrop-filter: blur(8px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 18px;
}
.legal-modal {
  width: 100%;
  max-width: 580px;
  max-height: 82vh;
  display: flex;
  flex-direction: column;
  background: linear-gradient(180deg, rgba(15, 23, 42, 0.98), rgba(9, 14, 30, 0.99));
  border: 1px solid rgba(255, 255, 255, 0.18);
  border-radius: 22px;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.7);
  color: #e2e8f0;
  overflow: hidden;
}
.legal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
}
.legal-head h3 {
  font-size: 1.05rem;
  font-weight: 800;
  color: #ffffff;
}
.legal-close {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.16);
  background: rgba(255, 255, 255, 0.08);
  color: #f8fafc;
  cursor: pointer;
  font-size: 0.9rem;
}
.legal-close:hover {
  background: rgba(255, 255, 255, 0.2);
}
.legal-body {
  padding: 18px 20px 22px;
  overflow-y: auto;
  font-size: 0.88rem;
  line-height: 1.7;
  color: #cbd5e1;
}
.legal-body h4 {
  margin: 14px 0 6px;
  font-size: 0.94rem;
  font-weight: 800;
  color: #f8fafc;
}
.legal-body p {
  margin-bottom: 8px;
}
.legal-body ul {
  padding-left: 18px;
  margin-bottom: 8px;
}
.legal-body a {
  color: #38bdf8;
  text-decoration: underline;
}
.legal-body code {
  background: rgba(255, 255, 255, 0.1);
  padding: 1px 5px;
  border-radius: 4px;
  font-size: 0.82rem;
}

/* Mobile H5 Responsive */
@media (max-width: 820px) {
  .ps-stage {
    flex-direction: column;
    align-items: stretch;
    justify-content: flex-end;
    gap: 18px;
  }
  .ps-hero-art {
    top: 34%;
    right: -30px;
    width: 78vw;
    opacity: 0.65;
  }
  .ps-brand, .ps-clock, .ps-keys {
    display: none;
  }
  .ps-trophy-card {
    width: 100%;
    padding: 14px 16px;
  }
  .ps-play-btn {
    flex: 1;
    min-width: 140px;
    height: 48px;
  }
  .ps-circle-btn, .ps-vip-pill {
    height: 48px;
  }
  .ps-circle-btn {
    width: 48px;
  }
}

/* ===== 播放器全屏容器 ===== */
.player-shell {
  display: flex;
  flex-direction: column;
  height: 100vh;
  height: 100dvh;
  width: 100vw;
  background: #020617;
}
.player-bar {
  height: 46px;
  padding: 0 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  background: rgba(15, 23, 42, 0.96);
  border-bottom: 1px solid var(--border-subtle);
  flex-shrink: 0;
}
.btn-back,
.btn-link {
  font-size: 0.85rem;
  color: #e2e8f0;
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 8px;
  padding: 5px 10px;
  cursor: pointer;
  text-decoration: none;
  white-space: nowrap;
  transition: background 0.15s ease;
}
.btn-back:hover,
.btn-link:hover {
  background: rgba(56, 189, 248, 0.2);
  border-color: rgba(56, 189, 248, 0.45);
}
.player-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
  font-size: 0.92rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
@media (max-width: 520px) {
  .player-title { display: none; }
}
.player-frame {
  flex: 1;
  width: 100%;
  border: none;
  background: #000;
}
</style>
