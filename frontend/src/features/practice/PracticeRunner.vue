<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { api, explain, RequestError } from '../../api'

const props = defineProps<{ userId: string; courseId: string }>()
defineEmits<{ review: []; back: [] }>()
const labels = { single: '单选', multiple: '多选', fill: '填空', trueFalse: '判断', short: '简答' }
type Kind = keyof typeof labels
type Answer = string | string[]
interface Question {
  questionVersionId: string; stem: string; type: Kind; options: string[]; topic: string
  verification: string; recent: boolean; due: boolean
  source?: { title: string; page: number; text: string }
}
interface Preview { practiceId: string | null; questions: Question[] }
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
const topic = ref('')
const loading = ref(false)
const sending = ref(false)
const error = ref('')
const storageWarning = ref('')
const heading = ref<HTMLElement>()
const feedback = ref<Record<string,string>>({})
const items = computed(() => bank.value.questions)
const topics = computed(() => [...new Set(items.value.map(q => q.topic))])
const byId = computed(() => new Map(items.value.map(q => [q.questionVersionId,q])))
const quota: Record<Kind,number> = { single: 4, multiple: 3, fill: 3, trueFalse: 3, short: 2 }
const selected = computed(() => {
  const counts = { ...quota }
  const first: Question[] = [], extra: Question[] = []
  for (const q of items.value) {
    if (topic.value && q.topic !== topic.value) continue
    if (counts[q.type]-- > 0) first.push(q)
    else extra.push(q)
  }
  return first.concat(extra).slice(0, 15)
})
const entries = computed(() => state.value?.entries ?? [])
const current = computed(() => entries.value[state.value?.index ?? 0])
const question = computed(() => byId.value.get(current.value?.questionVersionId))
const confirmed = computed(() => entries.value.filter(e => e.receipt).length)
const hasReview = computed(() => entries.value.some(e => e.receipt?.reviewTaskId))
const key = computed(() => JSON.stringify(['practice-v2', props.userId, props.courseId, bank.value.practiceId]))
const answered = (e:Entry) => Array.isArray(e.answer) ? !!e.answer.length : !!e.answer.trim()
const verification = (q: Question) => q.verification === 'verified' ? '已核对' : 'AI 待核对'
const letter = (i:number) => String.fromCharCode(65 + i)
function score(category: string) {
  const group = entries.value.filter(e => e.receipt?.category === category)
  return group.length ? group.reduce((n,e) => n + (e.receipt?.score ?? 0), 0) + ' / ' + group.length : '暂无'
}
function save() {
  try {
    sessionStorage.setItem(key.value, JSON.stringify(state.value))
    storageWarning.value = ''
  } catch { storageWarning.value = '当前浏览器无法保存进度，请保持页面打开。' }
}
async function load() {
  loading.value = true
  error.value = ''
  try {
    bank.value = await api<Preview>('/practice/preview?' + new URLSearchParams({courseId:props.courseId}))
    try {
      const stored = JSON.parse(sessionStorage.getItem(key.value) || 'null') as Progress | null
      if (stored?.entries.length && stored.entries.every(e => byId.value.has(e.questionVersionId))) state.value = stored
      else if (stored) storageWarning.value = '题目版本已更新，旧进度无法继续。'
    } catch { storageWarning.value = '无法恢复本标签页的练习进度。' }
  } catch (e) { error.value = explain(e) }
  finally { loading.value = false }
}
onMounted(load)
async function focus() { await nextTick(); heading.value?.focus() }
function start(redo = false) {
  const prior = entries.value
  const ids = redo ? prior.map(e => e.questionVersionId) : selected.value.map(q => q.questionVersionId)
  state.value = { phase: 'answer', index: 0, round: redo ? (state.value?.round ?? 1) + 1 : 1,
    entries: ids.map((id,i) => ({
      questionVersionId: id, answer: byId.value.get(id)?.type === 'multiple' ? [] : '',
      skipped: false, redoOf: redo ? prior[i].receipt?.attemptId : undefined, correction: redo && prior[i].viewed,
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
  entry.answer = question.value?.type === 'multiple' ? [] : ''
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
        answer: skipped ? undefined : typeof entry.answer === 'string' ? entry.answer.trim() : entry.answer,
      })
      save()
    }
    state.value.phase = 'result'
    save()
    focus()
  } catch (e) {
    error.value = e instanceof RequestError && e.status === 409 ? '提交内容冲突，已保留原答案与编号，请核对回执。' : explain(e)
  } finally { sending.value = false }
}
async function showFeedback(entry: Entry) {
  error.value = ''
  try {
    const id = entry.receipt!.attemptId
    const result = await api<{reference: Answer}>('/practice/attempts/' + id + '/feedback')
    feedback.value[id] = String(result.reference)
    entry.viewed = true
    save()
  } catch (e) { error.value = explain(e) }
}
function reset() {
  try { sessionStorage.removeItem(key.value) } catch { storageWarning.value = '进度无法清除。' }
  state.value = undefined
  topic.value = ''
  load()
  focus()
}
</script>

<template>
  <div class="runner">
    <p v-if="storageWarning" role="status">{{ storageWarning }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="loading" role="status">正在加载练习…</p>
    <template v-else-if="!state">
      <h3 ref="heading" tabindex="-1">练习准备</h3>
      <template v-if="items.length">
        <label>练习范围
          <select v-model="topic"><option value="">全部知识点</option><option v-for="t in topics" :key="t">{{ t }}</option></select>
        </label>
        <p>本组 {{ selected.length }} 题 · 已核对 {{ selected.filter(q => q.verification === 'verified').length }} 题 · AI 待核对 {{ selected.filter(q => q.verification !== 'verified').length }} 题</p>
        <div class="counts">
          <span v-for="(name,k) in labels" :key="k">{{ name }} <strong>{{ selected.filter(q => q.type === k).length }}</strong></span>
        </div>
        <p v-if="selected.length < 15">当前范围不足 15 题，可以按实际题量开始或更换范围。</p>
        <p v-if="selected.some(q => q.recent)">题库有限，本组包含近 24 小时练过的题目。</p>
        <details><summary>查看题目来源</summary>
          <p v-for="(q,i) in selected" :key="q.questionVersionId">{{ i+1 }} · {{ q.topic }} · {{ q.source ? q.source.title + ' 第 ' + q.source.page + ' 页' : '暂无来源' }}</p>
        </details>
        <button class="button-primary" @click="start()">开始练习</button>
      </template>
      <template v-else>
        <p v-if="!error">这门课暂时没有可用题目。可切换至高等数学练习，或稍后刷新。</p>
        <div class="line"><button class="button-secondary" @click="load">重新加载练习</button>
        <button class="text-action" @click="$emit('back')">更换课程</button></div>
      </template>
    </template>
    <template v-else-if="state.phase === 'answer' && question">
      <h3 ref="heading" tabindex="-1">第 {{ state.index+1 }} / {{ entries.length }} 题 · {{ labels[question.type] }} · {{ verification(question) }}</h3>
      <nav class="line" aria-label="答题卡">
        <button v-for="(e,i) in entries" :key="e.questionVersionId" :aria-current="i===state.index ? 'step' : undefined"
          :class="[i===state.index ? 'button-primary' : 'button-secondary',{done:answered(e),skipped:e.skipped}]" @click="go(i)">{{ i+1 }} {{ answered(e) ? '已答' : e.skipped ? '跳过' : '未答' }}</button>
      </nav>
      <fieldset :key="question.questionVersionId">
        <legend>{{ question.stem }}</legend>
        <template v-if="question.options.length">
          <label v-for="(option,i) in question.options" :key="i" class="choice">
            <input v-if="question.type==='multiple'" v-model="current.answer" type="checkbox" :value="letter(i)" @change="change"/>
            <input v-else v-model="current.answer" type="radio" name="choice" :value="letter(i)" @change="change"/>
            {{ letter(i) }} · {{ option }}
          </label>
        </template>
        <textarea v-else-if="question.type==='short'" v-model="current.answer" aria-label="简答" rows="4" @input="change"></textarea>
        <input v-else v-model="current.answer" aria-label="填空" @input="change"/>
      </fieldset>
      <details v-if="question.source" :key="question.questionVersionId"><summary>{{ question.source.title }} · 第 {{ question.source.page }} 页</summary>{{ question.source.text }}</details>
      <div class="line">
        <button class="button-secondary" :disabled="state.index===0" @click="go(state.index-1)">上一题</button>
        <button class="button-secondary" :disabled="state.index===entries.length-1" @click="go(state.index+1)">下一题</button>
        <button class="text-action" @click="skip">跳过本题</button>
        <button class="text-action" @click="save(); $emit('back')">保存并退出</button>
        <button class="button-primary" @click="finish">提交练习</button>
      </div>
      <small>可提前提交，未答题不计错。进度在当前浏览器标签页保留。</small>
    </template>
    <template v-else-if="state.phase==='pending'">
      <h3 ref="heading" tabindex="-1">等待确认</h3>
      <p role="status">已确认 {{ confirmed }} / {{ entries.length }} 题。重试只会发送未确认的原始提交。</p>
      <details><summary>核对答案和提交编号</summary>
        <p v-for="(e,i) in entries" :key="e.submissionId">{{ i+1 }} · {{ e.skipped ? '跳过' : e.answer }} · {{ e.submissionId }} · {{ e.receipt ? '已确认' : '待确认' }}</p>
      </details>
      <button class="button-primary" :disabled="sending" @click="send">{{ sending ? '提交中…' : '重试提交' }}</button>
    </template>
    <template v-else>
      <h3 ref="heading" tabindex="-1">练习结果 · 第 {{ state.round }} 次</h3>
      <p>已核对得分 {{ score('verified') }} · AI 参考分 {{ score('reference') }} · 简答自评 {{ entries.filter(e => e.receipt?.category==='selfAssessment').length }} 题</p>
      <div class="line">
        <button v-if="hasReview" class="button-primary" @click="$emit('review')">查看错题复习</button>
        <button class="button-secondary" @click="start(true)">重做本组</button>
        <button class="text-action" @click="reset">选择新练习</button>
      </div>
      <article v-for="(e,i) in entries" :key="e.questionVersionId">
        <h4>{{ i+1 }}. {{ byId.get(e.questionVersionId)?.stem }}</h4>
        <p>{{ e.skipped ? '未答' : e.redoOf ? (e.correction ? '看答案后订正' : '重复练习') : '首次作答' }} · {{ e.skipped ? '不计错' : String(e.answer) }}
          <span v-if="e.receipt?.score != null"> · {{ e.receipt.category==='reference' ? '参考分' : '得分' }} {{ e.receipt.score }}</span>
          <span v-if="e.receipt?.reviewTaskId"> · 已加入错题复习</span></p>
        <details v-if="byId.get(e.questionVersionId)?.source"><summary>来源第 {{ byId.get(e.questionVersionId)?.source?.page }} 页</summary>{{ byId.get(e.questionVersionId)?.source?.text }}</details>
        <template v-if="e.receipt && !e.skipped">
          <button class="text-action" @click="showFeedback(e)">查看参考答案</button>
          <p v-if="feedback[e.receipt.attemptId]">{{ feedback[e.receipt.attemptId] }}</p>
          <label v-if="e.receipt.category==='selfAssessment'">简答自评（本标签页）
            <select v-model="e.assessment" @change="save"><option :value="undefined" disabled>请选择</option><option>掌握</option><option>部分掌握</option><option>需要复习</option></select>
          </label>
        </template>
      </article>
    </template>
  </div>
</template>

<style scoped>
.counts { display:grid; grid-template-columns: repeat(auto-fit,minmax(95px,1fr)); gap:.65rem; }
.counts span { border-radius:14px; padding:.8rem; display:flex; justify-content:space-between; align-items:center; background:#e7efff; color:#244ca9; font-size:.9rem; }
.counts strong { font-size:1.3rem; }
.counts span:nth-child(2) { background:#d8f7ec; color:#176753; }
.counts span:nth-child(3) { background:#fff1cf; color:#875110; }
.counts span:nth-child(4) { background:#f0e9ff; color:#6846af; }
.counts span:nth-child(5) { background:#ffebec; color:#a04554; }
.runner { display: grid; gap: 1rem; overflow-wrap: anywhere; }
.runner > * { min-width: 0; margin: 0; }
.runner > button { justify-self: start; }
.line { display: flex; gap: .6rem; flex-wrap: wrap; align-items: center; }
nav button { font-size: .85rem; padding: .25rem .6rem; }
.choice { display: flex; gap: .75rem; align-items: center; min-height: 44px; }
fieldset { border: 1px solid var(--color-rule); padding: 1rem; }
legend, summary { color: var(--color-accent); font-weight: 650; }
summary { cursor: pointer; padding-block: .5rem; }
article { border-top: 1px solid var(--color-rule); }
textarea { width: 100%; }
</style>
