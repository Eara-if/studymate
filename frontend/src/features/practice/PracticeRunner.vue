<script setup lang="ts">
import { useCompanion } from '../companion/state'
const companion=useCompanion()
import { computed, nextTick, onMounted, ref } from 'vue'
import { api, explain, RequestError } from '../../shared/api'
import QuestionInput from './QuestionInput.vue'
import QuestionSource from './QuestionSource.vue'
import { cleanAnswer, displayAnswer, displayReference, emptyAnswer, hasAnswer } from './question'
import { labels, localDate, type Answer, type Assessment, type Preview, type Reference } from './question'
import PracticeSetup from './PracticeSetup.vue'
import VerificationBadge from './VerificationBadge.vue'
import QuestionActions from './QuestionActions.vue'
import AssessmentEditor from './AssessmentEditor.vue'

const props = defineProps<{ userId: string; courseId: string; practiceCount:number }>()
defineEmits<{ review: []; back: [] }>()

interface Receipt {
  attemptId: string; category: 'verified' | 'reference' | 'selfAssessment' | 'skipped'
  score: number | null; reviewTaskId?: string
}
interface Entry {
  questionVersionId: string; answer: Answer; skipped: boolean
  submissionId?: string; redoOf?: string; receipt?: Receipt; viewed?: boolean; correction?: boolean; assessment?: string
}
interface Progress { phase: 'answer' | 'pending' | 'result'; entries: Entry[]; index: number; round: number }
const bank = ref<Preview>({ practiceId: null, questions: [] })
const state = ref<Progress>()
const pendingGroups = ref<Progress[]>([])
const pendingIds = computed(() => pendingGroups.value.flatMap(group => group.entries.map(e => e.questionVersionId)))
function pause() {
  if (!state.value) return
  pendingGroups.value.unshift(state.value)
  state.value = undefined
  save()
  focus()
}
function resumeGroup(index:number) {
  state.value = pendingGroups.value.splice(index,1)[0]
  save()
  focus()
}
const history = ref<Assessment[]>([])
const historyError = ref('')
const records = computed(() => new Map(history.value.map(r => [r.attemptId, r])))
async function loadAssessments() {
  historyError.value = ''
  try {
    history.value = await api<Assessment[]>('/practice/assessments?' + new URLSearchParams({ courseId:props.courseId }))
  } catch (cause) { historyError.value = explain(cause) }
}
function updateAssessment(saved:Assessment) {
  history.value = history.value.map(r => r.attemptId === saved.attemptId ? saved : r)
}

const loading = ref(false)
const sending = ref(false)
const error = ref('')
const storageWarning = ref('')
const heading = ref<HTMLElement>()
const feedback = ref<Record<string, { reference: string; explanation?: string }>>({})
const items = computed(() => bank.value.questions)
const paused = computed(() => items.value.filter(q => q.paused && q.reportAttemptId))
const byId = computed(() => new Map(items.value.map(q => [q.questionVersionId,q])))
const entries = computed(() => state.value?.entries ?? [])
const current = computed(() => entries.value[state.value?.index ?? 0])
const question = computed(() => byId.value.get(current.value?.questionVersionId))
const confirmed = computed(() => entries.value.filter(e => e.receipt).length)
const hasReview = computed(() => entries.value.some(e => e.receipt?.reviewTaskId))
const key = computed(() => JSON.stringify(['practice-v2', props.userId, props.courseId, bank.value.practiceId]))
const answered = (e: Entry) => hasAnswer(e.answer)
const availableEntries = computed(() => entries.value.filter(e => !byId.value.get(e.questionVersionId)?.paused))
function score(category: string) {
  const group = availableEntries.value.filter(e => e.receipt?.category === category)
  return group.length ? Number(group.reduce((n,e) => n + (e.receipt?.score ?? 0), 0).toFixed(3)) + ' / ' + group.length : '暂无'
}
function save() {
  try {
    sessionStorage.setItem(key.value, JSON.stringify({active:state.value, groups:pendingGroups.value}))
    storageWarning.value = ''
  } catch { storageWarning.value = '当前浏览器无法保存进度，请保持页面打开。' }
}
async function load() {
  loading.value = true
  error.value = ''
  try {
    bank.value = await api<Preview>('/practice/preview?' + new URLSearchParams({courseId:props.courseId}))
    await loadAssessments()
    try {
      const stored = JSON.parse(sessionStorage.getItem(key.value) || 'null')
      const valid = (group:Progress) => group?.entries.length && group.entries.every(e => byId.value.has(e.questionVersionId))
      pendingGroups.value = (stored?.groups ?? []).filter(valid)
      const active = stored?.active ?? stored
      if (valid(active)) state.value = active
      else if (active?.entries || stored?.groups?.length !== pendingGroups.value.length && stored?.groups) storageWarning.value = '部分题目版本已更新，旧进度无法继续。'
    } catch { storageWarning.value = '无法恢复本标签页的练习进度。' }
  } catch (e) { error.value = explain(e) }
  finally { loading.value = false }
}
onMounted(load)
async function focus() { await nextTick(); heading.value?.focus() }
function start(ids: string[], redo = false) {
  if (!ids.length) return
  const prior = availableEntries.value
  state.value = { phase: 'answer', index: 0, round: redo ? (state.value?.round ?? 1) + 1 : 1,
    entries: ids.map((id,i) => ({
      questionVersionId: id, answer: emptyAnswer(byId.value.get(id)),
      skipped: false, redoOf: redo ? prior[i].receipt?.attemptId : byId.value.get(id)?.completedAttemptId || undefined, correction: redo && prior[i].viewed,
    })) }
  feedback.value = {}
  error.value = ''
  save()
  focus()
}
function change() {
  current.value.skipped = false
  save()
}
function go(i:number) {
  if (!state.value) return
  state.value.index = i
  save()
  focus()
}
function skip() {
  const entry = current.value
  entry.skipped = true
  entry.answer = emptyAnswer(question.value)
  go(Math.min(state.value!.index+1, entries.value.length-1))
}
function finish() {
  if (entries.value.some(e => !answered(e)) && !confirm('还有未答题目，按跳过提交且不计错。确定结束吗？')) return
  for (const e of entries.value) {
    e.skipped = !answered(e)
    e.submissionId = crypto.randomUUID()
  }
  state.value!.phase = 'pending'
  save()
  focus()
  send()
}
async function send() {
  if (sending.value || !state.value || state.value.phase !== 'pending') return
  sending.value = true
  error.value = ''
  try {
    for (const entry of entries.value) {
      if (entry.receipt) continue
      const { submissionId, questionVersionId, skipped, redoOf } = entry
      entry.receipt = await api<Receipt>('/practice/submissions', 'POST', {
        courseId: props.courseId, practiceId: bank.value.practiceId,
        questionVersionId, submissionId, skipped, redoOf,
        answer: skipped ? undefined : cleanAnswer(entry.answer),
      })
      save()
    }
    state.value.phase = 'result'
    void companion.refresh()
    save()
    focus()
    await loadAssessments()
  } catch (e) {
    if (e instanceof RequestError && e.status === 409 && e.message.includes('暂停')) await load()
    error.value = e instanceof RequestError && e.status === 409 && !e.message.includes('暂停') ? '提交内容冲突，已保留原答案与编号，请核对回执。' : explain(e)
  } finally { sending.value = false }
}
async function showFeedback(entry: Entry) {
  error.value = ''
  try {
    const id = entry.receipt!.attemptId
    const result = await api<{reference: Reference; explanation?: string}>('/practice/attempts/' + id + '/feedback')
    feedback.value[id] = {reference: displayReference(result.reference), explanation: result.explanation}
    entry.viewed = true
    save()
  } catch (e) { error.value = explain(e) }
}
function reset() {
  try { sessionStorage.setItem(key.value, JSON.stringify({groups:pendingGroups.value})) } catch { storageWarning.value = '进度无法清除。' }
  state.value = undefined
  load().then(focus)
}
</script>

<template>
  <div class="runner" :data-studying="state?.phase==='answer'||state?.phase==='pending'">
    <p v-if="storageWarning" role="status">{{ storageWarning }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="historyError" role="alert">{{ historyError }} <button class="text-action" @click="loadAssessments">重新加载自评</button></p>
    <p v-if="loading" role="status">正在加载练习…</p>
    <template v-else-if="!state">
      <h3 ref="heading" tabindex="-1">练习准备</h3>
      <section v-if="pendingGroups.length">
        <h3>待做题目 · {{ pendingIds.length }} 题</h3>
        <details v-for="(group,i) in pendingGroups" :key="i">
          <summary>本组 {{ group.entries.length }} 题 · 已答 {{ group.entries.filter(answered).length }} 题</summary>
          <p v-for="e in group.entries" :key="e.questionVersionId">{{ answered(e)?'已答':'待做' }} · {{ byId.get(e.questionVersionId)?.stem }}</p>
          <button class="button-secondary" @click="resumeGroup(i)">继续练习</button>
        </details>
      </section>
      <PracticeSetup :pending="pendingIds" :practice-count="practiceCount" v-if="items.length" :questions="items" @start="ids => start(ids)"/>
      <template v-else>
        <p v-if="!error">这门课暂时没有可用题目。可切换至预置课程练习，或稍后刷新。</p>
        <div class="line"><button class="button-secondary" @click="load">重新加载练习</button>
        <button class="text-action" @click="$emit('back')">更换课程</button></div>
      </template>
      <details v-if="history.length">
        <summary>简答自评记录（{{ history.length }}）</summary>
        <article v-for="r in history" :key="r.attemptId">
          <strong>{{ r.stem }}</strong>
          <small>{{ localDate(r.createdAt) }}（北京时间）</small>
          <p>我的答案 · {{ displayAnswer(r.answer) }}</p>
          <AssessmentEditor :record="r" @saved="updateAssessment" @reload="loadAssessments" @review="$emit('review')"/>
        </article>
      </details>
    </template>
    <template v-else-if="state.phase === 'answer' && question">
      <h3 ref="heading" tabindex="-1">第 {{ state.index+1 }} / {{ entries.length }} 题 · {{ labels[question.type] }} · <VerificationBadge :question="question"/></h3>
      <nav class="line" aria-label="答题卡">
        <button v-for="(e,i) in entries" :key="e.questionVersionId" :aria-current="i===state.index ? 'step' : undefined"
          :class="[i===state.index ? 'button-primary' : 'button-secondary',{done:answered(e),skipped:e.skipped}]" @click="go(i)">{{ i+1 }} {{ answered(e) ? '已答' : e.skipped ? '跳过' : '未答' }}</button>
      </nav>
      <QuestionInput :key="question.questionVersionId" :question="question"
        :model-value="current.answer" @update:model-value="value => { current.answer = value; change() }"/>
      <QuestionSource :key="'source-' + question.questionVersionId" :source="question.source"/>
      <div class="line">
        <button class="button-secondary" :disabled="state.index===0" @click="go(state.index-1)">上一题</button>
        <button class="button-secondary" :disabled="state.index===entries.length-1" @click="go(state.index+1)">下一题</button>
        <button class="text-action" @click="skip">跳过本题</button>
        <button class="text-action" @click="pause()">保存并退出</button>
        <button class="button-primary" @click="finish">提交练习</button>
      </div>
      <small>可提前提交，未答题不计错。进度在当前浏览器标签页保留。</small>
    </template>
    <template v-else-if="state.phase==='pending'">
      <h3 ref="heading" tabindex="-1">等待确认</h3>
      <p role="status">已确认 {{ confirmed }} / {{ entries.length }} 题。重试只会发送未确认的原始提交。</p>
      <details><summary>核对答案和提交编号</summary>
        <p v-for="(e,i) in entries" :key="e.submissionId">{{ i+1 }} · {{ e.skipped ? '跳过' : displayAnswer(e.answer) }} · {{ e.submissionId }} · {{ e.receipt ? '已确认' : '待确认' }}</p>
      </details>
      <button class="button-primary" :disabled="sending" @click="send">{{ sending ? '提交中…' : '重试提交' }}</button>
    </template>
    <template v-else>
      <h3 ref="heading" tabindex="-1">练习结果 · 第 {{ state.round }} 次</h3>
      <p>已核对得分 {{ score('verified') }} · AI 参考分 {{ score('reference') }} · 简答自评 {{ availableEntries.filter(e => e.receipt?.category==='selfAssessment').length }} 题</p>
      <div class="line">
        <button v-if="hasReview" class="button-primary" @click="$emit('review')">查看错题复习</button>
        <button class="button-secondary" :disabled="!availableEntries.length" @click="start(availableEntries.map(e=>e.questionVersionId),true)">重做本组</button>
        <button class="text-action" @click="reset">选择新练习</button>
      </div>
      <article v-for="(e,i) in entries" :key="e.questionVersionId">
        <h4>{{ i+1 }}. {{ byId.get(e.questionVersionId)?.stem }} <VerificationBadge :question="byId.get(e.questionVersionId)!"/></h4>
        <p>{{ e.skipped ? '未答' : e.redoOf ? (e.correction ? '看答案后订正' : '重复练习') : '首次作答' }} · {{ e.skipped ? '不计错' : displayAnswer(e.answer) }}
          <span v-if="e.receipt?.score != null"> · {{ e.receipt.category==='reference' ? '参考分' : '得分' }} {{ e.receipt.score }}</span>
          <span v-if="e.receipt?.reviewTaskId"> · 已加入错题复习</span></p>
        <QuestionSource :source="byId.get(e.questionVersionId)?.source"/>
        <template v-if="e.receipt && !e.skipped">
          <button class="text-action" @click="showFeedback(e)">查看参考答案</button>
          <div v-if="feedback[e.receipt.attemptId]" class="reference">
            <strong>参考答案</strong> {{ feedback[e.receipt.attemptId].reference }}
            <p v-if="feedback[e.receipt.attemptId].explanation">解析 · {{ feedback[e.receipt.attemptId].explanation }}</p>
            <p v-else-if="byId.get(e.questionVersionId)?.source?.text">对照资料 · {{ byId.get(e.questionVersionId)?.source?.text }}</p>
          </div>
          <AssessmentEditor v-if="records.has(e.receipt.attemptId)" :record="records.get(e.receipt.attemptId)!"
            @saved="updateAssessment" @reload="loadAssessments" @review="$emit('review')"/>
          <p v-if="e.assessment && !records.get(e.receipt.attemptId)?.revision">本标签页旧自评 · {{ e.assessment }}，请重新选择以保存到账户。</p>
        </template>
        <QuestionActions v-if="e.receipt" :question="byId.get(e.questionVersionId)!" :attempt-id="e.receipt.attemptId"
          :can-check="!!feedback[e.receipt.attemptId]" @updated="data => Object.assign(byId.get(e.questionVersionId)!,data)"/>
      </article>
    </template>
    <details v-if="paused.length && state?.phase !== 'result'">
      <summary>已暂停的题目（{{ paused.length }}）</summary>
      <article v-for="q in paused" :key="q.questionVersionId">
        <strong>{{ q.stem }}</strong>
        <QuestionActions :question="q" :attempt-id="q.reportAttemptId!" @updated="data=>Object.assign(q,data)"/>
      </article>
    </details>
  </div>
</template>

<style scoped>
.runner { display: grid; gap: 1rem; overflow-wrap: anywhere; }
.runner > * { min-width: 0; margin: 0; }
.runner > button { justify-self: start; }
.line { display: flex; gap: .6rem; flex-wrap: wrap; align-items: center; }
nav button { font-size: .85rem; padding: .25rem .6rem; }
summary { color: var(--color-accent); font-weight: 650; }
summary { cursor: pointer; padding-block: .5rem; }
.reference { border-radius:var(--control-radius); background:var(--color-page); padding:.8rem; margin-bottom:.8rem; }
.reference p { color:var(--color-muted); font-size:.92rem; margin:.4rem 0 0; }
article { padding-block:1rem; border-top: 1px solid var(--color-rule); }
</style>
