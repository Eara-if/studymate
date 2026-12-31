<script setup lang="ts">
import { ref } from 'vue'
import { api, explain } from '../../shared/api'
import type { Question } from './question'

const props = defineProps<{ question: Question; attemptId: string; canCheck?: boolean }>()
const emit = defineEmits<{ updated: [state: Partial<Question>] }>()
const reason = ref('')
const busy = ref(false)
const error = ref('')
const notice = ref('')
const panel = ref<HTMLDetailsElement>()

async function update(action: 'report'|'restore'|'check') {
  if (busy.value) return
  error.value = notice.value = ''
  busy.value = true
  try {
    const state = await api<Partial<Question>>('/practice/attempts/' + props.attemptId + '/question', 'PUT',
      { action, reason: action === 'report' ? reason.value.trim() : undefined })
    if (panel.value) panel.value.open = false
    reason.value = ''
    notice.value = action === 'restore' ? '已恢复练习与统计。' :
      action === 'report' ? '已记录纠错，可随时撤回。' : '已保存个人核对记录，原评分保留。'
    emit('updated', state)
  } catch (cause) { error.value = explain(cause) }
  finally { busy.value = false }
}
</script>

<template>
  <div class="question-actions">
    <p v-if="question.paused">此版本已暂停本人的练习与统计。
      <button class="text-action" :disabled="busy" @click="update('restore')">撤回纠错</button>
    </p>
    <template v-else>
      <button v-if="canCheck && question.source && !question.checkedAt" class="button-secondary"
        :disabled="busy" @click="update('check')">已对照来源，记录本人核对</button>
      <details ref="panel">
        <summary>题目纠错</summary>
        <label>问题说明
          <textarea v-model="reason" maxlength="500" rows="2" placeholder="请说明题干、参考答案或来源中的问题"></textarea>
        </label>
        <small>请勿填写个人信息。预置题说明可由团队复核，个人课题目只在本人课程中标记。提交后暂停你对此题的练习和统计，可撤回。</small>
        <button class="button-secondary" :disabled="busy || !reason.trim()" @click="update('report')">提交纠错</button>
      </details>
    </template>
    <p v-if="notice" role="status">{{ notice }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
  </div>
</template>

<style scoped>
.question-actions { display:grid; gap:.45rem; justify-items:start; }
textarea { display:block; width:100%; }
details { width:100%; }
small { display:block; margin:.5rem 0; color:var(--color-muted); }
summary { color:var(--color-accent); padding-block:.65rem; font-weight:650; }
p { margin:.25rem 0; }
</style>
