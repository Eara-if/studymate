<script setup lang="ts">
import { onMounted, ref } from 'vue'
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
  <header class="site-header">
    <div class="site-header-inner">
      <span class="wordmark">StudyMate</span>
      <span class="preview-label">本地样例</span>
    </div>
  </header>

  <CourseHub />

  <footer class="site-footer">
    <p role="status">{{ status }}</p>
    <button class="health-button" type="button" @click="checkHealth">重新检查</button>
  </footer>
</template>

<style>
* {
  box-sizing: border-box;
}

body {
  margin: 0;
  background: #f4f7fa;
  color: #172f44;
  font-family: Inter, system-ui, "Microsoft YaHei", sans-serif;
  line-height: 1.55;
}

button {
  padding: 0.65rem 0.95rem;
  border: 1px solid transparent;
  border-radius: 0.55rem;
  font: inherit;
  font-weight: 650;
  cursor: pointer;
}

:focus-visible {
  outline: 2px solid #1a74b5;
  outline-offset: 3px;
}

.skip-link {
  position: absolute;
  inset: 0.5rem auto auto 0.5rem;
  z-index: 1;
  padding: 0.4rem 0.6rem;
  transform: translateY(-175%);
  background: #fff;
  color: #132d45;
}

.skip-link:focus {
  transform: none;
}

.site-header {
  background: #17364e;
  color: #fff;
}

.site-header-inner,
.site-footer {
  width: min(68rem, calc(100% - 3rem));
  margin-inline: auto;
}

.site-header-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  min-height: 4rem;
}

.wordmark {
  font-size: 1.35rem;
  font-weight: 750;
  letter-spacing: -0.025em;
}

.preview-label {
  color: #d0e1ec;
  font-size: 0.9rem;
}

.site-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.8rem;
  padding: 0.45rem 0 1.5rem;
  border-top: 1px solid #d9e2e9;
  color: #496073;
  font-size: 0.88rem;
}

.site-footer p {
  margin: 0;
}

.health-button {
  padding: 0.35rem 0.5rem;
  background: transparent;
  color: #234d6b;
  text-decoration: underline;
  text-underline-offset: 0.2em;
}

@media (max-width: 43rem) {
  .site-header-inner,
  .site-footer {
    width: calc(100% - 2rem);
  }
}
</style>
