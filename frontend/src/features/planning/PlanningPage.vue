<script setup lang="ts">
import { computed, onActivated, nextTick, ref, watch } from 'vue'

import AvailabilityEditor from './AvailabilityEditor.vue'
import PlanTaskList from './PlanTaskList.vue'
import { useCompanion } from '../companion/state'
const companion = useCompanion()
import {
  ApiFailure, readOccupiedTimes, type OccupiedTime, readSuggestion, type Suggestion,
  confirmDraft,
  createDraft,
  readActivePlan,
  readDueReviews,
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

const props = defineProps<{ courseId: string; reportId?:string }>()

const courseId = computed(() => props.courseId)

const weekStart = ref(mondayOf(new Date()))
const occupied = ref<OccupiedTime[]>([])
const occupiedState = ref<'loading' | 'ready' | 'error'>('loading')
const refreshCalendar = ref(0)
watch([courseId, weekStart, refreshCalendar], async (_, __, cleanup) => {
  const controller = new AbortController()
  cleanup(() => controller.abort())
  occupied.value = []
  occupiedState.value = 'loading'
  try {
    const slots = await readOccupiedTimes(courseId.value, weekStart.value, controller.signal)
    if (!controller.signal.aborted) {
      occupied.value = slots
      occupiedState.value = 'ready'
    }
  } catch {
    if (!controller.signal.aborted) occupiedState.value = 'error'
  }
}, { immediate: true })
const examDate = ref('')
const scopeText = ref('')
const budgetHours = ref(5)
const extraMinutes = ref(0)
const minutes = computed(()=>Number(budgetHours.value)*60 + Number(extraMinutes.value))
const notice = computed(()=> minutes.value>10080 ? '最多 168 小时，即 10080 分钟。' :
  minutes.value>6720 ? '超过 112 小时，确认草案前将再次提醒。' :
  minutes.value>4200 ? '超过 70 小时，建议减少任务并留出休息时间。' :
  minutes.value>2400 ? '超过 40 小时，学习安排较集中，请核对可用时段。' : '')
const suggestion = ref<Suggestion>()
const problem = ref('')
watch(minutes,(n,_,cancel)=>{
  if (!props.reportId) return
  suggestion.value = undefined
  if (!Number.isInteger(n) || n<30 || n>10080) return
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
const targetScore = ref<number | ''>('')
const availability = ref<AvailabilityWindow[]>([])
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
watch([weekStart, examDate, scopeText, budgetHours, extraMinutes, targetScore, availability, reviewDemands, contentItems],
  () => {
    if (draft.value?.status === 'draft') edited.value = true
    status.value = null
  }, { deep: true })
const canConfirm = computed(
  () => draft.value !== null && draft.value.tasks.length > 0 && draft.value.status === 'draft' && !busy.value && !syncing.value && !edited.value,
)

const scopeItems = computed(() =>
  scopeText.value
    .split(/[,，、;；\n]/)
    .map((item) => item.trim())
    .filter(Boolean),
)

// Weekly reports already supply their own budgeted recommendations.
const scheduledContent = computed<ContentItem[]>(() => {
  if (props.reportId) return contentItems.value
  const explicit = new Set([...reviewDemands.value, ...contentItems.value].map(item => item.topic.trim()))
  return [...contentItems.value, ...scopeItems.value
    .filter(topic => !explicit.has(topic))
    .map(topic => ({ topic, kind: 'new' as const, estimatedMinutes: 30, autoEstimate: true }))]
})

function setStatus(tone: 'info' | 'success' | 'error', message: string) {
  status.value = { tone, message }
}

function buildGoal(): PlanGoal {
  return {
    examDate: examDate.value,
    scope: scopeItems.value,
    weeklyBudgetMinutes: minutes.value,
    targetScore: targetScore.value === '' ? null : targetScore.value,
    availability: availability.value,
  }
}

function validate(): string | null {
  if (!weekStart.value) return '请选择计划周的周一。'
  if (!examDate.value) return '请填写考核日期。'
  if (examDate.value < toISODate(new Date())) return '考核日期不能早于今天。'
  if (examDate.value < weekStart.value) return '考核日期不能早于计划周的周一。'
  const lastExamDate = parseISODate(weekStart.value)
  lastExamDate.setDate(lastExamDate.getDate() + 365)
  if (examDate.value > toISODate(lastExamDate)) return '考核日期须在计划周开始后的 365 天内。'
  if (scopeItems.value.length === 0) return '请至少填写一项学习范围。'
  if (new Set(scopeItems.value).size !== scopeItems.value.length) return '学习范围有重复项，请合并后再生成。'
  if (!Number.isInteger(budgetHours.value) || !Number.isInteger(extraMinutes.value) ||
      extraMinutes.value<0 || extraMinutes.value>59 || minutes.value<30 || minutes.value>10080) {
    return '请填写整小时及 0–59 分钟，每周合计 30 至 10080 分钟。'
  }
  if (props.reportId && !suggestion.value) return '请先等待周报建议加载。'
  const score = targetScore.value
  if (score !== '' && (!Number.isInteger(score) || score < 0 || score > 100)) {
    return '目标成绩请填写 0 到 100 的整数，也可以留空。'
  }
  for (const window of availability.value) {
    if (!window.start || !window.end) return `请补全${WEEKDAYS[window.weekday]}的开始和结束时间。`
    if (toMinutes(window.end) <= toMinutes(window.start)) {
      return `${WEEKDAYS[window.weekday]} 的 ${window.start}-${window.end} 结束时间必须晚于开始时间。`
    }
  }
  for (const demand of reviewDemands.value) {
    if (!demand.topic.trim()) return '到期复习需要填写知识点名称。'
    if (!demand.dueDate) return '到期复习需要填写原复习截止日。'
  }
  for (const item of contentItems.value) {
    if (!item.topic.trim()) return '待补内容需要填写知识点名称。'
  }
  for (const { topic, estimatedMinutes } of [...reviewDemands.value, ...contentItems.value]) {
    if (!Number.isInteger(estimatedMinutes) || estimatedMinutes < 15 || estimatedMinutes > 180) {
      return `“${topic}”的预计分钟请填写 15 到 180 的整数。`
    }
  }
  return null
}

async function submitDraft() {
  if (busy.value || syncing.value) return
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
      setStatus('info', '草案已生成；确认后才会替换在用计划。')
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
  if (draft.value.weeklyBudgetMinutes > 6720 && !confirm('这份草案每周超过 112 小时，请确认已考虑休息时间。仍要启用吗？')) return
  busy.value = true
  try {
    const result = await confirmDraft(
      draft.value.draftId,
      {
        expectedVersion: activePlan.value?.planVersionId ?? null,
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

async function loadActivePlan() {
  try {
    activePlan.value = await readActivePlan(courseId.value)
  } catch (error) {
    handleFailure(error)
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
  if (imported.has(id)) excluded.add(id)
  reviewDemands.value = reviewDemands.value.filter((_, current) => current !== index)
}

function patchReviewDemand(index: number, change: Partial<ReviewDemand>) {
  reviewDemands.value = reviewDemands.value.map((item, current) =>
    current === index ? { ...item, ...change } : item,
  )
}

function addContentItem() {
  contentItems.value = [
    ...contentItems.value,
    { topic: '', kind: 'weak', estimatedMinutes: 30 },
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

// Keep manual rows and explicit removals across activations of the cached form.
let imported = new Set<string>()
const excluded = new Set<string>()

async function loadDueReviews() {
  // The weekly report endpoint already merges its budgeted suggestions.
  if (props.reportId || busy.value || syncing.value) return
  syncing.value = true
  try {
    const tasks = await readDueReviews(courseId.value)
    const current = new Set(tasks.map(t => t.taskId))
    const retained = reviewDemands.value.filter(row => !imported.has(row.taskId) || current.has(row.taskId))
    const removed = reviewDemands.value.length - retained.length
    const known = new Set(retained.map(row => row.taskId))
    const added = tasks
      .filter((task) => !known.has(task.taskId) && !excluded.has(task.taskId))
      .map((task) => ({
        taskId: task.taskId,
        topic: courseId.value === 'sample-course' && task.knowledgePoint === 'sample-topic'
          ? '导数与微分' : task.knowledgePoint,
        originalDueDate: task.originalDue,
        dueDate: task.due,
        estimatedMinutes: 30,
      }))
    imported = current
    if (added.length || removed) reviewDemands.value = [...retained, ...added]
    reviewHint.value = tasks.length === 0
      ? '当前没有到期复习任务。'
      : `已从复习任务载入 ${added.length} 项到期复习，共 ${tasks.length} 项。`
    if (removed) reviewHint.value += `已移除 ${removed} 项不再到期的自动任务。`
  } catch {
    reviewHint.value = '到期复习读取失败，可稍后重试或手动添加。'
  } finally {
    syncing.value = false
  }
}

let loadingPlan: Promise<void> | undefined
onActivated(() => {
  refreshCalendar.value++
  if (draft.value?.status !== 'draft') loadingPlan = loadActivePlan()
})
async function showProgress() {
  await loadingPlan
  await nextTick()
  document.querySelector('.active-plan')?.scrollIntoView({ block: 'start' })
}
defineExpose({ showProgress })
onActivated(loadDueReviews)
</script>

<template>
  <section class="planning" aria-labelledby="planning-title">
    <header class="page-header">
      <h2 id="planning-title" tabindex="-1">学习计划</h2>
      <p class="subtitle">
        填写考核日期、学习范围与每周可用时段，系统先排到期复习，再排前置、薄弱和未学内容，
        尽量分散到不同日期，按需安排错题练习（最多 20%），跳过已过去的北京时间。可用时段是可选时间，任务较少时无需填满。确认后才会替换在用计划。
      </p>
    </header>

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
            <input v-model="examDate" type="date" :disabled="busy" />
          </label>

          <label class="field">
            <span>每周学习预算（小时）</span>
            <input
              v-model.number="budgetHours"
              type="number"
              min="0"
              max="168"
              step="1"
              :disabled="busy"
            />
          </label>

          <label class="field">
            <span>另加分钟</span>
            <input type="number" min="0" max="59" step="1" v-model.number="extraMinutes" :disabled="busy"/>
          </label>
          <label class="field">
            <span>目标成绩（可选，0–100）</span>
            <input
              v-model.number="targetScore"
              type="number"
              min="0"
              max="100"
              step="1"
              :disabled="busy"
            />
          </label>
        </div>

        <p class="hint" role="status">每周合计 {{ minutes }} 分钟 · 平均每天约 {{ Math.round(minutes/7) }} 分钟</p>
        <p v-if="notice" class="budget-note" :class="{high:minutes>4200, extreme:minutes>6720}" role="status">{{notice}}</p>
        <p v-if="problem" role="alert">{{problem}}</p>
        <div v-if="suggestion" class="status status-info">
          <strong>下周草案 · 从个人周报带入建议</strong>
          <p>建议不超过每周预算的 20%（{{suggestion.limitMinutes}} 分钟），待确认后生效。</p>
          <p v-for="(a,i) in suggestion.adjustments" :key="i">{{a.topic}} · {{a.minutes}} 分钟</p>
          <p v-if="suggestion.uncovered.length">另有 {{suggestion.uncovered.length}} 项超出建议预算。</p>
        </div>
        <label class="field wide">
          <span>学习范围（用逗号分隔）</span>
          <textarea
            v-model="scopeText"
            rows="2"
            :disabled="busy"
            placeholder="例如：函数与极限、导数与微分、积分"
          />
        </label>
      </fieldset>

      <p class="hint" v-if="reportId">周报模式按建议和手填任务排程，学习范围仅记录目标。</p>
      <p class="hint" v-else>默认每项 30 分钟，近 30 天有至少三道不同题的有效记录时按表现估时 15–45 分钟。同名的到期复习或待补内容沿用你填写的时长，不重复添加。排不下的会列在草案下方。</p>
      <fieldset>
        <legend>本周其他课程的学习计划</legend>
        <p v-if="occupiedState === 'loading'" role="status">正在读取已占时段…</p>
        <p v-else-if="occupiedState === 'error'" role="alert">已占时段读取失败。<button type="button" @click="refreshCalendar++">重试</button></p>
        <p v-else-if="!occupied.length">其他课程本周没有已确认的任务。</p>
        <template v-else>
          <p>草案会从你填写的可用时段中扣除以下任务，只使用剩余时间。</p>
          <ul><li v-for="(slot, i) in occupied" :key="i">
            {{ slot.date }} {{ slot.start }}–{{ slot.end }} · {{ slot.courseTitle }} · {{ slot.topic }}
          </li></ul>
        </template>
      </fieldset>
      <AvailabilityEditor v-model="availability" :disabled="busy" />

      <fieldset>
        <legend>到期复习（来自复习策略）</legend>
        <p v-if="reportId" class="hint">周报建议按上方预算自动排入。这里仅填写额外复习任务。</p>
        <div v-else class="review-sync">
          <span v-if="syncing" role="status">正在同步到期复习…</span>
          <button type="button" class="button-secondary" :disabled="busy || syncing" @click="loadDueReviews">刷新到期复习</button>
          <span class="hint" role="status">{{ reviewHint }}</span>
        </div>
        <p v-if="!reportId && reviewDemands.length === 0" class="hint">
          没有到期复习时，本周会优先安排前置补充与薄弱知识点。
        </p>
        <ol v-else class="rows">
          <li v-for="(demand, index) in reviewDemands" :key="demand.taskId" class="row">
            <label class="field">
              <span>知识点</span>
              <input
                :value="demand.topic"
                :disabled="busy"
                placeholder="例如：函数极限"
                @input="patchReviewDemand(index, { topic: ($event.target as HTMLInputElement).value })"
              />
            </label>
            <label class="field">
              <span>{{ demand.originalDueDate ? '当前复习截止日' : '原复习截止日' }}</span>
              <input
                :value="demand.dueDate"
                type="date"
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
                step="15"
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

      <fieldset>
        <legend>待补内容</legend>
        <p v-if="contentItems.length === 0" class="hint">
          可以补充前置知识、薄弱知识点或未学内容，系统会在复习之后装载。
        </p>
        <ol v-else class="rows">
          <li v-for="(item, index) in contentItems" :key="index" class="row">
            <label class="field">
              <span>知识点</span>
              <input
                :value="item.topic"
                :disabled="busy"
                placeholder="例如：洛必达法则"
                @input="patchContentItem(index, { topic: ($event.target as HTMLInputElement).value })"
              />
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
                step="15"
                :disabled="busy"
              />
            </label>
            <label><input type="checkbox" :checked="item.allowSplit !== false" :disabled="busy"
              @change="item.allowSplit = item.allowSplit === false" /> 允许分段</label>
            <button
              type="button"
              class="button-secondary button-remove"
              :disabled="busy"
              :aria-label="`删除待补内容 ${item.topic || index + 1}`"
              @click="removeContentItem(index)"
            >
              删除
            </button>
          </li>
        </ol>
        <button type="button" class="button-secondary button-add" :disabled="busy" @click="addContentItem">
          添加待补内容
        </button>
      </fieldset>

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
      <p v-else-if="!draft" class="hint">手动填写后，先点“生成草案”预览安排，再点“确认计划”使其生效。</p>
      <p class="hint" v-if="draft && !draft.tasks.length && !edited">没有排入任务，请调整学习时段或改选下一周再生成。</p>
      <div class="actions">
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

    <section v-if="draft" class="draft" aria-labelledby="draft-title">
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
          <dt>预算</dt>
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

      <PlanTaskList :tasks="draft.tasks" :uncovered="draft.uncovered" />
    </section>

    <section v-if="activePlan" class="active-plan" aria-labelledby="active-title">
      <h2 id="active-title">在用计划</h2>
      <p v-if="!activePlan.hasActivePlan" class="hint">
        本学期还没有生效的计划。确认草案后就成为在用计划。
      </p>
      <template v-else>
        <p class="hint">
          版本 {{ activePlan.planVersionId }} · {{ activePlan.tasks.length }} 项任务 ·
          数据版本 {{ activePlan.dataRevision }}
        </p>
        <PlanTaskList :version="activePlan.planVersionId" :tasks="activePlan.tasks" :uncovered="activePlan.uncovered" title="在用任务" />
      </template>
    </section>

    <p v-if="confirmed" class="status status-success" role="status">
      <span class="status-tone">成功：</span>
      计划版本 {{ confirmed.planVersionId }} 已生效<template
        v-if="confirmed.supersededPlanVersionId"
      >
        ，原版本 {{ confirmed.supersededPlanVersionId }} 已作废</template
      >。
    </p>
  </section>
</template>

<style scoped>
.planning {
  display: grid;
  gap: 1.5rem;
  max-inline-size: 52rem;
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
