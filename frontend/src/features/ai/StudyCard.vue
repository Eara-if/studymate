<script setup lang="ts">
import { computed, ref } from 'vue'
import { useCompanion } from '../companion/state'
import Icon from '../../shared/Icon.vue'
import { questionTypes, type Card, type Material } from './types'
import { api, explain } from '../../shared/api'

const props = defineProps<{ card:Card; materials:Material[]; practice:boolean; completed?:boolean }>()
const emit = defineEmits<{ changed:[updated:Card]; answered:[card:Card] }>()
const feedback = {helpful:'有帮助',unhelpful:'没帮助',incorrect:'答案有误'}
const citations=computed(()=>{
  const pages=new Map<string,Card['sourceRefs'][number]>()
  for(const ref of props.card.sourceRefs) {
    pages.set(ref.materialVersionId+':'+ref.location,ref)
  }
  return [...pages.values()]
})
const answer = computed(()=>{
  const value = props.card.answerOrPoints
  if (typeof value==='boolean') return value?'正确':'错误'
  return Array.isArray(value)?value.join('\n'):value || props.card.text
})
const companion = useCompanion()
const reviewDue = ref('')
const reviewTopic = ref('')
const assessmentId = ref<number>()
const assessment = ref('')
async function assess(value:string) {
  if (busy.value || !assessmentId.value) return
  busy.value = true
  error.value = ''
  try {
    await api('/ai/assessments/'+assessmentId.value, 'PUT', {value})
    assessment.value = value
  } catch(e) { error.value = explain(e) }
  finally { busy.value = false }
}
const submitted = ref(false)
const archived = ref(!!props.completed)
const visible = computed(() => submitted.value || (!props.card.type && !props.practice))
const selected = ref<string[]>([])
const blanks = ref<string[]>([])
const blankCount = computed(() => Array.isArray(props.card.answerOrPoints) ? props.card.answerOrPoints.length : 1)
const choice = ref<string | boolean | null>(null)
const correct = ref<boolean | null>(null)
const canSubmit = computed(() => {
  switch (props.card.type) {
    case 'single': case 'trueFalse': return choice.value !== null
    case 'multiple': return selected.value.length > 0
    case 'fill': return Array.from({length: blankCount.value}, (_, i) => blanks.value[i]?.trim()).every(Boolean)
    default: return !!attempt.value.trim()
  }
})
async function submit() {
  if (!canSubmit.value || busy.value || submitted.value) return
  busy.value = true
  error.value = ''
  try {
    const c = props.card
    if (c.type) {
      const response = c.type === 'multiple' ? selected.value : c.type === 'fill' ? blanks.value :
        c.type === 'short' ? attempt.value : choice.value
      const result = await api<{correct:boolean | null; assessmentId?:number; due?:string; topic?:string}>(`/ai/jobs/${c.jobId}/items/${c.id}/check`, 'POST', {answer:response})
      correct.value = result.correct
      assessmentId.value = result.assessmentId
      reviewDue.value = result.due || ''
      reviewTopic.value = result.topic || ''
      if (reviewDue.value) void companion.refresh()
    }
    submitted.value = true
    if(c.type) emit("answered",c)
  } catch (e) { error.value = explain(e) }
  finally { busy.value = false }
}
function retry() {
  submitted.value = false
  assessmentId.value = undefined
  assessment.value = ''
  choice.value = null
  selected.value = []
  blanks.value = []
  attempt.value = ''
  correct.value = null
  reviewDue.value = ''
  page.value = current.value = ''
}
const attempt = ref('')
const busy = ref(false)
const error = ref('')
const page = ref('')
const current = ref('')
function material(id:string) {
  return props.materials.find(m=>m.materialVersionId===id)
}
async function showSource(version:string,location:string) {
  const source = material(version)
  const key = version+location
  error.value = page.value = ''
  if (current.value===key) { current.value=''; return }
  if (!source) { error.value='来源已不可用。'; return }
  busy.value = true
  try {
    const base = source.materialId === 'catalog' ? '/ai/catalog/'+source.courseId+'/'+version
      : '/courses/'+source.courseId+'/materials/'+source.materialId+'/versions/'+version
    page.value = (await api<{text:string}>(base+'/pages/'+location.split(':')[1])).text
    current.value = key
  } catch(e) { error.value=explain(e) }
  finally { busy.value=false }
}
async function mark(body: {saved?:boolean; feedback?:string}) {
  if (busy.value) return
  busy.value=true
  error.value=''
  try {
    const c=props.card
    emit('changed', await api<Card>('/ai/jobs/'+c.jobId+'/items/'+c.id,'PUT',body))
  } catch(e) { error.value=explain(e) }
  finally { busy.value=false }
}
</script>
<template>
  <article class="surface">
    <small>{{ card.demo?'本地演示 · 示例内容':'AI 生成 · 待核对' }}{{ card.feedback==='incorrect'?' · 已标记有误，已移出练习':'' }}</small>
    <h3><span v-if="card.type && questionTypes[card.type]">【{{ questionTypes[card.type] }}】</span>{{ card.stem || card.question || '资料解读' }}</h3>
    <button v-if="archived" class="button-secondary" @click="archived=false">重做</button>
    <form v-else-if="card.type || practice" @submit.prevent="submit">
      <fieldset :disabled="submitted || busy">
        <legend>我的答案</legend>
        <template v-if="card.type==='single' || card.type==='multiple'">
          <label v-for="(option,i) in card.options" :key="option">
            <input v-if="card.type==='multiple'" type="checkbox" :value="option" v-model="selected">
            <input v-else type="radio" name="answer" :value="option" v-model="choice">
            {{ String.fromCharCode(65+i) }}. {{ option }}
          </label>
        </template>
        <template v-else-if="card.type==='trueFalse'">
          <label v-for="value in [true,false]" :key="String(value)">
            <input type="radio" name="answer" :value="value" v-model="choice">{{ value?'正确':'错误' }}
          </label>
        </template>
        <template v-else-if="card.type==='fill'">
          <label v-for="i in blankCount" :key="i">第 {{ i }} 空<input type="text" maxlength="1000" v-model="blanks[i-1]"></label>
        </template>
        <textarea v-else v-model="attempt" aria-label="我的答案" rows="2" maxlength="2000"/>
      </fieldset>
      <button v-if="!submitted" type="submit" class="button-primary" :disabled="busy || !canSubmit">提交答案</button>
      <template v-else>
        <p role="status">{{ correct===null?'已提交，请对照参考答案自评。':correct?'回答正确':'回答错误' }}</p>
        <p v-if="reviewDue">已加入错题复习 · {{ reviewTopic }} · {{ reviewDue }}</p>
        <button type="button" class="button-secondary" @click="retry">再做一次</button>
      </template>
    </form>
    <template v-if="visible">
      <p class="answer"><strong v-if="submitted">参考答案：</strong>{{ answer }}</p>
      <fieldset v-if="assessmentId" :disabled="busy">
        <legend>简答自评</legend>
        <div class="actions">
          <button v-for="value in ['掌握','部分掌握','需要复习']" :key="value" type="button"
            :aria-pressed="assessment===value" @click="assess(value)">{{ value }}</button>
        </div>
        <small v-if="assessment" role="status">已记录 · {{ assessment }}</small>
      </fieldset>
      <div class="actions">
        <button class="text-action" v-for="s in citations" :key="s.materialVersionId+':'+s.location" :disabled="busy" :aria-expanded="current===s.materialVersionId+s.location" @click="showSource(s.materialVersionId,s.location)">
          <Icon name="book" :size="16"/>{{ material(s.materialVersionId)?.name || '资料' }} · 第 {{ s.location.split(':')[1] }} {{ s.location.startsWith('slide:')?'张':'页' }}
        </button>
      </div>
      <p v-if="page" class="excerpt">{{ page }}</p>
      <div class="actions">
        <span>对你有帮助吗？</span>
        <button v-for="(name,key) in feedback" :key="key" :aria-pressed="card.feedback===key" :disabled="busy" @click="mark({feedback:key})">{{ name }}</button>
      </div>
    </template>
    <button v-if="card.stem || card.question" class="text-action" :disabled="busy || card.feedback==='incorrect'" @click="mark({saved:!card.saved})">
      <Icon :name="card.saved?'trash':'plus'" :size="16"/>{{ card.saved?'移出个人题库':'加入个人题库' }}
    </button>
    <p v-if="error" role="alert">{{ error }}</p>
  </article>
</template>
<style scoped>
article { margin-top:1rem; overflow-wrap:anywhere; }
small { color:#785210; background:#fff3ce; padding:.32rem .65rem; border-radius:1rem; }
h3 { margin:1rem 0; }
.actions { display:flex; gap:.35rem; flex-wrap:wrap; align-items:center; margin-block:.55rem; font-size:.9rem; }
.actions button { font-weight:550; color:var(--color-muted); overflow-wrap:anywhere; min-width:0; }
.actions button:hover,.actions button[aria-pressed=true] { background:var(--color-accent-wash); color:var(--color-accent); }
fieldset { display:grid; gap:.5rem; border:0; padding:0; margin:0 0 .75rem; }
fieldset label { display:flex; align-items:center; gap:.6rem; padding:.45rem; }
textarea { width:100%; margin-bottom:.6rem; }
.answer,.excerpt { white-space:pre-wrap; line-height:1.85; }
.excerpt { background:#f3f7fd; padding:1rem; max-height:18rem; overflow:auto; border-left:3px solid var(--color-accent); }
</style>
