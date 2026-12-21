<script setup lang="ts">
import { sourceLabel, type Source } from './question'
defineProps<{ source?: Source }>()
</script>

<template>
  <details v-if="source">
    <summary>{{ sourceLabel(source) }}</summary>
    <p v-if="source.text">{{ source.text }}</p>
    <template v-if="source.url?.startsWith('https://')">
      本题依据原题考点重新编写，题目条件和答案可能与原卷不同。
      <a :href="source.url" target="_blank" rel="noopener noreferrer">查看对应试卷（新窗口）</a>
    </template>
  </details>
</template>

<style scoped>
summary { color:var(--color-accent); font-weight:650; cursor:pointer; padding-block:.5rem; }
</style>
