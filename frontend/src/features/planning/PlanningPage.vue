<script setup lang="ts">
import { computed, onActivated, nextTick, reactive, ref, watch } from 'vue'

import { api } from '../../shared/api'
import WeeklyCalendar from './WeeklyCalendar.vue'
import AvailabilityEditor from './AvailabilityEditor.vue'
import WeeklyTaskEditor from './WeeklyTaskEditor.vue'
import PlanTaskList from './PlanTaskList.vue'
import { useCompanion } from '../companion/state'
import { beijing } from '../companion/reminders'
import { shanghaiMonday, shiftDate } from '../reports/dates'
const companion = useCompanion()
import {
  ApiFailure, readSuggestion, type Suggestion,
  confirmDraft,
  createDraft,
  readActivePlan,
  readWeekReviews,
  type DueReviewTask,
  readDraft,
  rejectDraft,
  updateDraft,
} from './api'
import {
  CONTENT_KIND_OPTIONS,
  createSubmissionId,
  mondayOf,
  parseISODate,
  toISODate,
  toMinutes,
  WEEKDAYS,
} from './format'
import type {
  ActivePlan,
  AvailabilityWindow,
  ConfirmedPlan,
  ContentItem,
  ContentKind,
  PlanDraft,
  PlanGoal,
  ReviewDemand,
} from './types'

const props = defineProps<{ courseId: string; courseTitle: string; reportId?:string }>()

const courseId = computed(() => props.courseId)

const suggestedTopics = ref<string[]>([])
watch(courseId, async (id, _, cleanup) => {
  let active=true
  cleanup(()=>{active=false})
  suggestedTopics.value=[]
  try {
    const topics=await api<string[]>('/courses/'+encodeURIComponent(id)+'/plan-topics')
    if(active)suggestedTopics.value=topics
  } catch { /* Manual topic entry remains available. */ }
},{immediate:true})
const weekStart = ref(shanghaiMonday())
const refreshCalendar = ref(0)
const examDate = ref('')
const practiceMinutes = ref<number | ''>('')
const availability = ref<AvailabilityWindow[]>([])
const minutes = computed(() => availability.value.reduce((sum, window) => {
  const length = toMinutes(window.end) - toMinutes(window.start)
  return sum + (length > 0 ? length : 0)
}, 0))
const suggestion = ref<Suggestion>()
const problem = ref('')
watch(minutes,(n,_,cancel)=>{
  if (!props.reportId) return
  suggestion.value = undefined
  if (!Number.isInteger(n) || n<0 || n>10080) return
  let live = true
  const timer = setTimeout(async()=>{
    try {
      const data = await readSuggestion(props.reportId!, n)
      if (!live) return
      problem.value = ''
      suggestion.value = data
      weekStart.value = data.weekStart
    } catch { if(live) problem.value = '周报读取失败，请返回本周记录重新打开。' }
  },200)
  cancel(()=>{ live=false; clearTimeout(timer) })
},{immediate:true})
const reviewDemands = ref<ReviewDemand[]>([])
const contentItems = ref<ContentItem[]>([])

const draft = ref<PlanDraft | null>(null)
const activePlan = ref<ActivePlan | null>(null)
const confirmed = ref<ConfirmedPlan | null>(null)
const submissionId = ref<string | null>(null)
const busy = ref(false)
const syncing = ref(false)
const status = ref<{ tone: 'info' | 'success' | 'error'; message: string } | null>(null)

const edited = ref(false)
watch([weekStart, examDate, practiceMinutes, availability, reviewDemands, contentItems],
  () => {
    if (draft.value?.status === 'draft') edited.value = true
    status.value = null
  }, { deep: true })
const previewDraft = computed(() => draft.value?.status === 'draft' && draft.value.weekStart === weekStart.value
  ? draft.value : null)
const calendarTasks = computed(() => previewDraft.value?.tasks ?? activePlan.value?.tasks ?? [])
const canConfirm = computed(
  () => draft.value !== null && draft.value.tasks.length > 0 && draft.value.status === 'draft' && !busy.value && !syncing.value && !edited.value,
)

const scopeItems = computed(() => contentItems.value.map(item => item.topic.trim()).filter(Boolean))
const scheduledContent = computed(() =>
  contentItems.value.map(item => ({ ...item, topic: item.topic.trim() })),
)

function setStatus(tone: 'info' | 'success' | 'error', message: string) {
  status.value = { tone, message }
}

function buildGoal(): PlanGoal {
  return {
    examDate: examDate.value,
    scope: scopeItems.value.length ? scopeItems.value : reviewDemands.value.map(r => r.topic.trim()).filter((v,i,a) => a.indexOf(v) === i),
    practiceMinutes: practiceMinutes.value || undefined,
    availability: availability.value,
  }
}

function validate(): string | null {
  if (!weekStart.value) return '请选择计划周的周一。'
  if (!examDate.value) return '请填写考核日期。'
  if (examDate.value <= beijing(Date.now()).slice(0, 10) || examDate.value <= weekStart.value || availability.value.some(w => {
    const day = parseISODate(weekStart.value)
    day.setDate(day.getDate() + w.weekday)
    return toISODate(day) >= examDate.value
  })) return '时间不足，请选择考核日之前的复习时间。'
  if (practiceMinutes.value !== '' && (!Number.isInteger(practiceMinutes.value) || practiceMinutes.value < 15 || practiceMinutes.value > 180))
    return '错题练习时长请填写 15 到 180 的整数。'
  const lastExamDate = parseISODate(weekStart.value)
  lastExamDate.setDate(lastExamDate.getDate() + 365)
  if (examDate.value > toISODate(lastExamDate)) return '考核日期须在计划周开始后的 365 天内。'
  if (!scopeItems.value.length && !reviewDemands.value.length) return '请至少添加一项学习或复习任务。'
  if (new Set(scopeItems.value).size !== scopeItems.value.length) return '学习范围有重复项，请合并后再生成。'
  if (!availability.value.length) return '请至少添加一个可用时段。'
  if (props.reportId && !suggestion.value) return '请先等待周报建议加载。'
  for (const window of availability.value) {
    if (!window.start || !window.end) return `请补全${WEEKDAYS[window.weekday]}的开始和结束时间。`
    if (toMinutes(window.end) <= toMinutes(window.start)) {
      return `${WEEKDAYS[window.weekday]} 的 ${window.start}-${window.end} 结束时间必须晚于开始时间。`
    }
  }
  for (const demand of reviewDemands.value) {
    if (!demand.topic.trim()) return '到期复习需要填写知识点名称。'
    if (!demand.dueDate) return '请填写复习截止日。'
    if (demand.dueDate >= examDate.value) return `请将“${demand.topic}”的复习截止日设在考核日之前。`
  }
  for (const item of contentItems.value) {
    if (!item.topic.trim()) return '学习范围需要填写知识点名称。'
  }
  for (const { topic, estimatedMinutes } of [...reviewDemands.value, ...contentItems.value]) {
    if (!Number.isInteger(estimatedMinutes) || estimatedMinutes < 15 || estimatedMinutes > 180) {
      return `“${topic}”的预计分钟请填写 15 到 180 的整数。`
    }
  }
  return null
}

async function submitDraft() {
  if (busy.value || syncing.value || !activePlan.value || activePlan.value.hasActivePlan) return
  const problem = validate()
  if (problem) {
    setStatus('error', problem)
    return
  }
  busy.value = true
  try {
    const goal = buildGoal()
    if (draft.value && draft.value.status === 'draft' && !props.reportId && draft.value.weekStart === weekStart.value) {
      draft.value = await updateDraft(
        draft.value.draftId,
        {
          goal,
          reviewDemands: reviewDemands.value,
          contentItems: scheduledContent.value,
        },
        draft.value.draftRevision,
      )
      setStatus('info', '已按新的输入重新生成草案；在用计划未被改动。')
    } else {
      draft.value = await createDraft(courseId.value, {
        weekStart: weekStart.value,
        goal,
        reviewDemands: reviewDemands.value,
        contentItems: scheduledContent.value,
        dataRevision: draft.value?.dataRevision ?? 'data-1',
        policyVersion: 'adaptive-v1',
      }, props.reportId)
      submissionId.value = createSubmissionId()
      confirmed.value = null
      await loadActivePlan()
      setStatus('info', '草案已生成，请核对安排后确认。')
    }
    edited.value = false
  } catch (error) {
    handleFailure(error)
  } finally {
    busy.value = false
  }
}

async function confirmPlan() {
  if (!draft.value || !canConfirm.value) return
  busy.value = true
  try {
    const result = await confirmDraft(
      draft.value.draftId,
      {
        expectedVersion: draft.value.baseActivePlanVersionId,
        submissionId: submissionId.value ?? createSubmissionId(),
      },
      draft.value.draftRevision,
    )
    submissionId.value = result.submissionId
    confirmed.value = result
    draft.value = { ...draft.value, status: 'confirmed' }
    await loadActivePlan()
    void companion.refresh()
    setStatus(
      'success',
      result.replay ? '该提交此前已确认过，返回既有的计划版本。' : '计划已确认并生效。',
    )
  } catch (error) {
    handleFailure(error)
  } finally {
    busy.value = false
  }
}

async function rejectPlan() {
  if (!draft.value || busy.value) return
  busy.value = true
  try {
    draft.value = await rejectDraft(draft.value.draftId, draft.value.draftRevision)
    setStatus(
      'info',
      '草案已拒绝：在用计划保持不变。可以修改输入后重新生成草案。',
    )
  } catch (error) {
    handleFailure(error)
  } finally {
    busy.value = false
  }
}

function handleFailure(error: unknown) {
  if (!(error instanceof ApiFailure)) {
    setStatus('error', '请求失败，请检查后端是否已启动后重试。')
    return
  }
  if (error.status === 412) {
    setStatus('error', `${error.message}（草案版本已变，请重新载入草案后再确认）`)
  } else if (error.status === 409) {
    refreshCalendar.value++
    draft.value = null
    loadActivePlan()
    setStatus('error', error.message)
  } else {
    setStatus('error', error.message)
  }
}

async function reloadDraft() {
  if (!draft.value) return
  busy.value = true
  try {
    draft.value = await readDraft(draft.value.draftId)
    setStatus('info', '已重新载入草案。')
  } catch (error) {
    handleFailure(error)
  } finally {
    busy.value = false
  }
}

let planRequest = 0
async function loadActivePlan() {
  const request = ++planRequest
  try {
    const course = courseId.value
    const week = weekStart.value
    const result = await readActivePlan(course, week)
    if (request !== planRequest || course !== courseId.value || week !== weekStart.value) return
    activePlan.value = result
    if (result.examDate) examDate.value = result.examDate
  } catch (error) {
    if (request === planRequest) setStatus('error', error instanceof Error ? error.message : '计划读取失败。')
  }
}

function addReviewDemand() {
  reviewDemands.value = [
    ...reviewDemands.value,
    { taskId: `review-${Date.now()}`, topic: '', dueDate: '', estimatedMinutes: 30 },
  ]
}

function removeReviewDemand(index: number) {
  const id = reviewDemands.value[index].taskId
  if (imported.has(id)) {
    excluded.add(id)
    reviewHint.value = '已从计划中移除该任务，错题复习记录仍保留。'
  }
  examChecks.value.delete(id)
  reviewDemands.value = reviewDemands.value.filter((_, current) => current !== index)
}

function patchReviewDemand(index: number, change: Partial<ReviewDemand>) {
  const row = reviewDemands.value[index]
  if ('dueDate' in change && imported.has(row.taskId)) editedDates.add(row.taskId)
  Object.assign(row, change)
}

function addContentItem() {
  contentItems.value = [
    ...contentItems.value,
    { topic: '', kind: 'new', activity: 'learn', estimatedMinutes: 30 },
  ]
}

function removeContentItem(index: number) {
  contentItems.value = contentItems.value.filter((_, current) => current !== index)
}

function patchContentItem(index: number, change: Partial<ContentItem>) {
  contentItems.value = contentItems.value.map((item, current) =>
    current === index ? { ...item, ...change } : item,
  )
}

const reviewHint = ref('')
const refreshReviews = ref(0)
const examChecks = ref(new Set<string>())
// Keep edits by task ID even when changing the preview temporarily hides a row.
const imported = new Map<string, ReviewDemand>()
const editedDates = new Set<string>()
const excluded = new Set<string>()
let lastReviewQuery = ''

function syncReviews(tasks: DueReviewTask[]) {
  const manual = reviewDemands.value.filter(row => !imported.has(row.taskId))
  const eligible = tasks.filter(task => !excluded.has(task.taskId))
  examChecks.value = new Set(eligible.filter(task => task.examCheck).map(task => task.taskId))
  const rows = eligible.map(task => {
    let row = imported.get(task.taskId)
    if (!row) {
      row = reactive({
        taskId: task.taskId,
        topic: courseId.value === 'sample-course' && task.knowledgePoint === 'sample-topic'
          ? '导数与微分' : task.knowledgePoint,
        originalDueDate: task.originalDue,
        dueDate: task.due,
        estimatedMinutes: 30,
      })
      imported.set(task.taskId, row)
    } else {
      row.originalDueDate = task.originalDue
      if (!editedDates.has(task.taskId)) row.dueDate = task.due
    }
    return row
  })
  const next = [...rows, ...manual]
  // An unchanged refresh must not invalidate a draft that is ready to confirm.
  if (next.length !== reviewDemands.value.length || next.some((row, i) => row !== reviewDemands.value[i])) {
    reviewDemands.value = next
  }
  reviewHint.value = tasks.length
    ? `已从复习任务载入 ${rows.length} 项，范围包括逾期及所选周内到期的任务。`
    : '当前没有到期复习任务。'
}

let loadingPlan: Promise<void> | undefined
watch([courseId, weekStart], () => {
  activePlan.value = null
  draft.value = null
  confirmed.value = null
  if (weekStart.value) loadingPlan = loadActivePlan()
}, { immediate: true })

watch(
  [courseId, weekStart, examDate, () => props.reportId, () => activePlan.value?.hasActivePlan, refreshReviews],
  async ([course, week, exam, report, hasPlan], _, cleanup) => {
    // Reports have a separate suggestion budget. Existing plans can only be edited explicitly.
    if (report || hasPlan !== false || !week) return
    const request = new AbortController()
    cleanup(() => { request.abort(); syncing.value = false })
    syncing.value = true
    reviewHint.value = ''
    const preview = !activePlan.value?.examDate && exam > beijing(Date.now()).slice(0, 10)
      && exam > week && exam <= shiftDate(week, 365) ? exam : undefined
    const query = JSON.stringify([course, week, exam])
    try {
      const tasks = await readWeekReviews(course, week, preview, request.signal)
      if (request.signal.aborted) return
      syncReviews(tasks)
      lastReviewQuery = query
    } catch {
      if (request.signal.aborted) return
      if (lastReviewQuery !== query) syncReviews([])
      reviewHint.value = '到期复习读取失败，可稍后重试或手动添加。'
    } finally {
      if (!request.signal.aborted) syncing.value = false
    }
  },
)

onActivated(() => {
  refreshCalendar.value++
  if (!activePlan.value) return
  if (draft.value?.status !== 'draft') loadingPlan = loadActivePlan()
  refreshReviews.value++
})
async function showProgress() {
  await loadingPlan
  await nextTick()
  document.querySelector('.active-plan')?.scrollIntoView({ block: 'start' })
}
defineExpose({ showProgress })
</script>

<template>
  <section class="planning" aria-labelledby="planning-title">
    <header class="page-header">
      <h2 id="planning-title" tabindex="-1">学习计划</h2>
      <p class="subtitle">
        填写考核日期、学习范围与每周可用时段，系统先排到期复习，再安排学习范围内的知识点，
        尽量分散到不同日期，按需安排错题练习（最多 20%），跳过已过去的北京时间。可用时段是可选时间，任务较少时无需填满。每周计划确认后，可直接增删或修改任务。
      </p>
    </header>

    <datalist :id="'plan-topics-'+courseId"><option v-for="topic in suggestedTopics" :key="topic" :value="topic"/></datalist>
    <div class="planning-columns">
      <aside class="calendar-side">
        <WeeklyCalendar :course-title="props.courseTitle" :current-tasks="calendarTasks" :preview="!!previewDraft" :course-id="courseId" :week-start="weekStart" :refresh="refreshCalendar" />
      </aside>
    <form class="goal-form" novalidate @submit.prevent="submitDraft">
      <fieldset>
        <legend>学习目标</legend>
        <div class="grid">
          <label class="field">
            <span>计划周（周一）</span>
            <input
              v-model="weekStart"
              type="date"
              :disabled="busy || !!reportId"
              @change="weekStart && (weekStart = mondayOf(parseISODate(weekStart)))"
            />
          </label>

          <label class="field">
            <span>考核日期</span>
            <input v-model="examDate" type="date" :disabled="busy || !!activePlan?.examDate || !activePlan" />
          </label>

        </div>
        <small v-if="activePlan && !activePlan.examDate && !activePlan.hasActivePlan" class="hint">
          首次生成草案会锁定本课程的考核日期，并提前安排需要考前检验的错题。
        </small>
        <p v-if="problem" role="alert">{{problem}}</p>
        <div v-if="suggestion" class="status status-info">
          <strong>下周草案 · 从个人周报带入建议</strong>
          <p>建议不超过所选可用时间的 20%（{{suggestion.limitMinutes}} 分钟），待确认后生效。</p>
          <p v-for="(a,i) in suggestion.adjustments" :key="i">{{a.topic}} · {{a.minutes}} 分钟</p>
          <p v-if="suggestion.uncovered.length">另有 {{suggestion.uncovered.length}} 项超出建议时长。</p>
        </div>
      </fieldset>

      <button v-if="!activePlan && status?.tone === 'error'" type="button" @click="loadActivePlan">重新读取计划</button>
      <WeeklyTaskEditor v-if="activePlan?.hasActivePlan" :key="courseId + weekStart + activePlan.planVersionId"
        :course-id="courseId" :week="weekStart" :plan="activePlan"
        @saved="activePlan = $event; draft = null; refreshCalendar++; companion.refresh()" />
      <template v-else-if="activePlan">
      <fieldset>
        <legend>学习范围</legend>
        <p v-if="contentItems.length === 0" class="hint">
          添加想学的知识点，填写类型和预计时长。系统先排到期复习，再安排这里的知识点。
        </p>
        <ol v-else class="rows">
          <li v-for="(item, index) in contentItems" :key="index" class="row">
            <label class="field">
              <span>知识点</span>
              <input
                :list="'plan-topics-'+courseId" :value="item.topic"
                :disabled="busy"
                placeholder="例如：洛必达法则"
                @input="patchContentItem(index, { topic: ($event.target as HTMLInputElement).value })"
              />
            </label>
            <label class="field">
              <span>学习方式</span>
              <select v-model="item.activity" :disabled="busy">
                <option value="learn">学新课</option><option value="exercise">做题</option>
              </select>
            </label>
            <label class="field">
              <span>类型</span>
              <select
                :value="item.kind"
                :disabled="busy"
                @change="patchContentItem(index, { kind: ($event.target as HTMLSelectElement).value as ContentKind })"
              >
                <option
                  v-for="option in CONTENT_KIND_OPTIONS"
                  :key="option.value"
                  :value="option.value"
                >
                  {{ option.label }}
                </option>
              </select>
            </label>
            <label class="field">
              <span>预计分钟</span>
              <input
                v-model.number="item.estimatedMinutes"
                type="number"
                min="15"
                max="180"
                step="1"
                :disabled="busy"
              />
            </label>
            <label><input type="checkbox" :checked="item.allowSplit !== false" :disabled="busy"
              @change="item.allowSplit = item.allowSplit === false" /> 允许分段</label>
            <button
              type="button"
              class="button-secondary button-remove"
              :disabled="busy"
              :aria-label="`删除知识点 ${item.topic || index + 1}`"
              @click="removeContentItem(index)"
            >
              删除
            </button>
          </li>
        </ol>
        <button type="button" class="button-secondary button-add" :disabled="busy" @click="addContentItem">
          添加知识点
        </button>
      </fieldset>

      <AvailabilityEditor v-model="availability" :disabled="busy" />

      <fieldset>
        <legend>复习任务</legend>
        <label class="field">复习日错题练习时长（分钟，可选）
          <input v-model.number="practiceMinutes" type="number" min="15" max="180" placeholder="留空则不安排" :disabled="busy" />
        </label>
        <p v-if="reportId" class="hint">周报建议按所选可用时段自动排入。这里仅填写额外复习任务。</p>
        <div v-else class="review-sync">
          <span v-if="syncing" role="status">正在同步到期复习…</span>
          <button type="button" class="button-secondary" :disabled="busy || syncing" @click="refreshReviews++">刷新到期复习</button>
          <span class="hint" role="status">{{ reviewHint }}</span>
        </div>
        <p v-if="examChecks.size" class="hint">
          {{ examChecks.size }} 项复习已提前至考前检验，独立答对后恢复常规间隔。
        </p>
        <ol v-if="reviewDemands.length" class="rows">
          <li v-for="(demand, index) in reviewDemands" :key="demand.taskId" class="row">
            <label class="field">
              <span>知识点</span>
              <input
                :list="'plan-topics-'+courseId" :value="demand.topic"
                :disabled="busy"
                placeholder="例如：函数极限"
                @input="patchReviewDemand(index, { topic: ($event.target as HTMLInputElement).value })"
              />
            </label>
            <label class="field">
              <span>{{ examChecks.has(demand.taskId) ? '考前检验截止日' : demand.originalDueDate ? '当前复习截止日' : '原复习截止日' }}</span>
              <input
                :value="demand.dueDate"
                type="date"
                :max="examDate ? shiftDate(examDate, -1) : undefined"
                :disabled="busy"
                @input="patchReviewDemand(index, { dueDate: ($event.target as HTMLInputElement).value })"
              />
            </label>
            <label class="field">
              <span>预计分钟</span>
              <input
                v-model.number="demand.estimatedMinutes"
                type="number"
                min="15"
                max="180"
                step="1"
                :disabled="busy"
              />
            </label>
            <button
              type="button"
              class="button-secondary button-remove"
              :disabled="busy"
              :aria-label="`删除复习 ${demand.topic || index + 1}`"
              @click="removeReviewDemand(index)"
            >
              删除
            </button>
          </li>
        </ol>
        <button type="button" class="button-secondary button-add" :disabled="busy" @click="addReviewDemand">
          添加到期复习
        </button>
      </fieldset>



      </template>
      <p v-if="status" class="status" :class="`status-${status.tone}`"
         :role="status.tone === 'error' ? 'alert' : 'status'">
        <span class="status-tone">
          {{ status.tone === 'success' ? '成功' : status.tone === 'error' ? '需要处理' : '提示' }}：
        </span>
        {{ status.message }}
      </p>
      <p v-else-if="edited && draft?.status === 'draft'" class="budget-note" role="status">
        输入已修改，请重新生成草案后再确认。
      </p>
      <p v-else-if="activePlan && !activePlan.hasActivePlan && !draft" class="hint">手动填写后，先点“生成草案”预览安排，再点“确认计划”使其生效。</p>
      <p class="hint" v-if="draft && !draft.tasks.length && !edited">没有排入任务，请调整学习时段或改选下一周再生成。</p>
      <div v-if="activePlan && !activePlan.hasActivePlan" class="actions">
        <button type="submit" class="button-primary" :disabled="busy || syncing">
          {{ draft && draft.status === 'draft' ? '重新生成草案' : '生成草案' }}
        </button>
        <button type="button" class="button-primary" :disabled="!canConfirm" @click="confirmPlan">
          确认计划
        </button>
        <button
          v-if="draft && draft.status === 'draft'"
          type="button"
          class="button-secondary"
          :disabled="busy"
          @click="rejectPlan"
        >
          拒绝草案
        </button>
        <button
          v-if="draft && draft.status === 'draft'"
          type="button"
          :disabled="busy"
          @click="reloadDraft"
        >
          重新载入草案
        </button>
      </div>
    </form>
    </div>

    <section v-if="draft && !activePlan?.hasActivePlan" class="draft" aria-labelledby="draft-title">
      <h2 id="draft-title">
        草案
        <span class="badge">{{ draft.status === 'draft' ? '待确认' : draft.status==='rejected'?'已拒绝':'已确认' }}</span>
      </h2>
      <dl class="metrics">
        <div>
          <dt>计划周</dt>
          <dd>{{ draft.weekStart }}</dd>
        </div>
        <div>
          <dt>可用时长</dt>
          <dd>{{ draft.capacityMinutes }} 分钟</dd>
        </div>
        <div>
          <dt>错题练习已占用</dt>
          <dd>{{ draft.bufferMinutes }} 分钟</dd>
        </div>
        <div>
          <dt>已排入</dt>
          <dd>{{ draft.scheduledMinutes }} 分钟</dd>
          <dd>已安排 {{ new Set(draft.tasks.map(t => t.date)).size }} 天</dd>
        </div>
        <div>
          <dt>草案版本</dt>
          <dd>{{ draft.draftRevision }}</dd>
        </div>
      </dl>

      <ul v-if="draft.warnings.length" class="warnings">
        <li v-for="warning in draft.warnings" :key="warning">{{ warning }}</li>
      </ul>

      <PlanTaskList :course-id="courseId" :tasks="draft.tasks" :uncovered="draft.uncovered" />
    </section>

    <section v-if="activePlan" class="active-plan" aria-labelledby="active-title">
      <h2 id="active-title">在用计划</h2>
      <p v-if="!activePlan.hasActivePlan" class="hint">
        所选周还没有生效的计划。确认草案后就成为在用计划。
      </p>
      <template v-else>
        <p class="hint">
          版本 {{ activePlan.planVersionId }} · {{ activePlan.tasks.length }} 项任务 ·
          数据版本 {{ activePlan.dataRevision }}
        </p>
        <PlanTaskList :course-id="courseId" :version="activePlan.planVersionId" :tasks="activePlan.tasks" :uncovered="activePlan.uncovered" title="在用任务" />
      </template>
    </section>

    <p v-if="confirmed" class="status status-success" role="status">
      <span class="status-tone">成功：</span>
      计划版本 {{ confirmed.planVersionId }} 已生效。
    </p>
  </section>
</template>

<style scoped>
.planning {
  display: grid;
  gap: 1.5rem;
  min-inline-size: 0;
  margin-block-start: 1.75rem;
}

.page-header h2 {
  margin: 0 0 0.5rem;
  font-family: var(--font-heading);
  font-size: clamp(1.5rem, 3vw, 1.9rem);
  line-height: 1.3;
}

.subtitle {
  margin: 0;
  color: var(--color-muted);
  line-height: 1.6;
}

.planning-columns { display: grid; gap: 1rem; align-items: start; }
.calendar-side { min-width: 0; }
@media (min-width: 960px) {
  .planning-columns { grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr); }
  .calendar-side { grid-column: 2; grid-row: 1; position: sticky; top: 1rem; }
  .goal-form { grid-column: 1; grid-row: 1; }
}
.goal-form {
  display: grid;
  gap: 1.25rem;
}

fieldset {
  margin: 0;
  padding: 1rem 1.25rem 1.25rem;
  border: 1px solid var(--color-rule);
  border-radius: var(--control-radius);
}

legend {
  padding: 0 0.35rem;
  font-weight: 650;
}

.grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr));
  gap: 0.75rem;
}

.field {
  display: grid;
  min-width: 0;
  gap: 0.3rem;
}

.field.wide {
  margin-top: 0.75rem;
}

.field span {
  color: var(--color-muted);
  font-size: 0.85rem;
}

input,
select,
textarea {
  min-width: 0;
  min-block-size: 2.5rem;
  padding: 0.5rem 0.6rem;
  border: 1px solid var(--color-field);
  border-radius: var(--control-radius);
  background: var(--color-surface);
  color: var(--color-ink);
  font: inherit;
}

input[aria-invalid='true'] {
  border-color: var(--color-danger);
}

textarea {
  resize: vertical;
}

.rows {
  display: grid;
  gap: 0.5rem;
  margin: 0 0 0.75rem;
  padding: 0;
  list-style: none;
}

.row {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: 0.5rem;
}

.hint {
  margin: 0 0 0.75rem;
  color: var(--color-muted);
  font-size: 0.875rem;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem;
}

.button-add {
  border-style: dashed;
}

.button-remove {
  border-color: var(--color-danger);
  color: var(--color-danger);
}

button:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.status {
  margin: 0;
  padding: 0.7rem 0.9rem;
  border: 1px solid var(--color-rule);
  border-radius: var(--control-radius);
  background: var(--color-surface);
}

.status-tone {
  font-weight: 650;
}

.status-error {
  border-color: var(--color-danger);
}

.status-error .status-tone {
  color: var(--color-danger);
}

.status-success {
  border-color: var(--color-accent);
}

.status-success .status-tone {
  color: var(--color-accent);
}

.draft,
.active-plan {
  display: grid;
  gap: 1rem;
  padding: 1.25rem;
  border: 1px solid var(--color-rule);
  border-radius: var(--control-radius);
}

.draft h2,
.active-plan h2 {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  margin: 0;
  font-size: 1.15rem;
}

.badge {
  padding: 0.15rem 0.5rem;
  border: 1px solid var(--color-field);
  border-radius: 999px;
  color: var(--color-muted);
  font-size: 0.75rem;
  font-weight: 500;
}

.metrics {
  display: flex;
  flex-wrap: wrap;
  gap: 1.5rem;
  margin: 0;
}

.metrics dt {
  color: var(--color-muted);
  font-size: 0.8rem;
}

.metrics dd {
  margin: 0.15rem 0 0;
  font-variant-numeric: tabular-nums;
}

.warnings {
  margin: 0;
  padding-inline-start: 1.25rem;
  color: var(--color-muted);
  font-size: 0.9rem;
}
.budget-note {margin:0;padding:.75rem 1rem;background:#edf4ff;color:#234d97;border-radius:12px;}
.budget-note.high {background:#fff4da;color:#815016;}
.budget-note.extreme {background:#ffebe8;color:#9c3525;}
.draft,.active-plan,.goal-form,fieldset {min-width:0;overflow-wrap:anywhere;}
</style>
