<script setup lang="ts">
import { onMounted, ref } from 'vue'
import studymateMark from './assets/studymate-mark.svg'
import CourseHub from './features/courses/CourseHub.vue'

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
  <a class="skip-link" href="#main-content">跳到课程</a>
  <div class="app-shell">
    <header class="site-header">
      <div class="site-header-inner page-width">
        <div class="wordmark">
          <img :src="studymateMark" alt="" width="32" height="28" />
          <span>StudyMate</span>
        </div>
        <span class="preview-label">本地样例</span>
      </div>
    </header>

    <CourseHub />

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
