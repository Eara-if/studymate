<script setup lang="ts">
import { verification, localDate, type Question } from './question'
defineProps<{ question: Question }>()
</script>

<template>
  <span class="badge" :class="question.verification">{{ verification(question) }}</span>
  <small v-if="question.checkedAt">核对人 {{ question.checkedBy }} · {{ localDate(question.checkedAt) }}</small>
</template>

<style scoped>
.badge { display:inline-block; border-radius:8px; padding:.16rem .55rem; font-weight:650; font-size:.84rem;
  background:var(--practice-warm); color:var(--practice-brown); }
.teamVerified,.verified { color:var(--practice-green); background:var(--practice-mint); }
.selfVerified { background:var(--color-accent-wash); color:var(--color-accent); }
small { display:block; color:var(--color-muted); }
</style>
