<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, explain } from '../../api'
import Icon from '../../Icon.vue'
import { categories, tags, type Circle } from './circles'
import type { Card } from '../ai/types'

interface Course { courseId:string; title:string; personal:boolean; selected:boolean }
interface Version { materialVersionId:string; name:string; revision:number }
interface Selection { path:string; file?:File; version?:Version }
const props = defineProps<{ courses:Course[]; busy:boolean; circle?:Circle }>()
const category=ref('问题求助')
const labels=ref('')
const allowImport=ref(false)
const allowAI=ref(false)
const stem=ref('')
const answer=ref('')
const personalBank=ref('')
const candidates=ref<Card[]>([])
const chosen=ref<Card>()
const publicCourseId=ref('')
const cardMode=computed(()=>!!props.circle && category.value==='题库分享')
const withCard=computed(()=>cardMode.value && !!stem.value.trim())
watch(personalBank, async id=>{
  candidates.value=[]
  if(!id) return
  try {
    const data=await api<{cards:Card[]}>('/ai/study?courseId='+encodeURIComponent(id))
    if(id===personalBank.value) candidates.value=data.cards.filter(c=>c.text||c.type==='short')
  } catch(e) {error.value=explain(e)}
})
function useCard(c?:Card) {
  chosen.value=c
  stem.value=c?.stem||c?.question||''
  answer.value=c?.text||(Array.isArray(c?.answerOrPoints)?c.answerOrPoints.join('\n'):'')
  publicCourseId.value=''
}
watch(category,()=>{useCard();personalBank.value=''})
const emit = defineEmits<{ submit:[form:FormData] }>()
const targets = computed(()=>props.courses.filter(c=>!c.personal && c.selected))
const personal = computed(()=>props.courses.filter(c=>c.personal))
const course = ref(targets.value[0]?.courseId || '')
const source = ref('')
const versions = ref<Version[]>([])
const picked = ref<Selection[]>([])
const error = ref('')
const showLibrary = ref(false)
const title = ref('')
const description = ref('')
const licensed = ref(false)
const files = ref<HTMLInputElement>()
const folder = ref<HTMLInputElement>()
let submissionId = crypto.randomUUID()
watch([course,picked,title,description,category,labels,allowImport,allowAI,stem,answer,publicCourseId,chosen],()=>{
  licensed.value = false
  submissionId = crypto.randomUUID()
})
watch(source, async id=>{
  versions.value = []
  error.value = ''
  if (!id) return
  try {
    const list = await api<Version[]>('/courses/'+encodeURIComponent(id)+'/materials')
    if (source.value===id) versions.value = list.filter(v=>!('circleImport' in v))
  } catch(e) { error.value=explain(e) }
})
function add(items:Selection[]) {
  error.value = ''
  const next = [...picked.value,...items]
  if (!items.length) { error.value='没有找到 PDF 或 PPTX 文件。'; return }
  if (next.length>10) { error.value='最多选择 10 份，请分批分享。'; return }
  if (new Set(next.map(f=>f.path.toLowerCase())).size!==next.length) {
    error.value='有同名文件，请移除或重命名后再试。'
    return
  }
  if (next.reduce((sum,item)=>sum+(item.file?.size||0),0)>20*1024*1024) {
    error.value='文件总量超过 20 MB，请分批选择。'
    return
  }
  picked.value = next
  if (!title.value) title.value = items[0].path.split('/')[0].replace(/\.(pdf|pptx)$/i,'').slice(0,100)
}
function choose(event:Event) {
  const input = event.target as HTMLInputElement
  const all = Array.from(input.files||[])
  input.value=''
  const accepted = all.filter(f=>/\.(pdf|pptx)$/i.test(f.name) &&
    !(f.webkitRelativePath || f.name).split('/').some(p=>p.startsWith('.')))
  add(accepted.map(file=>({path:file.webkitRelativePath || file.name,file})))
  if (!error.value && all.length!==accepted.length) error.value='已跳过 '+(all.length-accepted.length)+' 个隐藏或不支持的文件，请核对清单。'
}
function send() {
  const local = picked.value.filter(i=>i.file)
  const form = new FormData()
  form.set('manifest',JSON.stringify({
    submissionId,...(props.circle?{circleId:props.circle.id,category:category.value,tags:tags(labels.value)}:{courseId:course.value}),
    title:title.value,description:description.value,
    ...(withCard.value?{stem:stem.value,answer:answer.value,publicCourseId:publicCourseId.value||null,
      jobId:chosen.value?.jobId,itemId:chosen.value?.id}:{}),
    allowImport:!!props.circle && !!picked.value.length && allowImport.value,
    allowAI:!!props.circle && !!picked.value.length && allowImport.value && allowAI.value,
    licensed:licensed.value,paths:local.map(i=>i.path),
    versions:picked.value.flatMap(i=>i.version?[i.version.materialVersionId]:[])
  }))
  for (const item of local) form.append('files',item.file!,item.file!.name)
  emit('submit',form)
}
</script>
<template>
  <section>
    <h2><Icon name="upload"/> {{ circle?'发布到「'+circle.name+'」':'分享笔记' }}</h2>
    <p v-if="!circle&&!targets.length">请先加入预置课，或返回「学习圈」直接发帖。</p>
    <form v-else @submit.prevent="send">
      <fieldset :disabled="busy">
        <template v-if="circle">
          <label>帖子分类<select v-model="category"><option v-for="c in categories" :key="c">{{ c }}</option></select></label>
          <label>帖子标题<input v-model.trim="title" required maxlength="100"/></label>
          <textarea v-model="description" aria-label="帖子正文" :required="!picked.length&&!withCard" placeholder="写下你的疑问、经验或资料说明…" rows="4" maxlength="600"/>
          <label>关键词标签<input v-model="labels" placeholder="例如 #计算机系统结构 #期末复习，最多 6 个"/></label>
          <template v-if="cardMode">
            <strong>贡献简答题</strong>
            <select v-model="personalBank" aria-label="从个人题库选择">
              <option value="">手动填写，或选择个人课程的题卡</option>
              <option v-for="c in personal" :value="c.courseId" :key="c.courseId">{{ c.title }}</option>
            </select>
            <small v-if="personalBank&&!candidates.length">暂无可选简答题。</small>
            <button type="button" v-for="c in candidates" :key="c.id" class="text-action" @click="useCard(c)">{{ c.stem||c.question }}</button>
            <button type="button" v-if="chosen" class="text-action" @click="useCard()">取消选择题卡</button>
            <textarea aria-label="题干" :readonly="!!chosen" v-model="stem" :required="!!answer.trim()" maxlength="2000" placeholder="题干（仅分享题库文件时可留空）"/>
            <textarea aria-label="参考答案" :readonly="!!chosen" v-model="answer" :required="withCard" maxlength="5000" placeholder="参考答案和解析"/>
            <template v-if="withCard">
              <small>请核对上方题干和答案是否包含隐私。发布后生成独立副本，删除原题或取消 AI 授权不会自动撤回，需单独撤回帖子。</small>
              <select v-model="publicCourseId" aria-label="题卡公开范围" v-if="!chosen?.demo">
                <option value="">仅限圈内分享</option>
                <option v-for="t in targets" :value="t.courseId" :key="t.courseId">同时投稿至公共题库 · {{ t.title }}</option>
              </select>
              <small v-if="publicCourseId">同时授权公开题干和答案。两位平台审核员核对通过后该预置课社群用户可见，不包含圈内正文和附件。</small>
            </template>
          </template>
        </template>
        <label v-else>分享至
          <select v-model="course" required><option v-for="c in targets" :key="c.courseId" :value="c.courseId">{{ c.title }}</option></select>
        </label>
        <div class="picker">
          <input ref="files" hidden type="file" accept=".pdf,.pptx" multiple @change="choose"/>
          <input ref="folder" hidden type="file" webkitdirectory multiple @change="choose"/>
          <button type="button" class="button-primary" @click="files?.click()"><Icon name="upload"/> 选文件</button>
          <button type="button" class="button-secondary" @click="folder?.click()"><Icon name="folder"/> 选文件夹</button>
          <button type="button" class="text-action" :aria-expanded="showLibrary" @click="showLibrary=!showLibrary"><Icon name="book"/> 我的资料</button>
          <small>PDF、PPTX · 每次最多 10 份，共 20 MB · 每人共享空间 50 MB</small>
        </div>
        <div v-if="showLibrary" class="library">
          <p v-if="!personal.length">还没有个人课程，可以直接选择本地文件。</p>
          <select v-else v-model="source" aria-label="个人课程">
            <option value="">选择个人课程</option>
            <option v-for="c in personal" :key="c.courseId" :value="c.courseId">{{ c.title }}</option>
          </select>
          <p v-if="source && !versions.length">暂无可选的资料版本。</p>
          <button v-for="v in versions" :key="v.materialVersionId" type="button" class="text-action" @click="add([{path:v.name,version:v}])">
            <Icon name="plus"/> {{ v.name }} · 第 {{ v.revision }} 版
          </button>
        </div>
        <small v-if="error" role="alert">{{ error }}</small>
        <template v-if="picked.length">
          <strong>待分享文件 · {{ picked.length }}</strong>
          <div v-for="item in picked" :key="item.path" class="file">
            <span>{{ item.path }} · {{ item.version?'第 '+item.version.revision+' 版':Math.ceil(item.file!.size/1024)+' KB' }}</span>
            <button type="button" class="text-action" @click="picked=picked.filter(i=>i!==item); error=''">移除</button>
          </div>
          <label v-if="!circle">资料标题<input v-model="title" required maxlength="100"/></label>
          <textarea v-if="!circle" v-model="description" aria-label="资料说明" placeholder="可选说明，例如适用章节和复习建议" rows="2" maxlength="600"></textarea>
          <small>文件和相对路径将提交审核。通过后{{ circle?'圈内成员':'已加入该公共课程且开启社群的用户' }}可下载。删除私人原件不会影响副本，已下载文件无法追回。</small>
          <label v-if="circle"><input type="checkbox" v-model="allowImport"/> 允许成员导入个人课程并保留副本，撤回后仍可使用</label>
          <label v-if="circle&&allowImport"><input type="checkbox" v-model="allowAI"/> 允许成员另行同意后发送资料片段给 AI</label>
        </template>
        <template v-if="picked.length || circle">
          <label><input v-model="licensed" type="checkbox" required/> 我有权分享这些内容，同意向{{ circle?'圈内成员':'同课社群成员' }}公开。</label>
          <button class="button-primary" :disabled="!licensed || !title.trim() || (withCard&&!answer.trim())">{{ picked.length||withCard?'提交审核':'发布帖子' }}</button>
        </template>
      </fieldset>
    </form>
  </section>
</template>
<style scoped>
fieldset,.library { border:0; padding:0; margin:0; min-width:0; display:grid; gap:.8rem; }
h2 svg { color:var(--color-accent); }
select,input:not([type=checkbox]):not([hidden]),textarea { display:block; width:100%; min-width:0; margin-top:.3rem; }
.picker { display:flex; gap:.7rem; align-items:center; justify-content:center; flex-wrap:wrap; background:#f2f7ff; border:1px dashed #94aff5; border-radius:16px; padding:1.3rem .6rem; }
.picker small { flex-basis:100%; text-align:center; }
small { color:var(--color-muted); line-height:1.65; }
[role=alert] { color:#a53126; }
.file { display:flex; align-items:center; justify-content:space-between; gap:.5rem; border-bottom:1px solid var(--color-rule); }
span,.library button { overflow-wrap:anywhere; min-width:0; }
button { justify-self:start; flex-shrink:0; }
input[type=checkbox] { width:1rem; height:1rem; accent-color:var(--color-accent); }
</style>
