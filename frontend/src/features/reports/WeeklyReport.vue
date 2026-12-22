<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { confirmDraft, rejectDraft } from '../planning/api'
import type { DraftInput, PlanDraft } from '../planning/types'
import {
  createReportDraft, getHistoricalReport, getPlanSuggestion, getReport,
  type Adjustment, type Attempt, type PlanSuggestion, type Review, type WeeklyReport,
} from './api'
import { displayTime, shanghaiMonday, shiftDate } from './dates'

const props = defineProps<{
  courseId: string
  courseTitle?: string
  personal?: boolean
  planBaseline?: DraftInput
  sample?: WeeklyReport
}>()
const emit = defineEmits<{ editPlan: [draft: PlanDraft] }>()
const thisWeek = shanghaiMonday()
const week = ref(props.sample?.weekStart ?? thisWeek)
const historyId = ref<string | null>(null)
const reloadKey = ref(0)
const report = ref<WeeklyReport | null>(null)
const error = ref('')
const loading = ref(false)
const budget = ref(180)
const maxWeeklyBudgetMinutes = 7 * 24 * 60
const suggestion = ref<PlanSuggestion | null>(null)
const suggestionError = ref('')
const suggesting = ref(false)
let suggestionRequest: AbortController | undefined
const draft = ref<PlanDraft | null>(null)
const draftBusy = ref(false)
const planStatus = ref('')
const planError = ref('')
let confirmationId: string | undefined

const reviewStatuses: Record<Review['status'], string> = {
  pending: '待复习', postponed: '已推迟', ignored: '已忽略', completed: '已完成',
}
const attemptTypes: Record<Attempt['category'], string> = {
  verified: '已核对客观题', reference: '参考练习', selfAssessment: '简答自评', skipped: '跳过',
}
const limitBudget = computed(() => props.planBaseline?.goal.weeklyBudgetMinutes ?? budget.value)
const validBudget = computed(() => Number.isInteger(limitBudget.value)
  && limitBudget.value >= 30 && limitBudget.value <= maxWeeklyBudgetMinutes)
const historical = computed(() => historyId.value !== null)
const canDraft = computed(() => props.personal && props.planBaseline && !historical.value
  && suggestion.value?.adjustments.length && !draft.value)

const showPercent = (value: number | null, absent = '暂无数据') => value === null ? absent : `${value}%`
const performanceLabel = (value: number | null) => {
  if (value === null) return '记录不足'
  if (value < 60) return '优先复习'
  if (value < 80) return '继续巩固'
  return '近期表现稳定'
}
const reason = (item: Adjustment) => item.reason === 'review_due'
  ? `复习待完成，原定 ${item.originalDue}`
  : item.reason === 'recent_miss' ? '本周有错题，建议再练，样本不足以判断掌握度'
  : item.reason === 'topic_below_60' ? '该知识点近 30 天有效样本的完整答对率低于 60%'
  : '本周已核对客观题的完整答对率低于 60%'

watch(() => props.courseId, () => { historyId.value = null }, { flush: 'sync' })
watch([() => props.courseId, () => props.sample, week, historyId, reloadKey], async (_, __, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  suggestionRequest?.abort()
  report.value = null
  suggestion.value = null
  suggestionError.value = ''
  suggesting.value = false
  draft.value = null
  planStatus.value = ''
  planError.value = ''
  error.value = ''
  if (props.sample) {
    report.value = props.sample
    loading.value = false
    return
  }
  loading.value = true
  try {
    const result = historyId.value
      ? await getHistoricalReport(historyId.value, controller.signal)
      : await getReport(props.courseId, week.value, controller.signal)
    if (!controller.signal.aborted) report.value = result
  } catch (problem) {
    if (!controller.signal.aborted) error.value = problem instanceof Error ? problem.message : '周报加载失败。'
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}, { immediate: true })

function moveWeek(offset: number) {
  historyId.value = null
  week.value = shiftDate(week.value, offset)
}

watch(limitBudget, () => {
  suggestionRequest?.abort()
  suggestion.value = null
  suggestionError.value = ''
  suggesting.value = false
})

async function loadSuggestion() {
  if (!report.value || !validBudget.value || suggesting.value) return
  const controller = new AbortController()
  suggestionRequest = controller
  suggesting.value = true
  suggestionError.value = ''
  suggestion.value = null
  try {
    const result = await getPlanSuggestion(report.value.aggregateId, limitBudget.value, controller.signal)
    if (!controller.signal.aborted) suggestion.value = result
  } catch (problem) {
    if (!controller.signal.aborted) {
      suggestionError.value = problem instanceof Error ? problem.message : '计划建议加载失败。'
    }
  } finally {
    if (!controller.signal.aborted) suggesting.value = false
  }
}

async function savePlan(action: 'create' | 'confirm' | 'reject') {
  const source = report.value?.aggregateId
  if (draftBusy.value || !source) return
  draftBusy.value = true
  planStatus.value = ''
  planError.value = ''
  try {
    if (action === 'create' && props.planBaseline && suggestion.value) {
      const result = await createReportDraft(source, { ...props.planBaseline, weekStart: suggestion.value.weekStart })
      if (report.value?.aggregateId !== source) return
      draft.value = result
      confirmationId = undefined
      planStatus.value = '计划草案已生成，等待确认。'
    } else if (action === 'confirm' && draft.value) {
      confirmationId ??= crypto.randomUUID()
      const result = await confirmDraft(draft.value.draftId, {
        expectedVersion: draft.value.baseActivePlanVersionId,
        submissionId: confirmationId,
      }, draft.value.draftRevision)
      if (report.value?.aggregateId !== source) return
      draft.value = { ...draft.value, status: 'confirmed' }
      planStatus.value = `计划版本 ${result.planVersionId} 已生效。`
    } else if (action === 'reject' && draft.value) {
      const result = await rejectDraft(draft.value.draftId, draft.value.draftRevision)
      if (report.value?.aggregateId !== source) return
      draft.value = result
      planStatus.value = '草案已拒绝，继续使用当前计划。'
    }
  } catch (problem) {
    if (report.value?.aggregateId === source) {
      planError.value = problem instanceof Error ? problem.message : '保存计划失败。'
    }
  } finally {
    draftBusy.value = false
  }
}
</script>

<template>
  <section class="weekly-report" aria-labelledby="weekly-report-title" :aria-busy="loading">
    <header class="report-header">
      <div>
        <p v-if="courseTitle" class="muted">{{ courseTitle }}</p>
        <h2 id="weekly-report-title" tabindex="-1">学习周报</h2>
        <p class="muted">{{ week }} 至 {{ shiftDate(week, 6) }}（北京时间）</p>
      </div>
      <nav v-if="!sample" class="actions" aria-label="周报日期">
        <button type="button" class="button-secondary" :disabled="loading || draftBusy"
                @click="moveWeek(-7)">上一周</button>
        <button type="button" class="button-secondary" :disabled="loading || draftBusy || week >= thisWeek"
                @click="moveWeek(7)">下一周</button>
      </nav>
    </header>

    <p v-if="loading" role="status">正在读取学习记录…</p>
    <div v-else-if="error" class="report-panel">
      <p class="warning" role="alert">{{ error }}</p>
      <button type="button" class="button-secondary" @click="reloadKey++">重试</button>
      <button v-if="historical" type="button" class="text-action" @click="historyId = null">返回最新版本</button>
    </div>

    <template v-else-if="report">
      <p v-if="!report.attempts.length && !report.reviews.length" role="status">本周还没有作答或原定到期的复习。</p>
      <dl class="metrics">
        <div>
          <dt>已核对客观题得分率</dt>
          <dd>{{ showPercent(report.verified.percent) }}</dd>
          <dd class="metric-note">得分 {{ report.verified.earned }} / {{ report.verified.possible }} · 完整答对 {{ report.verified.correct }} / {{ report.verified.count }} 题</dd>
        </div>
        <div>
          <dt>AI 题目参考得分率</dt>
          <dd>{{ showPercent(report.reference.percent) }}</dd>
          <dd class="metric-note">参考得分 {{ report.reference.earned }} / {{ report.reference.possible }} · {{ report.reference.count }} 题</dd>
        </div>
        <div>
          <dt>复习完成率</dt>
          <dd>{{ showPercent(report.review.percent, '不适用') }}</dd>
          <dd class="metric-note">周末前完成 {{ report.review.completed }} / 原定到期 {{ report.review.due }} 项</dd>
        </div>
      </dl>
      <p class="muted counts">简答 {{ report.selfAssessments }} 次 · 跳过 {{ report.skipped }} 次 · 重做 {{ report.redone }} 次</p>

      <div class="report-panel">
        <h3>与上周比较</h3>
        <p v-if="report.trend.changePoints === null">记录不足。两周各需 10 次有效作答，且各覆盖至少 3 道不同题。</p>
        <p v-else>本周 {{ report.trend.current.percent }}%，上周 {{ report.trend.previous.percent }}%，变化
          {{ report.trend.changePoints > 0 ? '+' : '' }}{{ report.trend.changePoints }} 个百分点。</p>
        <p class="muted">本周 {{ report.trend.current.count }} 次 / {{ report.trend.current.distinctQuestions }} 道题 · 上周 {{ report.trend.previous.count }} 次 / {{ report.trend.previous.distinctQuestions }} 道题</p>
        <details v-if="report.recentPerformance.length">
          <summary>查看知识点近期表现</summary>
          <ul>
            <li v-for="item in report.recentPerformance" :key="item.topic">
              {{ item.topic }} · {{ performanceLabel(item.sample.percent) }} · 答对 {{ item.sample.correct }} / {{ item.sample.count }} 次
            </li>
          </ul>
        </details>
      </div>

      <details class="report-panel">
        <summary>作答记录（{{ report.attempts.length }}）</summary>
        <p class="muted">得分率只计非重做的对应题目，简答、跳过和重做单列。</p>
        <ul v-if="report.attempts.length" class="records">
          <li v-for="row in report.attempts" :key="row.attemptId">
            <strong>{{ row.topic }}</strong>
            <span>{{ displayTime(row.submittedAt) }} · {{ attemptTypes[row.category] }}<template v-if="row.redoOf"> · 重做</template></span>
            <span v-if="row.score !== null">{{ row.score }}<template v-if="row.maximum !== null"> / {{ row.maximum }}</template></span>
            <span v-if="row.revision > 1">评分修订 v{{ row.revision }}</span>
          </li>
        </ul>
      </details>

      <details class="report-panel">
        <summary>复习记录（{{ report.reviews.length }}）</summary>
        <p class="muted">推迟或忽略仍计入原定到期周。跨周完成时，原到期周的完成数保持原样。</p>
        <ul v-if="report.reviews.length" class="records">
          <li v-for="row in report.reviews" :key="row.taskId">
            <strong>{{ row.topic }}</strong>
            <span>原定 {{ row.originalDue }} · {{ reviewStatuses[row.status] }}</span>
            <span v-if="row.due !== row.originalDue">改至 {{ row.due }}</span>
          </li>
        </ul>
      </details>

      <div class="report-panel">
        <h3>下周调整建议</h3>
        <p v-if="!report.adjustments.length">根据本周作答与到期复习，暂无调整建议。</p>
        <template v-else>
          <ul class="records">
            <li v-for="item in report.adjustments" :key="item.taskId ?? item.topic">
              <strong>{{ item.topic }}</strong> <span>{{ reason(item) }}</span>
            </li>
          </ul>
          <form v-if="!sample" class="actions" @submit.prevent="loadSuggestion">
            <label v-if="!planBaseline" class="budget-field">
              下周预算（分钟）
              <input v-model.number="budget" type="number" min="30" :max="maxWeeklyBudgetMinutes" required />
            </label>
            <button type="submit" class="button-secondary" :disabled="suggesting || !validBudget || draftBusy">
              {{ suggesting ? '正在计算…' : '预览调整' }}
            </button>
          </form>
          <p v-if="suggestionError" class="warning" role="alert">{{ suggestionError }}</p>
        </template>
        <div v-if="suggestion" aria-live="polite">
          <p>{{ suggestion.weekStart }} 起的一周 · 调整上限 {{ suggestion.limitMinutes }} 分钟（下周预算的 20%）</p>
          <ul v-if="suggestion.adjustments.length">
            <li v-for="item in suggestion.adjustments" :key="item.taskId ?? item.topic">{{ item.topic }} · {{ item.minutes }} 分钟</li>
          </ul>
          <p v-if="suggestion.uncovered.length" class="muted">预算内未覆盖 {{ suggestion.uncovered.map(item => item.topic).join('、') }}。</p>
          <button v-if="canDraft" type="button" class="button-primary" :disabled="draftBusy"
                  @click="savePlan('create')">生成计划草案</button>
        </div>
        <template v-if="draft">
          <ul class="records">
            <li v-for="task in draft.tasks" :key="task.taskId">{{ task.date }} {{ task.start }}–{{ task.end }} · {{ task.topic }}</li>
          </ul>
          <p v-if="draft.uncovered.length" class="muted">时段内未覆盖 {{ draft.uncovered.map(task => task.topic).join('、') }}。</p>
          <div v-if="draft.status === 'draft'" class="actions">
            <button type="button" class="button-primary" :disabled="draftBusy" @click="savePlan('confirm')">确认计划</button>
            <button type="button" class="button-secondary" :disabled="draftBusy" @click="emit('editPlan', draft)">编辑草案</button>
            <button type="button" class="text-action" :disabled="draftBusy" @click="savePlan('reject')">拒绝草案</button>
          </div>
        </template>
        <p v-if="planStatus" role="status">{{ planStatus }}</p>
        <p v-if="planError" class="warning" role="alert">{{ planError }}</p>
      </div>

      <footer class="snapshot muted">
        <span>快照 v{{ report.version }} · 截至 {{ displayTime(report.dataCutoff) }} · 数据 {{ report.dataRevision }} · {{ report.ruleVersion }}</span>
        <button v-if="historical" type="button" class="text-action" :disabled="draftBusy"
                @click="historyId = null">返回最新版本</button>
        <button v-if="report.supersedesAggregateId" type="button" class="text-action" :disabled="draftBusy"
                @click="historyId = report.supersedesAggregateId">查看上一版本</button>
      </footer>
    </template>
  </section>
</template>

<style scoped>
.weekly-report { display: grid; gap: 1rem; min-inline-size: 0; }
.report-header, .actions, .snapshot { display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem; }
.report-header { justify-content: space-between; }
h2, h3, p, dl, dd { margin: 0; }
h2, h3 { font-family: var(--font-heading); }
h2 { font-size: clamp(1.8rem, 5vw, 2.6rem); }
.muted, .metric-note { color: var(--color-muted); }
.metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 13rem), 1fr)); gap: 0.75rem; }
.metrics > div, .report-panel { border: 1px solid var(--color-rule); background: var(--color-surface); padding: clamp(0.9rem, 3vw, 1.3rem); }
.metrics dt, summary { font-weight: 650; }
.metrics dd:first-of-type { color: var(--color-accent); font-size: 1.75rem; font-weight: 700; }
.metric-note, .snapshot { font-size: 0.86rem; overflow-wrap: anywhere; }
.report-panel > * + * { margin-block-start: 0.55rem; }
.records { padding: 0; margin-block-end: 0; list-style: none; }
.records li { display: flex; align-items: baseline; flex-wrap: wrap; gap: 0.15rem 0.65rem; padding-block: 0.45rem; border-block-start: 1px solid var(--color-rule); }
summary { cursor: pointer; }
.warning { color: var(--color-danger); }
.budget-field { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: center; }
input { min-block-size: 2.75rem; max-inline-size: 7rem; padding-inline: 0.45rem; border: 1px solid var(--color-field); color: inherit; font: inherit; background: var(--color-surface); }
button:disabled { opacity: 0.55; cursor: default; }
</style>
