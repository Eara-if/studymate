<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import {
  type AnswerValue,
  type PracticeScenario,
  type Question,
  type SubmissionReceipt,
  type Verdict,
  countComposition,
  evaluate,
  practiceScenarios,
  questionTypeLabels,
  readSavedPractice,
  savePractice,
  verificationLabels,
} from './samples'

type Phase = 'prep' | 'answering' | 'result'

const scenario = ref<PracticeScenario | null>(null)
const phase = ref<Phase>('prep')
const currentIndex = ref(0)
const answers = ref<Record<string, AnswerValue>>({})
const attempt = ref(1)
const submission = ref<SubmissionReceipt | null>(null)
const error = ref('')
const liveMessage = ref('')
const questionHeading = ref<HTMLElement | null>(null)
const saved = ref(readSavedPractice())

const questions = computed(() => scenario.value?.questions ?? [])
const currentQuestion = computed<Question | null>(() => questions.value[currentIndex.value] ?? null)
const composition = computed(() => (scenario.value ? countComposition(scenario.value.questions) : null))

const typeRows = computed(() => {
  const byType = composition.value?.byType
  return byType ? [...byType.entries()].map(([type, count]) => ({ type, count })) : []
})

const verificationSummary = computed(() => {
  const byVerification = composition.value?.byVerification
  if (!byVerification) return ''
  return [...byVerification.entries()]
    .map(([verification, count]) => `${verificationLabels[verification]} ${count}`)
    .join(' · ')
})

const resumeAvailable = computed(() => saved.value?.practiceId === scenario.value?.id)

const resumeCount = computed(() => {
  if (!saved.value) return 0
  return Object.values(saved.value.answers).filter((a) => a !== undefined && !(Array.isArray(a) && a.length === 0)).length
})

const answeredCount = computed(() =>
  questions.value.filter((q) => {
    const a = answers.value[q.questionVersionId]
    return a !== undefined && !(Array.isArray(a) && a.length === 0)
  }).length,
)

const currentAnswer = computed<AnswerValue>(() =>
  currentQuestion.value ? answers.value[currentQuestion.value.questionVersionId] : undefined,
)

const currentText = computed({
  get: () => (typeof currentAnswer.value === 'string' ? currentAnswer.value : ''),
  set: (value: string) => setCurrentAnswer(value),
})

function announce(message: string) {
  liveMessage.value = message
}

function persist() {
  if (!scenario.value) return
  savePractice({
    practiceId: scenario.value.id,
    currentIndex: currentIndex.value,
    answers: answers.value,
    attempt: attempt.value,
    submission: submission.value,
  })
}

function selectScenario(next: PracticeScenario) {
  scenario.value = next
  currentIndex.value = 0
  answers.value = {}
  attempt.value = 1
  submission.value = null
  error.value = ''
}

function startFresh() {
  if (!scenario.value || scenario.value.questions.length === 0) return
  currentIndex.value = 0
  answers.value = {}
  attempt.value = 1
  submission.value = null
  error.value = ''
  saved.value = null
  phase.value = 'answering'
  persist()
  focusQuestion()
}

function resume() {
  if (!scenario.value || !saved.value) return
  currentIndex.value = saved.value.currentIndex
  answers.value = saved.value.answers
  attempt.value = saved.value.attempt
  submission.value = saved.value.submission ?? null
  error.value = ''
  phase.value = 'answering'
  persist()
  focusQuestion()
}

function focusQuestion() {
  nextTick(() => questionHeading.value?.focus())
}

function goTo(index: number) {
  const max = questions.value.length - 1
  currentIndex.value = Math.max(0, Math.min(index, max))
  error.value = ''
  persist()
  focusQuestion()
}

function setCurrentAnswer(value: AnswerValue) {
  if (!currentQuestion.value) return
  const qid = currentQuestion.value.questionVersionId
  if (value === undefined || value === '' || (Array.isArray(value) && value.length === 0)) {
    delete answers.value[qid]
  } else {
    answers.value[qid] = value
  }
  error.value = ''
  persist()
}

function onRadioChange(event: Event) {
  setCurrentAnswer((event.target as HTMLInputElement).value)
}

function toggleMultiple(option: string) {
  if (!currentQuestion.value) return
  const qid = currentQuestion.value.questionVersionId
  const current = Array.isArray(answers.value[qid]) ? [...answers.value[qid]] : []
  const index = current.indexOf(option)
  if (index >= 0) current.splice(index, 1)
  else current.push(option)
  setCurrentAnswer(current.length ? current : undefined)
}

function skipCurrent() {
  if (!currentQuestion.value) return
  delete answers.value[currentQuestion.value.questionVersionId]
  announce('已跳过本题。')
  if (currentIndex.value < questions.value.length - 1) goTo(currentIndex.value + 1)
  else phase.value = 'result'
  persist()
}

function saveAndExit() {
  persist()
  phase.value = 'prep'
  saved.value = readSavedPractice()
  announce('已保存进度，可稍后继续。')
}

function endEarly() {
  persist()
  phase.value = 'result'
}

function submit() {
  if (!scenario.value) return
  const snapshot = JSON.stringify(answers.value)
  if (submission.value && submission.value.status === 'pending') {
    if (submission.value.answerSnapshot !== snapshot) {
      error.value = '提交内容已变化，请重新提交（409）。'
      return
    }
    submission.value.status = 'confirmed'
    persist()
    announce('提交已确认（幂等重试，返回同一结果）。')
    return
  }
  submission.value = {
    submissionId: `sub-${scenario.value.id}-${attempt.value}`,
    status: 'pending',
    submittedAt: new Date().toISOString(),
    answerSnapshot: snapshot,
  }
  persist()
  phase.value = 'result'
  announce('已提交，等待确认。')
}

function backToAnswer() {
  error.value = ''
  phase.value = 'answering'
  focusQuestion()
}

function redo() {
  if (!scenario.value) return
  attempt.value += 1
  answers.value = {}
  currentIndex.value = 0
  submission.value = null
  error.value = ''
  phase.value = 'answering'
  persist()
  focusQuestion()
}

function backToPrep() {
  error.value = ''
  phase.value = 'prep'
}

const resultSummary = computed(() => {
  if (!scenario.value) return null
  const verified = { correct: 0, answered: 0 }
  const ai = { correct: 0, answered: 0 }
  let shortCount = 0
  for (const q of scenario.value.questions) {
    if (q.type === 'short') {
      shortCount += 1
      continue
    }
    const verdict = evaluate(q, answers.value[q.questionVersionId])
    if (verdict === 'skipped') continue
    if (q.verification === 'aiUnverified') {
      ai.answered += 1
      if (verdict === 'correct') ai.correct += 1
    } else {
      verified.answered += 1
      if (verdict === 'correct') verified.correct += 1
    }
  }
  return { verified, ai, shortCount }
})

const resultRows = computed(() =>
  questions.value.map((q) => ({
    question: q,
    verdict: evaluate(q, answers.value[q.questionVersionId]),
    answer: answers.value[q.questionVersionId],
  })),
)

function verdictLabel(verdict: Verdict): string {
  switch (verdict) {
    case 'correct':
      return '正确'
    case 'wrong':
      return '错误'
    case 'skipped':
      return '未作答'
    case 'selfAssess':
      return '自评'
  }
}

function verdictClass(verdict: Verdict): string {
  return `verdict-${verdict}`
}

function answerText(answer: AnswerValue): string {
  if (answer === undefined) return '—'
  return Array.isArray(answer) ? answer.join('、') : answer
}

function correctText(q: Question): string {
  if (q.type === 'multiple') return (q.correctMany ?? []).join('、')
  if (q.type === 'fill') return (q.acceptedAnswers ?? [])[0] ?? ''
  if (q.type === 'short') return (q.referencePoints ?? []).join('；')
  return q.correct ?? ''
}
</script>

<template>
  <div class="practice-runner">
    <!-- 准备页 -->
    <template v-if="phase === 'prep'">
      <div class="scenario-picker" role="radiogroup" aria-label="选择练习样例">
        <span class="field-label">练习样例：</span>
        <button
          v-for="s in practiceScenarios"
          :key="s.id"
          type="button"
          class="button-secondary"
          :class="{ 'is-active': scenario?.id === s.id }"
          @click="selectScenario(s)"
        >
          {{ s.label }}
        </button>
      </div>

      <template v-if="scenario">
        <div class="composition" aria-live="polite">
          <p v-if="composition && composition.total === 0" class="error-text">
            没有可用题目。请更换学习范围或重新生成后再开始。
          </p>
          <template v-else-if="composition">
            <p v-if="composition.total < 15" class="warning-text">
              当前可用 {{ composition.total }} 题，不足默认 15 题，仍可开始。
            </p>
            <dl class="composition-grid">
              <div><dt>总题量</dt><dd>{{ composition.total }}</dd></div>
              <div v-for="row in typeRows" :key="row.type"><dt>{{ questionTypeLabels[row.type] }}</dt><dd>{{ row.count }}</dd></div>
            </dl>
            <p class="verify-line">核对状态：{{ verificationSummary }}</p>
          </template>
        </div>

        <div class="prep-actions">
          <button v-if="resumeAvailable" type="button" class="button-primary" @click="resume">
            继续上次练习（已答 {{ resumeCount }} 题）
          </button>
          <button type="button" class="button-primary" :disabled="!composition || composition.total === 0" @click="startFresh">
            开始练习
          </button>
        </div>
      </template>
    </template>

    <!-- 作答 -->
    <template v-else-if="phase === 'answering' && currentQuestion">
      <div class="practice-head">
        <p class="progress">第 {{ currentIndex + 1 }} / {{ questions.length }} 题 · 已答 {{ answeredCount }} 题</p>
        <h3 ref="questionHeading" class="question-heading" tabindex="-1">{{ currentQuestion.stem }}</h3>
        <div class="badge-row">
          <span class="badge">{{ questionTypeLabels[currentQuestion.type] }}</span>
          <span class="badge" :class="`badge-${currentQuestion.verification}`">{{ verificationLabels[currentQuestion.verification] }}</span>
          <span v-if="currentQuestion.sourcePage" class="badge badge-source">来源第 {{ currentQuestion.sourcePage }} 页</span>
        </div>
      </div>

      <p v-if="submission?.status === 'pending'" class="warning-text">当前提交待确认，修改后重试将产生冲突提示。</p>

      <fieldset v-if="currentQuestion.type === 'single' || currentQuestion.type === 'trueFalse'" class="answer-group">
        <legend class="field-label">{{ currentQuestion.type === 'trueFalse' ? '判断' : '选择答案' }}</legend>
        <label v-for="option in currentQuestion.options" :key="option" class="option">
          <input
            type="radio"
            :name="currentQuestion.questionVersionId"
            :value="option"
            :checked="currentAnswer === option"
            @change="onRadioChange"
          />
          <span>{{ option }}</span>
        </label>
      </fieldset>

      <fieldset v-else-if="currentQuestion.type === 'multiple'" class="answer-group">
        <legend class="field-label">选择答案（多选，需完全一致才得分）</legend>
        <label v-for="option in currentQuestion.options" :key="option" class="option">
          <input
            type="checkbox"
            :value="option"
            :checked="Array.isArray(currentAnswer) && currentAnswer.includes(option)"
            @change="toggleMultiple(option)"
          />
          <span>{{ option }}</span>
        </label>
      </fieldset>

      <div v-else-if="currentQuestion.type === 'fill'" class="answer-group">
        <label class="field-label" :for="'fill-' + currentQuestion.questionVersionId">填空答案</label>
        <input :id="'fill-' + currentQuestion.questionVersionId" v-model="currentText" type="text" class="text-input" placeholder="输入答案" />
      </div>

      <div v-else class="answer-group">
        <label class="field-label" :for="'short-' + currentQuestion.questionVersionId">简答（提交后对照参考要点自评）</label>
        <textarea :id="'short-' + currentQuestion.questionVersionId" v-model="currentText" class="text-input" rows="4" placeholder="写下你的答案"></textarea>
      </div>

      <div class="answer-actions">
        <button type="button" class="button-secondary" :disabled="currentIndex === 0" @click="goTo(currentIndex - 1)">上一题</button>
        <button type="button" class="button-secondary" :disabled="currentIndex === questions.length - 1" @click="goTo(currentIndex + 1)">下一题</button>
        <button type="button" class="text-action" @click="skipCurrent">跳过本题</button>
        <span class="spacer"></span>
        <button type="button" class="text-action" @click="saveAndExit">保存并退出</button>
        <button type="button" class="text-action" @click="endEarly">提前结束</button>
        <button type="button" class="button-primary" @click="submit">提交练习</button>
      </div>
    </template>

    <!-- 结果 -->
    <template v-else-if="phase === 'result' && resultSummary">
      <header class="result-head">
        <h3>练习结果</h3>
        <p class="submission-line">
          提交 ID：{{ submission?.submissionId ?? '—' }} ·
          <span :class="submission?.status === 'confirmed' ? 'status-confirmed' : 'status-pending'">
            {{ submission?.status === 'confirmed' ? '已确认' : '结果待确认' }}
          </span>
        </p>
        <p v-if="submission?.status === 'pending'" class="warning-text">结果待确认：你的答案与提交 ID 已保留，可重试原提交或返回修改。</p>
      </header>

      <p v-if="error" class="error-text" role="alert">{{ error }}</p>

      <dl class="summary-grid">
        <div><dt>已核对客观题</dt><dd>{{ resultSummary.verified.correct }} / {{ resultSummary.verified.answered }}</dd></div>
        <div><dt>AI 待核对参考得分</dt><dd>{{ resultSummary.ai.correct }} / {{ resultSummary.ai.answered }}</dd></div>
        <div><dt>简答自评</dt><dd>{{ resultSummary.shortCount }} 题</dd></div>
      </dl>

      <div class="result-actions">
        <button v-if="submission?.status === 'pending'" type="button" class="button-primary" @click="submit">重试提交</button>
        <button v-if="submission?.status === 'pending'" type="button" class="button-secondary" @click="backToAnswer">返回修改答案</button>
        <button type="button" class="button-secondary" @click="redo">重做练习</button>
        <button type="button" class="text-action" @click="backToPrep">返回准备页</button>
      </div>

      <ol class="result-list">
        <li v-for="row in resultRows" :key="row.question.questionVersionId" class="result-item">
          <div class="result-meta">
            <span class="badge">{{ questionTypeLabels[row.question.type] }}</span>
            <span class="badge" :class="`badge-${row.question.verification}`">{{ verificationLabels[row.question.verification] }}</span>
            <span v-if="row.question.sourcePage" class="badge badge-source">来源第 {{ row.question.sourcePage }} 页</span>
            <span class="verdict" :class="verdictClass(row.verdict)">{{ verdictLabel(row.verdict) }}</span>
          </div>
          <p class="result-stem">{{ row.question.stem }}</p>
          <p class="result-answer">你的答案：{{ answerText(row.answer) }}</p>
          <p v-if="row.verdict === 'wrong'" class="result-correct">正确答案：{{ correctText(row.question) }}</p>
          <p v-if="row.question.type === 'short'" class="result-correct">参考要点：{{ row.question.referencePoints?.join('；') }}</p>
        </li>
      </ol>
    </template>

    <p class="visually-hidden" role="status" aria-live="polite">{{ liveMessage }}</p>
  </div>
</template>

<style scoped>
.practice-runner {
  display: grid;
  gap: 1.25rem;
}

.field-label {
  font-size: 0.9rem;
  font-weight: 650;
}

.scenario-picker {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
}

.scenario-picker .is-active {
  background: var(--color-accent-wash);
}

.composition-grid,
.summary-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem 1.5rem;
  margin: 0.75rem 0 0;
  padding: 0;
}

.composition-grid div,
.summary-grid div {
  display: flex;
  gap: 0.4rem;
}

.composition-grid dt,
.summary-grid dt {
  color: var(--color-muted);
  font-size: 0.9rem;
}

.composition-grid dd,
.summary-grid dd {
  margin: 0;
  font-weight: 700;
}

.verify-line,
.submission-line {
  color: var(--color-muted);
  font-size: 0.9rem;
}

.prep-actions,
.result-actions,
.answer-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.6rem;
}

.prep-actions {
  margin-block-start: 0.25rem;
}

.practice-head {
  display: grid;
  gap: 0.5rem;
}

.progress {
  color: var(--color-muted);
  font-size: 0.9rem;
}

.question-heading {
  font-family: var(--font-heading);
  font-size: clamp(1.25rem, 2.6vw, 1.7rem);
  line-height: 1.4;
  overflow-wrap: anywhere;
}

.badge-row {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}

.badge {
  padding: 0.05rem 0.45rem;
  border: 1px solid var(--color-rule);
  border-radius: var(--control-radius);
  background: var(--color-accent-wash);
  color: var(--color-accent);
  font-size: 0.78rem;
  font-weight: 700;
}

.badge-aiUnverified {
  background: #f3e9d2;
  color: #7a5a1a;
  border-color: #e3d2a8;
}

.badge-source {
  background: transparent;
  color: var(--color-muted);
}

.answer-group {
  display: grid;
  gap: 0.5rem;
  margin: 0;
  padding: 0;
  border: 0;
}

.option {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  padding: 0.45rem 0.6rem;
  border: 1px solid var(--color-rule);
  border-radius: var(--control-radius);
}

.option input {
  margin: 0;
}

.text-input {
  width: 100%;
  min-height: 2.75rem;
  padding: 0.6rem 0.75rem;
  border: 1px solid var(--color-field);
  border-radius: var(--control-radius);
  background: var(--color-surface);
  color: var(--color-ink);
  font: inherit;
}

textarea.text-input {
  resize: vertical;
}

.spacer {
  flex: 1 1 auto;
}

.error-text {
  color: var(--color-danger);
  font-size: 0.9rem;
}

.warning-text {
  color: #7a5a1a;
  font-size: 0.9rem;
}

.status-confirmed {
  color: #2f6b3f;
  font-weight: 650;
}

.status-pending {
  color: #7a5a1a;
  font-weight: 650;
}

.result-head {
  display: grid;
  gap: 0.35rem;
  padding-block-end: 0.75rem;
  border-block-end: 1px solid var(--color-rule);
}

.result-head h3 {
  margin: 0;
  font-family: var(--font-heading);
  font-size: 1.4rem;
}

.result-list {
  margin: 0;
  padding: 0;
  border-block-start: 1px solid var(--color-rule);
  list-style: none;
}

.result-item {
  padding-block: 1rem;
  border-block-end: 1px solid var(--color-rule);
}

.result-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem;
}

.verdict {
  margin-inline-start: auto;
  font-weight: 700;
}

.verdict-correct {
  color: #2f6b3f;
}

.verdict-wrong {
  color: var(--color-danger);
}

.verdict-skipped,
.verdict-selfAssess {
  color: var(--color-muted);
}

.result-stem {
  margin-block-start: 0.5rem;
  font-weight: 650;
}

.result-answer,
.result-correct {
  margin-block-start: 0.3rem;
  font-size: 0.92rem;
}

.result-correct {
  color: var(--color-muted);
}

.visually-hidden {
  position: absolute;
  inline-size: 1px;
  block-size: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
  border: 0;
}

@media (max-width: 32rem) {
  .verdict {
    margin-inline-start: 0;
    inline-size: 100%;
  }
}
</style>
