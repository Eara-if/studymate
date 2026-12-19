<script setup lang="ts">
import { useCompanion } from '../companion/state'
const companion=useCompanion()
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import ReviewQuestion from './ReviewQuestion.vue'

const props = defineProps<{ courseId: string }>()
type Review = {
  taskId: string
  knowledgePoint: string
  streak: number
  originalDue: string
  due: string
  status: 'open' | 'ignored' | 'completed'
  reviewedOnly?: boolean
}
const activeTask = ref('')
const message = ref('')
function finishReview(result: string) {
  companion.celebration.value='又完成了一项复习，辛苦啦！'
  void companion.refresh()
  activeTask.value = ''
  message.value = result
  void load()
}

const reviews = ref<Review[]>([])
const orderedReviews = computed(() => [...reviews.value].sort((a,b) =>
  Number(b.status === 'open') - Number(a.status === 'open') || a.due.localeCompare(b.due)))
const busy = ref(false)
const error = ref('')
const postponeDates = ref<Record<string, string>>({})
const beijingDateFormat = new Intl.DateTimeFormat('en', {
  timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
})
const today = ref(beijingDate())
const lastPostpone = computed(() => addDays(today.value, 7))
let request: AbortController | undefined

function beijingDate() {
  const parts = beijingDateFormat.formatToParts(new Date())
  return ['year', 'month', 'day'].map((type) => parts.find((part) => part.type === type)?.value).join('-')
}

function addDays(date: string, days: number) {
  const day = new Date(`${date}T00:00:00Z`)
  day.setUTCDate(day.getUTCDate() + days)
  return day.toISOString().slice(0, 10)
}

function firstPostpone(due: string) {
  return addDays(due > today.value ? due : today.value, 1)
}

function validPostpone(review: Review, date: string) {
  return date >= firstPostpone(review.due) && date <= lastPostpone.value
}

function beginRequest() {
  request?.abort()
  request = new AbortController()
  busy.value = true
  error.value = ''
  return request.signal
}

async function load() {
  const courseId = props.courseId
  const signal = beginRequest()
  try {
    const response = await fetch('/api/reviews?' + new URLSearchParams({ courseId }), { signal })
    if (!response.ok) throw new Error(response.status === 401 ? '请先登录。' : '无法加载复习任务。')
    const data: Review[] = await response.json()
    if (signal.aborted) return
    today.value = beijingDate()
    postponeDates.value = Object.fromEntries(data.filter((review) => review.status === 'open').map((review) => {
      const selected = postponeDates.value[review.taskId]
      return [review.taskId, validPostpone(review, selected) ? selected : firstPostpone(review.due)]
    }))
    reviews.value = data
  } catch (cause) {
    if (!signal.aborted) error.value = cause instanceof Error ? cause.message : '请求失败。'
  } finally {
    if (!signal.aborted) busy.value = false
  }
}

async function act(taskId: string, action: 'postpone' | 'ignore' | 'complete', due?: string) {
  if (busy.value) return
  const signal = beginRequest()
  try {
    const response = await fetch('/api/reviews/' + encodeURIComponent(taskId) + '/actions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action, due }),
      signal,
    })
    if (!response.ok) throw new Error('复习操作保存失败，请重试。')
    if (!signal.aborted) {
      await load()
      if(action==='complete') companion.celebration.value='又完成了一项复习，辛苦啦！'
      void companion.refresh()
    }
  } catch (cause) {
    if (!signal.aborted) error.value = cause instanceof Error ? cause.message : '请求失败。'
  } finally {
    if (!signal.aborted) busy.value = false
  }
}

function postpone(review: Review) {
  today.value = beijingDate()
  const due = postponeDates.value[review.taskId]
  if (!validPostpone(review, due)) {
    error.value = '请选择比当前复习日期更晚、且在未来七天内的日期。'
    return
  }
  void act(review.taskId, 'postpone', due)
}

watch(() => props.courseId, () => {
  activeTask.value = ''
  message.value = ''
  reviews.value = []
  postponeDates.value = {}
  void load()
}, { immediate: true, flush: 'sync' })
onBeforeUnmount(() => request?.abort())
</script>

<template>
  <section aria-label="错题复习" :aria-busy="busy" :data-studying="!!activeTask">
    <h2 id="review-title" tabindex="-1">错题复习</h2>
    <p v-if="message" class="outcome" role="status">{{ message }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="!busy && !reviews.length">暂无复习任务。</p>
    <button v-if="error" class="text-action" :disabled="busy" @click="load">重新加载</button>
    <ul>
      <li v-for="review in orderedReviews" :key="review.taskId">
        <strong>{{ review.knowledgePoint === 'sample-topic' ? '导数与微分' : review.knowledgePoint }}</strong>
        <p>复习日期 {{ review.due }}，原定 {{ review.originalDue }}</p>
        <template v-if="review.status === 'open'">
          <p>连续答对 {{ review.streak }} 次{{ review.streak === 4 ? '或以上' : '' }}</p>
          <ReviewQuestion v-if="activeTask === review.taskId" :key="review.taskId"
            :course-id="courseId" :task-id="review.taskId"
            @close="activeTask = ''" @done="finishReview"/>
          <div v-else-if="!activeTask" class="actions">
            <button class="button-primary" :disabled="busy" @click="activeTask = review.taskId; message = ''">独立答题</button>
            <button class="text-action" :disabled="busy" @click="act(review.taskId, 'complete')">标记已回顾</button>
            <button class="text-action" :disabled="busy" @click="act(review.taskId, 'ignore')">忽略</button>
            <div v-if="firstPostpone(review.due) <= lastPostpone" class="postpone-controls">
              <label>
                推迟至（北京时间）
                <input
                  v-model="postponeDates[review.taskId]"
                  type="date"
                  :min="firstPostpone(review.due)"
                  :max="lastPostpone"
                  :disabled="busy"
                />
              </label>
              <button
                class="button-secondary"
                :disabled="busy || !validPostpone(review, postponeDates[review.taskId])"
                @click="postpone(review)"
              >推迟</button>
            </div>
            <p v-else>未来七天内没有可推迟的日期。</p>
          </div>
        </template>
        <p v-else-if="review.status === 'ignored'">已忽略</p>
        <p v-else>{{ review.reviewedOnly === true ? '已回顾' : '已完成' }}</p>
      </li>
    </ul>
  </section>
</template>

<style scoped>
ul { list-style: none; padding: 0; margin: 0; }
li { border-top: 1px solid var(--color-rule); padding-block: 1rem; }
li p { margin: .4rem 0; color: var(--color-muted); }
.actions { display: flex; flex-wrap: wrap; align-items: center; gap: .85rem; margin-top: 1rem; }
.outcome { padding: 1rem; background: #e0f7ee; color: #12644c; border-radius: 12px; }

.postpone-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: 0.5rem;
}

.postpone-controls label {
  display: grid;
  gap: 0.25rem;
}

.postpone-controls input {
  min-block-size: 2.75rem;
  border: 1px solid var(--color-field);
  border-radius: var(--control-radius);
  padding-inline: 0.5rem;
  background: var(--color-surface);
  color: var(--color-ink);
  font: inherit;
}
</style>
