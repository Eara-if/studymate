<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import Icon from '../../shared/Icon.vue'
import { api, explain, RequestError } from '../../shared/api'
import StudyCard from './StudyCard.vue'
import { questionTypes, type Card, type Material } from './types'

interface Disclosure { provider:string; scope:string; disclosureVersion:number }
interface Consent { active:boolean; consentId:string; version:number }
interface Job { jobId:string; status:string; reason?:string; warnings:string[]; completionKind?:string }
const props = defineProps<{courseId:string; preset?:boolean}>()
defineEmits<{materials:[]}>()
const accessMode = ref<'open' | 'invited' | 'inviteOnly'>()
const disclosure=ref<Disclosure>()
const consent=ref<Consent>()
const materials=ref<Material[]>([])
const selected=ref<string[]>([])
const question=ref('')
const topic=ref('')
const generate=ref(false)
type Kind = keyof typeof questionTypes
const kinds=ref<Kind[]>(['short'])
const count=ref(1)
const promptText=computed(()=>(generate.value?topic.value:question.value).trim())
const validCount=computed(()=>Number.isInteger(count.value)&&count.value>=kinds.value.length&&count.value<=30)
const canAsk=computed(()=>selected.value.length>0 && (generate.value
  ? kinds.value.length>0 && validCount.value : !!promptText.value))
const composition=computed(()=>{
  const n=kinds.value.length
  if(!n||!validCount.value) return {}
  return Object.fromEntries(kinds.value.map((kind,i)=>[kind,Math.floor(count.value/n)+(i<count.value%n?1:0)]))
})
watch(kinds, values=>{
  if(values.length && count.value<values.length) count.value=values.length
})
const library=ref(false)
const results=ref<Card[]>([])
const bank=ref<Card[]>([])
const completed=ref<Card[]>([])
const archive=ref(false)
const doneIds=computed(()=>new Set(completed.value.map(c=>c.id)))
const untried=computed(()=>bank.value.filter(c=>!doneIds.value.has(c.id)))
const visibleBank=ref<Card[]>([])
watch([archive,bank],()=>{visibleBank.value=untried.value},{immediate:true})
function recordDone(card:Card){
  if(!doneIds.value.has(card.id)) completed.value.unshift(card)
}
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
  incompleteOutput:'模型输出超出单次长度或未完成。请减少题量或缩小范围后重试。',
  invalidCandidate:'返回内容未通过题型或引用核对，请换个知识点或减少题量。',
  providerUnavailable:'模型服务暂不可用。',providerRejected:'模型服务拒绝了本次请求，请联系维护者。',
  consentRevoked:'授权已失效。',sourcesUnavailable:'资料已删除或不可访问。',sourcesChanged:'资料已变化。'
}
const progress=computed(()=>{
  const j=job.value
  if (!j) return ''
  if (pending.value) return delayed.value?'已等待超过 15 秒，可以稍后回来查看，请勿重复提交。':'正在查找资料并整理回答…'
  if (j.status==='outcomeUnknown') return '本次调用结果未知，可能已经计费。请勿重复提交，联系维护者核对。'
  if (j.status==='succeeded') return j.completionKind==='partial'?'本次只返回部分有效结果，仅展示通过检查的内容。':''
  return reasons[j.reason||''] || '暂时无法生成可靠结果，请查看原资料。'
})
let timer:number|undefined
let active=true
let serial=0
let submission=crypto.randomUUID()
watch([generate,question,topic,selected,kinds,count],()=>{submission=crypto.randomUUID()},{deep:true})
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
  results.value=bank.value=completed.value=[]
  try {
    const [info, access] = await Promise.all([
      api<Disclosure>('/ai/consents/disclosure'),
      api<{mode:'open'|'invited'|'inviteOnly'}>('/ai/access'),
    ])
    disclosure.value=info
    accessMode.value=access.mode
    consent.value=await api<Consent>('/ai/consents').catch(e=>{
      if (e instanceof RequestError && e.status===404) return undefined
      throw e
    })
    const versions=await api<Material[]>(props.preset ? '/ai/catalog/'+props.courseId : '/courses/'+props.courseId+'/materials')
    materials.value=versions.filter(v=>v.processingStatus==='completed'&&v.allowAI!==false).map(v=>({...v,courseId:props.courseId}))
    selected.value=selected.value.filter(id=>materials.value.some(m=>m.materialVersionId===id))
    if (materials.value.length===1) selected.value=[materials.value[0].materialVersionId]
    const data=await api<{cards:Card[];completed:Card[];latestJobId?:string}>('/ai/study?courseId='+encodeURIComponent(props.courseId))
    bank.value=data.cards
    completed.value=data.completed
    visibleBank.value=untried.value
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
      results.value=bank.value=completed.value=[]
      question.value=topic.value=''
      notice.value='已撤回 AI 授权。'
    }
  } catch(e) { error.value=explain(e) }
  finally { busy.value=false }
}
async function ask() {
  if (!canAsk.value || !consent.value?.active || busy.value || pending.value) return
  stop()
  busy.value=true
  delayed.value=false
  error.value=notice.value=''
  results.value=[]
  try {
    const task=await api<Job>('/ai/jobs','POST',{
      courseId:props.courseId,materialVersionIds:selected.value,
      ...(promptText.value?{question:promptText.value}:{}),
      purpose:generate.value?'questionGeneration':'explanation',
      ...(generate.value?{questionCount:count.value,typeCounts:composition.value}:{}),
      consentId:consent.value.consentId,expectedConsentVersion:consent.value.version,submissionId:submission
    })
    job.value=task
    submission=crypto.randomUUID()
    await poll(task.jobId)
  } catch(e) { error.value=explain(e) }
  finally { busy.value=false }
}
function changed(updated:Card) {
  completed.value=completed.value.filter(c=>c.id!==updated.id || updated.feedback!=='incorrect').map(c=>c.id===updated.id?updated:c)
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
        {{ library?'返回提问':'个人题库 · '+(untried.length+completed.length) }}
      </button>
    </header>
    <p v-if="error" role="alert">{{ error }} <button class="text-action" :disabled="busy" @click="load">重新加载</button></p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <template v-if="library">
      <div class="surface">
        <h3>个人题库</h3>
        <p>先作答，再核对原文。客观题计入成绩，简答题记录自评。标记有误的题目会从统计中移除。</p>
        <div class="modes">
          <button :aria-pressed="!archive" @click="archive=false">未做 · {{ untried.length }}</button>
          <button :aria-pressed="archive" @click="archive=true">已完成 · {{ completed.length }}</button>
        </div>
        <p v-if="!bank.length && !completed.length">还没有题卡。可以在回答下方点击「加入个人题库」。</p>
      </div>
      <StudyCard v-for="item in (archive ? completed : visibleBank)" :key="item.id + (archive ? '-done' : '-new')" :card="item" :materials="materials" practice :completed="archive" @answered="recordDone" @changed="changed"/>
    </template>
    <template v-else-if="disclosure">
      <div v-if="accessMode==='inviteOnly'" class="surface invitation">
        <h3>AI 助教 · VIP 体验</h3>
        <p>使用课程资料提问、查看引用，或生成练习题。目前由项目组邀请开通，你的账号暂未获邀。</p>
        <button v-if="consent?.active" class="text-action" :disabled="busy" @click="authorize(false)">撤回已有 AI 授权</button>
      </div>
      <div v-else class="surface">
        <h3>{{ demo?'本地演示':disclosure.provider==='DeepSeek'?'DeepSeek · 资料问答':'暂未连接模型' }} <span v-if="accessMode==='invited'" class="vip">{{ consent?.active?'VIP':'VIP 体验已开通' }}</span></h3>
        <p>{{ disclosure.scope }}</p>
        <template v-if="disclosure.provider!=='unavailable'">
          <p class="muted">同意后适用于本账号。问题和结果保存于本站，仅自己可见。撤回授权或删除来源后，相关结果将不可查看。</p>
          <button v-if="!consent?.active" class="button-primary" :disabled="busy" @click="authorize(true)">同意并开启 AI 辅导</button>
          <button v-else class="text-action" :disabled="busy" @click="authorize(false)">撤回 AI 授权</button>
        </template>
        <p v-if="preset && !materials.length">请确认已加入课程，且本课有可用的预置资料。</p>
        <button v-if="!preset && (!materials.length || disclosure.provider==='unavailable')" class="button-secondary" @click="$emit('materials')">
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
              <button type="button" :aria-pressed="generate" @click="generate=true">生成练习题</button>
            </div>
            <template v-if="generate">
              <div class="options">
                <div role="group" aria-label="题型" class="kinds">
                  <label v-for="(name,key) in questionTypes" :key="key">
                    <input type="checkbox" v-model="kinds" :value="key"/> {{ name }}
                  </label>
                </div>
                <label>题目总数 <input type="number" v-model.number="count" :min="Math.max(1,kinds.length)" max="30" required/></label>
                <p v-if="!kinds.length" role="status">请至少选择一种题型。</p>
                <p v-else-if="!validCount" role="status">请输入 {{ kinds.length }} 至 30 之间的整数，每种题型至少一道。</p>
                <p v-else class="muted">{{ kinds.map(k=>questionTypes[k]+' × '+composition[k]).join('　') }}</p>
                <small v-if="demo">演示模式只提供一道简答题样例。</small>
                <small v-else-if="count>5">单次输出有限，题量较大时可能无法生成完整题组。</small>
              </div>
              <label for="ai-topic">指定知识点（选填）</label>
              <textarea id="ai-topic" v-model="topic" rows="2" maxlength="800" placeholder="留空即可根据所选资料自动出题"/>
            </template>
            <textarea v-else v-model="question" required rows="3" maxlength="800" aria-label="你的问题" placeholder="结合选中的资料，你想弄懂什么？"/>
            <p v-if="!selected.length" role="status">请先勾选至少一份资料。</p>
            <footer><span>{{ generate?topic.length:question.length }} / 800</span>
              <button class="button-primary" :disabled="!canAsk">{{ generate?'开始生成':'提交问题' }} <Icon name="go"/></button>
            </footer>
          </fieldset>
        </form>
        <p role="status" v-if="progress">{{ progress }}</p>
        <p v-for="warning in job?.warnings" :key="warning" class="muted">{{ formatWarning(warning) }}</p>
      </div>
      <p v-if="results[0]?.stem" role="status">本次生成 {{ results.length }} 道练习题，请对照原文核对答案。</p>
      <StudyCard v-for="item in results" :key="item.id" :card="item" :materials="materials" :practice="false" :completed="doneIds.has(item.id)" @answered="recordDone" @changed="changed"/>
    </template>
  </section>
</template>

<style scoped>
.invitation { background:linear-gradient(115deg,#fff9ec,#fff 75%); border-inline-start:4px solid #b58a38; }
.vip { display:inline-block; vertical-align:middle; padding:.15rem .6rem; border-radius:1rem; background:#fff1ca; color:#704b13; font-size:.8rem; }
.tutor { max-width:50rem; margin:auto; overflow-wrap:anywhere; }
header, footer, .modes { display:flex; align-items:center; flex-wrap:wrap; gap:.5rem; justify-content:space-between; }
header { background:linear-gradient(110deg,#cdf6ed,#e3eaff 70%,#efe4fe); padding:1.25rem; border-radius:18px; margin-bottom:1rem; }
.muted,footer span { color:var(--color-muted); font-size:.9rem; }
fieldset { border:0; border-top:1px solid var(--color-rule); padding:1rem 0 0; margin:1rem 0 0; }
legend { font-weight:650; padding-right:.6rem; }
label { display:block; margin:.4rem 0; }
.modes { justify-content:flex-start; margin:1rem 0 .6rem; }
.options { background:#f5f8fe; padding:.8rem 1rem; border-radius:14px; margin-bottom:1rem; }
.kinds { display:flex; flex-wrap:wrap; column-gap:1rem; }
.options input[type=number] { width:5.5rem; margin-left:.4rem; }
.options p { margin:.4rem 0; }
[aria-pressed=true] { background:#e8efff; color:var(--color-accent); }
textarea { width:100%; resize:vertical; margin-bottom:.6rem; }
</style>
