<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { CATEGORIES, GAMES } from './data/games'

const activeCategory = ref('all')
const keyword = ref('')
const activeGame = ref(null)
const iframeRef = ref(null)

const filteredGames = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  return GAMES.filter((game) => {
    const matchCategory =
      activeCategory.value === 'all' || game.category === activeCategory.value
    if (!matchCategory) return false
    if (!q) return true
    return (
      game.title.toLowerCase().includes(q) ||
      game.subtitle.toLowerCase().includes(q) ||
      game.description.toLowerCase().includes(q) ||
      game.tags.some((t) => t.toLowerCase().includes(q))
    )
  })
})

function syncFromHash() {
  const match = window.location.hash.match(/^#\/game\/([a-z0-9-]+)$/i)
  if (!match) {
    activeGame.value = null
    return
  }
  const found = GAMES.find((g) => g.id === match[1])
  activeGame.value = found || null
}

function openGame(game) {
  activeGame.value = game
  window.location.hash = `#/game/${game.id}`
}

function closeGame() {
  activeGame.value = null
  window.location.hash = ''
}

function focusGameFrame() {
  try {
    iframeRef.value?.contentWindow?.focus()
  } catch {
    // ignore cross-context focus errors
  }
}

onMounted(() => {
  syncFromHash()
  window.addEventListener('hashchange', syncFromHash)
})

onUnmounted(() => {
  window.removeEventListener('hashchange', syncFromHash)
})
</script>

<template>
  <!-- 游戏运行视图 -->
  <div v-if="activeGame" class="player-shell">
    <header class="player-bar">
      <button class="btn-back" type="button" @click="closeGame">
        ← 返回 LearnPark
      </button>
      <div class="player-title">
        <span class="player-icon">{{ activeGame.icon }}</span>
        <span>{{ activeGame.title }}</span>
      </div>
      <div class="player-actions">
        <a
          class="btn-link"
          :href="activeGame.path"
          target="_blank"
          rel="noopener noreferrer"
        >
          ↗ 独立全屏打开
        </a>
      </div>
    </header>
    <iframe
      ref="iframeRef"
      class="player-frame"
      :src="activeGame.path"
      :title="activeGame.title"
      allow="microphone; camera; fullscreen; autoplay"
      allowfullscreen
      @load="focusGameFrame"
    />
  </div>

  <!-- 乐园首页 -->
  <div v-else class="home">
    <header class="hero">
      <div class="badge">✨ LearnPark · 边玩边学</div>
      <h1>趣学小游戏乐园</h1>
      <p class="hero-sub">
        收录打字训练、英语朗读互动与 3D 趣味小游戏，打开即玩，持续更新中
      </p>

      <div class="toolbar">
        <div class="tabs" role="tablist">
          <button
            v-for="cat in CATEGORIES"
            :key="cat.id"
            type="button"
            class="tab"
            :class="{ active: activeCategory === cat.id }"
            @click="activeCategory = cat.id"
          >
            {{ cat.label }}
          </button>
        </div>
        <input
          v-model="keyword"
          class="search"
          type="search"
          placeholder="搜索游戏名称或标签..."
          aria-label="搜索游戏"
        />
      </div>
    </header>

    <main class="grid">
      <article
        v-for="game in filteredGames"
        :key="game.id"
        class="card"
        @click="openGame(game)"
      >
        <div class="card-top">
          <div class="card-icon" :style="{ background: game.accent }">
            {{ game.icon }}
          </div>
          <span class="cat-pill">{{ game.categoryLabel }}</span>
        </div>

        <h2 class="card-title">{{ game.title }}</h2>
        <p class="card-sub">{{ game.subtitle }}</p>
        <p class="card-desc">{{ game.description }}</p>

        <div class="card-footer">
          <div class="tags">
            <span v-for="tag in game.tags" :key="tag" class="tag">
              {{ tag }}
            </span>
            <span v-if="game.requiresMic" class="tag tag-warn">
              需麦克风/HTTPS
            </span>
          </div>
          <a
            class="direct-link"
            :href="game.path"
            target="_blank"
            rel="noopener noreferrer"
            title="新标签页全屏打开"
            @click.stop
          >
            全屏 ↗
          </a>
        </div>
      </article>
    </main>

    <p v-if="filteredGames.length === 0" class="empty">
      没有找到匹配的小游戏，换个关键词试试吧～
    </p>

    <footer class="footer">
      共收录 {{ GAMES.length }} 个互动项目 · Built with Vue 3 + Vite
    </footer>
  </div>
</template>

<style scoped>
.home {
  max-width: 1120px;
  margin: 0 auto;
  padding: 48px 24px 64px;
}

.hero {
  text-align: center;
  margin-bottom: 40px;
}

.badge {
  display: inline-block;
  padding: 6px 14px;
  border-radius: 999px;
  font-size: 0.85rem;
  color: #7dd3fc;
  background: rgba(56, 189, 248, 0.12);
  border: 1px solid rgba(56, 189, 248, 0.28);
  margin-bottom: 14px;
}

.hero h1 {
  font-size: clamp(2rem, 4vw, 2.8rem);
  font-weight: 800;
  letter-spacing: 1px;
  margin-bottom: 10px;
}

.hero-sub {
  color: var(--text-secondary);
  font-size: 1rem;
  margin-bottom: 28px;
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: 14px;
}

.tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  background: rgba(15, 23, 42, 0.7);
  padding: 6px;
  border-radius: 999px;
  border: 1px solid var(--border-subtle);
}

.tab {
  border: none;
  background: transparent;
  color: var(--text-secondary);
  padding: 8px 16px;
  border-radius: 999px;
  font-size: 0.9rem;
  cursor: pointer;
  transition: all 0.2s ease;
}

.tab:hover {
  color: var(--text-primary);
}

.tab.active {
  background: linear-gradient(135deg, #38bdf8, #6366f1);
  color: #fff;
  font-weight: 600;
}

.search {
  width: 240px;
  padding: 10px 16px;
  border-radius: 999px;
  border: 1px solid var(--border-subtle);
  background: rgba(15, 23, 42, 0.75);
  color: var(--text-primary);
  font-size: 0.9rem;
  outline: none;
  transition: border-color 0.2s ease;
}

.search:focus {
  border-color: #38bdf8;
}

.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 22px;
}

.card {
  display: flex;
  flex-direction: column;
  padding: 24px;
  border-radius: 20px;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  backdrop-filter: blur(10px);
  cursor: pointer;
  transition: transform 0.2s ease, border-color 0.2s ease, background 0.2s ease;
}

.card:hover {
  transform: translateY(-4px);
  background: var(--bg-card-hover);
  border-color: var(--border-hover);
}

.card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}

.card-icon {
  width: 52px;
  height: 52px;
  border-radius: 14px;
  display: grid;
  place-items: center;
  font-size: 1.6rem;
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.25);
}

.cat-pill {
  font-size: 0.78rem;
  color: var(--text-secondary);
  background: rgba(148, 163, 184, 0.12);
  padding: 4px 10px;
  border-radius: 999px;
}

.card-title {
  font-size: 1.2rem;
  font-weight: 700;
  margin-bottom: 4px;
}

.card-sub {
  font-size: 0.85rem;
  color: #7dd3fc;
  margin-bottom: 10px;
}

.card-desc {
  color: var(--text-muted);
  font-size: 0.92rem;
  line-height: 1.55;
  flex: 1;
  margin-bottom: 18px;
}

.card-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 14px;
  border-top: 1px solid rgba(148, 163, 184, 0.12);
}

.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.tag {
  font-size: 0.75rem;
  color: var(--text-secondary);
  background: rgba(15, 23, 42, 0.7);
  padding: 3px 8px;
  border-radius: 6px;
}

.tag-warn {
  color: #fbbf24;
  background: rgba(245, 158, 11, 0.14);
}

.direct-link {
  font-size: 0.82rem;
  color: #38bdf8;
  text-decoration: none;
  white-space: nowrap;
}

.direct-link:hover {
  text-decoration: underline;
}

.empty {
  text-align: center;
  color: var(--text-secondary);
  padding: 48px 0;
}

.footer {
  text-align: center;
  color: var(--text-secondary);
  font-size: 0.85rem;
  margin-top: 48px;
}

/* 播放器全屏容器 */
.player-shell {
  display: flex;
  flex-direction: column;
  height: 100vh;
  width: 100vw;
  background: #020617;
}

.player-bar {
  height: 48px;
  padding: 0 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: rgba(15, 23, 42, 0.96);
  border-bottom: 1px solid var(--border-subtle);
  flex-shrink: 0;
}

.btn-back,
.btn-link {
  font-size: 0.88rem;
  color: #e2e8f0;
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 8px;
  padding: 6px 12px;
  cursor: pointer;
  text-decoration: none;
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
  gap: 8px;
  font-weight: 600;
  font-size: 0.95rem;
}

.player-frame {
  flex: 1;
  width: 100%;
  border: none;
  background: #000;
}
</style>
