<script setup lang="ts">
import { useCompanion } from '../companion/state'
const companion=useCompanion()
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { shiftDate } from '../reports/dates'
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
  examDate?: string
  examCheck?: boolean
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
const examDate = computed(() =>
  reviews.value.find(r => r.status === 'open' && r.examDate && r.examDate > today.value)?.examDate)
let request: AbortController | undefined

function beijingDate() {
  const parts = beijingDateFormat.formatToParts(new Date())
  return ['year', 'month', 'day'].map((type) => parts.find((part) => part.type === type)?.value).join('-')
}

function firstPostpone(due: string) {
  return shiftDate(due > today.value ? due : today.value, 1)
}

function lastPostpone(review: Review) {
  const limit = shiftDate(today.value, 7)
  return review.examDate && review.examDate > today.value && review.examDate <= limit
    ? shiftDate(review.examDate, -1) : limit
}

function validPostpone(review: Review, date: string) {
  return date >= firstPostpone(review.due) && date <= lastPostpone(review)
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
    if (response.status === 422 && action === 'postpone') {
      throw new Error('推迟日期已不可用，请重新加载后选择可用日期。')
    }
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
    error.value = `请选择比当前复习日期更晚、且不晚于 ${lastPostpone(review)} 的日期。`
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
    <p v-if="examDate" class="exam-note">
      本课程考核日期为 {{ examDate }}。
      <template v-if="examDate === shiftDate(today, 1)">今天是考前最后一天，新错题今天回顾。</template>
      <template v-else>复习间隔超过剩余天数一半时，会提前安排考前检验。独立答对后恢复常规间隔。</template>
    </p>
    <small v-if="reviews.length">常规复习间隔为 1、3、7、14、30 天，随连续答对次数增加。</small>
    <p v-if="message" class="outcome" role="status">{{ message }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="!busy && !reviews.length">暂无复习任务。</p>
    <button v-if="error" class="text-action" :disabled="busy" @click="load">重新加载</button>
    <ul>
      <li v-for="review in orderedReviews" :key="review.taskId">
        <strong>{{ review.knowledgePoint === 'sample-topic' ? '导数与微分' : review.knowledgePoint }}</strong>
        <p>
          <strong v-if="review.examCheck && review.status === 'open'">考前检验 · </strong>
          复习日期 {{ review.due }}<template v-if="review.due !== review.originalDue">，原定 {{ review.originalDue }}</template>
        </p>
        <template v-if="review.status === 'open'">
          <p>连续答对 {{ review.streak }} 次{{ review.streak === 4 ? '或以上' : '' }}</p>
          <ReviewQuestion v-if="activeTask === review.taskId" :key="review.taskId"
            :course-id="courseId" :task-id="review.taskId"
            @close="activeTask = ''" @done="finishReview"/>
          <div v-else-if="!activeTask" class="actions">
            <button class="button-primary" :disabled="busy" @click="activeTask = review.taskId; message = ''">独立答题</button>
            <button class="text-action" :disabled="busy" @click="act(review.taskId, 'complete')">标记已回顾</button>
            <button class="text-action" :disabled="busy" @click="act(review.taskId, 'ignore')">忽略</button>
            <div v-if="firstPostpone(review.due) <= lastPostpone(review)" class="postpone-controls">
              <label>
                推迟至（北京时间）
                <input
                  v-model="postponeDates[review.taskId]"
                  type="date"
                  :min="firstPostpone(review.due)"
                  :max="lastPostpone(review)"
                  :disabled="busy"
                />
              </label>
              <button
                class="button-secondary"
                :disabled="busy || !validPostpone(review, postponeDates[review.taskId])"
                @click="postpone(review)"
              >推迟</button>
            </div>
            <p v-else-if="review.examDate && lastPostpone(review) < shiftDate(today, 7)">考核日前已没有可推迟的日期。</p>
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
.exam-note { margin-bottom: .4rem; line-height: 1.6; }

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
