<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import Icon from '../../Icon.vue'
import { api, explain, RequestError } from '../../api'
import StudyCard from './StudyCard.vue'
import type { Card, Material } from './types'

interface Disclosure { provider:string; scope:string; disclosureVersion:number }
interface Consent { active:boolean; consentId:string; version:number }
interface Job { jobId:string; status:string; reason?:string; warnings:string[]; completionKind?:string }
const props = defineProps<{courseId:string}>()
defineEmits<{materials:[]}>()
const disclosure=ref<Disclosure>()
const consent=ref<Consent>()
const materials=ref<Material[]>([])
const selected=ref<string[]>([])
const question=ref('')
const generate=ref(false)
const library=ref(false)
const results=ref<Card[]>([])
const bank=ref<Card[]>([])
const job=ref<Job>()
const busy=ref(false)
const error=ref('')
const notice=ref('')
const delayed=ref(false)
const pending=computed(()=>['queued','running','validating'].includes(job.value?.status || ''))
const demo=computed(()=>disclosure.value?.provider==='localDemo')
function formatWarning(warning:string) {
  for (const m of materials.value) warning=warning.replaceAll(m.materialVersionId,m.name)
  return warning
}
const reasons:Record<string,string>={
  insufficientSources:'资料里没有可读取的文字。',insufficientEvidence:'资料不足或有冲突，无法可靠回答。',
  inputLimit:'输入过长，请缩短问题。',budgetLimit:'本月预算已用完。',dailyExplanationLimit:'今日解释次数已用完。',
  providerUnavailable:'模型服务暂不可用。',providerRejected:'模型服务拒绝了本次请求，请联系维护者。',
  consentRevoked:'授权已失效。',sourcesUnavailable:'资料已删除或不可访问。',sourcesChanged:'资料已变化。'
}
const progress=computed(()=>{
  const j=job.value
  if (!j) return ''
  if (pending.value) return delayed.value?'已等待超过 15 秒，可以稍后回来查看，请勿重复提交。':'正在查找资料并整理回答…'
  if (j.status==='outcomeUnknown') return '本次调用结果未知，可能已经计费。请勿重复提交，联系维护者核对。'
  if (j.status==='succeeded') return j.completionKind==='partial'?'部分结果未通过检查，仅展示可用内容。':''
  return reasons[j.reason||''] || '暂时无法生成可靠结果，请查看原资料。'
})
let timer:number|undefined
let active=true
let serial=0
let submission=crypto.randomUUID()
watch([generate,question,selected],()=>{submission=crypto.randomUUID()},{deep:true})
function stop() {
  serial++
  clearTimeout(timer)
}
onUnmounted(()=>{ active=false; stop() })
async function poll(id:string,started=Date.now(),token=serial) {
  const valid=()=>active && token===serial
  try {
    const value=await api<Job>('/ai/jobs/'+id)
    if (!valid()) return
    job.value=value
    if (pending.value) {
      delayed.value=Date.now()-started>=15000
      if (Date.now()-started>90000) {
        error.value='任务仍未结束，已暂停自动查询。重新加载可查看进展。'
      } else timer=window.setTimeout(()=>poll(id,started,token),delayed.value?5000:1300)
    } else if (value.status==='succeeded') {
      const items=await api<Card[]>('/ai/jobs/'+id+'/study')
      if (valid()) results.value=items
    }
  } catch(e) { if(valid()) error.value=explain(e) }
}
async function load() {
  stop()
  busy.value=true
  error.value=notice.value=''
  job.value=undefined
  results.value=bank.value=[]
  try {
    disclosure.value=await api<Disclosure>('/ai/consents/disclosure')
    consent.value=await api<Consent>('/ai/consents').catch(e=>{
      if (e instanceof RequestError && e.status===404) return undefined
      throw e
    })
    const versions=await api<Material[]>('/courses/'+props.courseId+'/materials')
    materials.value=versions.filter(v=>v.processingStatus==='completed'&&v.allowAI!==false).map(v=>({...v,courseId:props.courseId}))
    selected.value=selected.value.filter(id=>materials.value.some(m=>m.materialVersionId===id))
    if (materials.value.length===1) selected.value=[materials.value[0].materialVersionId]
    const data=await api<{cards:Card[];latestJobId?:string}>('/ai/study?courseId='+encodeURIComponent(props.courseId))
    bank.value=data.cards
    if (data.latestJobId && consent.value?.active) await poll(data.latestJobId)
  } catch(e) { error.value=explain(e) }
  finally { busy.value=false }
}
onMounted(load)
async function authorize(allow:boolean) {
  if (!allow && !confirm('撤回后将停止新调用，旧回答和对应个人题卡将不可再查看。已发送的请求无法撤回。确认继续？')) return
  stop()
  busy.value=true
  error.value=notice.value=''
  try {
    consent.value=await api<Consent>('/ai/consents',allow?'POST':'DELETE',
      allow?{accepted:true,disclosureVersion:disclosure.value?.disclosureVersion}:undefined)
    submission=crypto.randomUUID()
    if (!allow) {
      job.value=undefined
      results.value=bank.value=[]
      question.value=''
      notice.value='已撤回 AI 授权。'
    }
  } catch(e) { error.value=explain(e) }
  finally { busy.value=false }
}
async function ask() {
  if (!consent.value?.active || busy.value || pending.value) return
  stop()
  busy.value=true
  delayed.value=false
  error.value=notice.value=''
  results.value=[]
  try {
    const task=await api<Job>('/ai/jobs','POST',{
      courseId:props.courseId,materialVersionIds:selected.value,question:question.value.trim(),
      purpose:generate.value?'questionGeneration':'explanation',
      ...(generate.value?{questionCount:1,typeCounts:{short:1}}:{}),
      consentId:consent.value.consentId,expectedConsentVersion:consent.value.version,submissionId:submission
    })
    job.value=task
    submission=crypto.randomUUID()
    await poll(task.jobId)
  } catch(e) { error.value=explain(e) }
  finally { busy.value=false }
}
function changed(updated:Card) {
  const existed=bank.value.some(i=>i.id===updated.id)
  results.value=results.value.map(i=>i.id===updated.id?updated:i)
  bank.value=bank.value.filter(i=>i.id!==updated.id)
  if(updated.saved) bank.value.unshift(updated)
  notice.value=updated.feedback==='incorrect'?'已标记有误，暂停用于练习。':
    existed===updated.saved?'已记录评价。':updated.saved?'已加入个人题库。':'已移出个人题库。'
}
</script>

<template>
  <section class="tutor" aria-labelledby="ai-title">
    <header>
      <h2 id="ai-title" tabindex="-1"><Icon name="book"/> AI 辅导</h2>
      <button :class="library?'button-primary':'button-secondary'" @click="library=!library;notice=''">
        {{ library?'返回提问':'个人题库 · '+bank.length }}
      </button>
    </header>
    <p v-if="error" role="alert">{{ error }} <button class="text-action" :disabled="busy" @click="load">重新加载</button></p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <template v-if="library">
      <div class="surface">
        <h3>个人题库</h3>
        <p>本课程的私人参考练习。先作答，再核对原文，不计入成绩和周报。</p>
        <p v-if="!bank.length">还没有题卡。可以在回答下方点击「加入个人题库」。</p>
      </div>
      <StudyCard v-for="item in bank" :key="item.id" :card="item" :materials="materials" practice @changed="changed"/>
    </template>
    <template v-else-if="disclosure">
      <div class="surface">
        <h3>{{ demo?'本地演示':disclosure.provider==='DeepSeek'?'DeepSeek · 资料问答':'暂未连接模型' }}</h3>
        <p>{{ disclosure.scope }}</p>
        <template v-if="disclosure.provider!=='unavailable'">
          <p class="muted">同意后适用于本账号。问题和结果保存于本站，仅自己可见。撤回授权或删除来源后，相关结果将不可查看。</p>
          <button v-if="!consent?.active" class="button-primary" :disabled="busy" @click="authorize(true)">同意并开启 AI 辅导</button>
          <button v-else class="text-action" :disabled="busy" @click="authorize(false)">撤回 AI 授权</button>
        </template>
        <button v-if="!materials.length || disclosure.provider==='unavailable'" class="button-secondary" @click="$emit('materials')">
          {{ materials.length?'查看课程资料':'上传可解析的 PDF 或 PPTX' }}
        </button>
        <form v-if="materials.length && consent?.active" @submit.prevent="ask">
          <fieldset :disabled="busy || pending">
            <legend>选择本次使用的资料</legend>
            <label v-for="m in materials" :key="m.materialVersionId">
              <input type="checkbox" v-model="selected" :value="m.materialVersionId" :disabled="selected.length>=20 && !selected.includes(m.materialVersionId)"/>
              {{ m.name }} · 第 {{ m.revision }} 版
            </label>
            <div class="modes">
              <button type="button" :aria-pressed="!generate" @click="generate=false">解答疑问</button>
              <button type="button" :aria-pressed="generate" @click="generate=true">生成简答题</button>
            </div>
            <textarea v-model="question" rows="3" maxlength="800" aria-label="问题或知识点" :placeholder="generate?'想练习哪个知识点？':'结合选中的资料，你想弄懂什么？'"/>
            <footer><span>{{ question.length }} / 800</span>
              <button class="button-primary" :disabled="!selected.length || !question.trim()">{{ generate?'生成一道题':'提交问题' }} <Icon name="go"/></button>
            </footer>
          </fieldset>
        </form>
        <p role="status" v-if="progress">{{ progress }}</p>
        <p v-for="warning in job?.warnings" :key="warning" class="muted">{{ formatWarning(warning) }}</p>
      </div>
      <StudyCard v-for="item in results" :key="item.id" :card="item" :materials="materials" :practice="false" @changed="changed"/>
    </template>
  </section>
</template>

<style scoped>
.tutor { max-width:50rem; margin:auto; overflow-wrap:anywhere; }
header, footer, .modes { display:flex; align-items:center; flex-wrap:wrap; gap:.5rem; justify-content:space-between; }
header { background:linear-gradient(110deg,#cdf6ed,#e3eaff 70%,#efe4fe); padding:1.25rem; border-radius:18px; margin-bottom:1rem; }
.muted,footer span { color:var(--color-muted); font-size:.9rem; }
fieldset { border:0; border-top:1px solid var(--color-rule); padding:1rem 0 0; margin:1rem 0 0; }
legend { font-weight:650; padding-right:.6rem; }
label { display:block; margin:.4rem 0; }
.modes { justify-content:flex-start; margin:1rem 0 .6rem; }
[aria-pressed=true] { background:#e8efff; color:var(--color-accent); }
textarea { width:100%; resize:vertical; margin-bottom:.6rem; }
</style>
