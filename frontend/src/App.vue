<script setup lang="ts">
import { onMounted, ref } from 'vue'

const status = ref('正在检查后端连接…')

async function checkHealth() {
  try {
    const response = await fetch('/api/health')
    if (!response.ok) throw new Error('Health request failed')
    const health: { status: string } = await response.json()
    status.value = health.status === 'ok' ? '后端已连接' : '后端状态异常'
  } catch {
    status.value = '后端连接失败。请启动 FastAPI 后再试。'
  }
}

onMounted(checkHealth)
</script>

<template>
  <main>
    <h1>StudyMate</h1>
    <p role="status">{{ status }}</p>
    <button type="button" @click="checkHealth">重新检查</button>
  </main>
</template>

<style>
body {
  margin: 0;
  background: #f5f8fc;
  color: #132439;
  font-family: Inter, system-ui, sans-serif;
}

main {
  max-width: 40rem;
  margin: 12vh auto;
  padding: 2rem;
}

button {
  padding: 0.65rem 1rem;
  border: 0;
  border-radius: 0.5rem;
  background: #174e78;
  color: white;
  font: inherit;
  cursor: pointer;
}

button:focus-visible {
  outline: 2px solid #1a74b5;
  outline-offset: 3px;
}
</style>
