<script setup lang="ts">
import { ref } from 'vue'
import { api, explain } from '../../api'
import { localDate, type Assessment } from './question'
const props = defineProps<{ record:Assessment }>()
const emit = defineEmits<{ saved:[data:Assessment]; reload:[]; review:[] }>()
const error = ref('')
const busy = ref(false)

async function assess(value:string) {
  if (busy.value || value === props.record.value) return
  busy.value = true
  error.value = ''
  try {
    const saved = await api<Partial<Assessment>>('/practice/attempts/' + props.record.attemptId + '/assessment',
      'PUT', { value, revision:props.record.revision })
    emit('saved', { ...props.record, reviewTaskId:undefined, ...saved })
  } catch (cause) { error.value = explain(cause) }
  finally { busy.value = false }
}
</script>

<template>
  <fieldset :disabled="busy">
    <legend>简答自评</legend>
    <button v-for="value in ['掌握','部分掌握','需要复习']" :key="value"
      :aria-pressed="record.value === value" @click="assess(value)">{{ value==='需要复习'?'未学内容':value }}</button>
    <small role="status">{{ busy ? '保存中…' : record.assessedAt ? '已保存 · ' + localDate(record.assessedAt) + '（北京时间）' : '选择后自动保存，独立于客观题得分。' }}</small>
    <button v-if="record.reviewTaskId" class="text-action" @click="$emit('review')">查看复习安排</button>
    <p v-if="error" role="alert">{{ error }} <button class="text-action" @click="$emit('reload')">重新加载自评</button></p>
  </fieldset>
</template>

<style scoped>
fieldset { border:0; padding:.6rem 0; margin:0; }
legend { padding:0; font-weight:650; }
button[aria-pressed] { border:1px solid var(--color-rule); margin:0 .35rem .35rem 0; font-size:.9rem; }
button[aria-pressed=true] { color:var(--practice-green); background:var(--practice-mint); border-color:var(--practice-teal); }
small { display:block; color:var(--color-muted); }
</style>
