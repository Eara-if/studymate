<script setup lang="ts">
import { ref } from 'vue'
import { sourceLabel, type Source } from './question'
defineProps<{ source?: Source }>()
const copyState = ref<'idle' | 'copied' | 'manual'>('idle')
async function copyLink(url: string) {
  try {
    await navigator.clipboard.writeText(url)
    copyState.value = 'copied'
  } catch {
    copyState.value = 'manual'
  }
}
</script>

<template>
  <details v-if="source">
    <summary>{{ sourceLabel(source) }}</summary>
    <p v-if="source.text">{{ source.text }}</p>
    <template v-if="source.url?.startsWith('https://')">
      本题依据原题考点重新编写，题目条件和答案可能与原卷不同。
      <a :href="source.url" target="_blank" rel="noopener noreferrer">查看对应试卷（新窗口）</a>
      <button type="button" class="text-action" @click="copyLink(source.url)">复制试卷链接</button>
      <span v-if="copyState === 'copied'" role="status">已复制</span>
      <input v-if="copyState === 'manual'" aria-label="请手动复制试卷链接" readonly :value="source.url" />
    </template>
  </details>
</template>

<style scoped>
summary { color:var(--color-accent); font-weight:650; cursor:pointer; padding-block:.5rem; }
</style>
