<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, explain, RequestError } from '../../shared/api'
import StudyCard from '../ai/StudyCard.vue'
import type { Card, Material } from '../ai/types'
import QuestionInput from '../practice/QuestionInput.vue'
import { cleanAnswer, emptyAnswer, hasAnswer } from '../practice/question'
import type { Answer, Preview, Question } from '../practice/question'

const props = defineProps<{ courseId: string; taskId: string }>()
const emit = defineEmits<{ close: []; done: [message: string] }>()
const question = ref<Question>()
const cards = ref<Card[]>([])
const materials = ref<Material[]>([])
const answer = ref<Answer>('')
const loading = ref(true)
const sending = ref(false)
const pending = ref(false)
const error = ref('')
let practiceId: string
const submissionId = crypto.randomUUID()

onMounted(async () => {
  try {
    const query = new URLSearchParams({ courseId: props.courseId, reviewTaskId: props.taskId })
    const preview = await api<Preview>('/practice/preview?' + query)
    if (preview.practiceId && preview.questions.length) {
      practiceId = preview.practiceId
      question.value = preview.questions[0]
      answer.value = emptyAnswer(question.value)
    } else {
      cards.value = await api<Card[]>('/ai/reviews/'+encodeURIComponent(props.taskId)+'/questions')
      if (cards.value.length) {
        const id = encodeURIComponent(props.courseId)
        const path = cards.value[0].sourceRefs[0]?.materialVersionId.startsWith('catalog-')
          ? '/ai/catalog/'+id : '/courses/'+id+'/materials'
        materials.value = (await api<Material[]>(path)).map(m=>({...m,courseId:props.courseId}))
      }
    }
  } catch (cause) {
    error.value = explain(cause)
  } finally {
    loading.value = false
  }
})

async function submit() {
  if (sending.value || !question.value || !hasAnswer(answer.value)) return
  error.value = ''
  sending.value = pending.value = true
  try {
    const result = await api<{
      score: number
      nextReview: { due: string; streak: number; examCheck?: boolean; examPassed?: boolean }
    }>(
      '/practice/submissions', 'POST', {
        courseId: props.courseId, reviewTaskId: props.taskId, practiceId, submissionId,
        questionVersionId: question.value.questionVersionId, answer: cleanAnswer(answer.value),
      })
    const feedback = result.score === 1 ? '回答正确' : '未全部答对，连续答对次数已清零'
    const next = result.nextReview
    const schedule = next.examPassed ? '已通过本轮考前检验，恢复常规间隔。下次复习日期为 '
      : next.examCheck ? '下次考前检验安排在 ' : '下次复习日期为 '
    emit('done', `${feedback}。${schedule}${next.due}。`)
  } catch (cause) {
    if (cause instanceof RequestError && cause.status < 500) pending.value = false
    error.value = pending.value ? '提交结果待确认，请重试同一份答案。' : explain(cause)
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <div class="challenge" :aria-busy="loading || sending">
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="loading">正在选题…</p>
    <template v-else-if="question">
      <QuestionInput v-model="answer" :question="question" :disabled="pending"/>
      <small>独立答对全部内容可增加连续答对次数，答错后连续次数清零。</small>
      <button class="button-primary" :disabled="sending || !hasAnswer(answer)" @click="submit">
        {{ sending ? '提交中…' : pending ? '重试提交' : '提交复习答案' }}
      </button>
    </template>
    <template v-else-if="cards.length">
      <p>本次回顾 AI 错题，核对参考答案后可在复习列表标记已回顾。</p>
      <StudyCard v-for="(card,i) in cards" :key="card.id" :card="card" :materials="materials" practice @changed="cards[i]=$event"/>
    </template>
    <p v-else-if="!error" role="status">当前没有近 24 小时内未作答的已核对客观题。可以先回看资料，再标记已回顾，连续答对次数不变。</p>
    <button class="text-action" :disabled="sending" @click="emit('close')">返回复习列表</button>
  </div>
</template>

<style scoped>
.challenge { display: grid; justify-items: start; gap: .9rem; padding-top: .8rem; }
.challenge :deep(fieldset) { width: 100%; }
.challenge p { margin: 0; }
</style>
