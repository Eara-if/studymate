<script setup lang="ts">
import { onMounted, ref } from 'vue'
import studymateMark from './assets/studymate-mark.svg'
import CourseHub from './features/courses/CourseHub.vue'
import CommunityPanel from './features/community/CommunityPanel.vue'

const view = ref<'courses' | 'community'>('courses')
const status = ref('正在检查后端连接…')

async function checkHealth() {
  try {
    const response = await fetch('/api/health')
    if (!response.ok) throw new Error('Health request failed')
    const health: { status: string } = await response.json()
    status.value = health.status === 'ok' ? '后端已连接' : '后端状态异常'
  } catch {
    status.value = '后端未连接'
  }
}

onMounted(checkHealth)
</script>

<template>
  <a class="skip-link" href="#main-content">跳到主要内容</a>
  <div class="app-shell">
    <header class="site-header">
      <div class="site-header-inner page-width">
        <div class="wordmark">
          <img :src="studymateMark" alt="" width="32" height="28" />
          <span>StudyMate</span>
        </div>
        <nav class="site-nav" aria-label="主导航">
          <button type="button" :class="{ 'nav-active': view === 'courses' }" :aria-current="view === 'courses' ? 'page' : undefined" @click="view = 'courses'">课程</button>
          <button type="button" :class="{ 'nav-active': view === 'community' }" :aria-current="view === 'community' ? 'page' : undefined" @click="view = 'community'">社群</button>
        </nav>
        <span class="preview-label">本地样例</span>
      </div>
    </header>

    <CourseHub v-if="view === 'courses'" />
    <main v-else id="main-content" class="page-width community-view">
      <CommunityPanel />
    </main>

    <footer class="site-footer page-width">
      <p role="status">{{ status }}</p>
      <button class="text-action" type="button" @click="checkHealth">重新检查</button>
    </footer>
  </div>
</template>

<style scoped>
.app-shell {
  display: flex;
  flex-direction: column;
  min-block-size: 100vh;
}

.skip-link {
  position: absolute;
  inset: 0.5rem auto auto 0.5rem;
  z-index: 1;
  padding: 0.4rem 0.6rem;
  transform: translateY(-175%);
  background: var(--color-surface);
  color: var(--color-accent);
}

.skip-link:focus {
  transform: none;
}

.site-header {
  border-block: 0.25rem solid var(--color-accent);
  border-block-end: 1px solid var(--color-rule);
  background: var(--color-surface);
}

.site-header-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  min-block-size: 4.25rem;
}

.wordmark {
  display: inline-flex;
  align-items: center;
  gap: 0.6rem;
  color: var(--color-accent);
  font-family: var(--font-heading);
  font-size: clamp(1.55rem, 4vw, 1.9rem);
  font-weight: 700;
  line-height: 1;
  letter-spacing: -0.045em;
}

.wordmark img {
  display: block;
  flex: none;
  width: clamp(1.65rem, 4vw, 2rem);
  height: auto;
}

.site-nav {
  display: flex;
  gap: 0.4rem;
}

.site-nav button {
  padding: 0.4rem 0.7rem;
  border-radius: var(--control-radius);
  font-weight: 650;
}

.site-nav .nav-active {
  background: var(--color-accent-wash);
  color: var(--color-accent);
}

.community-view {
  padding-block: clamp(2rem, 6vw, 4.75rem);
}

.preview-label,
.site-footer {
  color: var(--color-muted);
  font-size: 0.88rem;
}

.site-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.9rem;
  margin-block-start: auto;
  padding-block: 0.5rem 1rem;
  border-block-start: 1px solid var(--color-rule);
}

.site-footer p {
  margin: 0;
}
</style>
