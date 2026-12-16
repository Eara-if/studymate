<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, explain } from '../../api'
import Icon from '../../Icon.vue'

interface Course { courseId:string; title:string; personal:boolean; selected:boolean }
interface Version { materialVersionId:string; name:string; revision:number }
interface Selection { path:string; file?:File; version?:Version }
const props = defineProps<{ courses:Course[]; busy:boolean }>()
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
watch([course,picked,title,description],()=>{
  licensed.value = false
  submissionId = crypto.randomUUID()
})
watch(source, async id=>{
  versions.value = []
  error.value = ''
  if (!id) return
  try {
    const list = await api<Version[]>('/courses/'+encodeURIComponent(id)+'/materials')
    if (source.value===id) versions.value = list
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
    submissionId,courseId:course.value,title:title.value,description:description.value,
    licensed:licensed.value,paths:local.map(i=>i.path),
    versions:picked.value.flatMap(i=>i.version?[i.version.materialVersionId]:[])
  }))
  for (const item of local) form.append('files',item.file!,item.file!.name)
  emit('submit',form)
}
</script>
<template>
  <section>
    <h2><Icon name="upload"/> 分享笔记</h2>
    <p v-if="!targets.length">请先在「课程」中加入一门公共课程，再回来分享笔记。个人课程仅自己可见。</p>
    <form v-else @submit.prevent="send">
      <fieldset :disabled="busy">
        <label>分享至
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
          <label>资料标题<input v-model="title" required maxlength="100"/></label>
          <textarea v-model="description" aria-label="资料说明" placeholder="可选说明，例如适用章节和复习建议" rows="2" maxlength="600"></textarea>
          <small>文件和相对路径将提交给审核员。审核通过后，所有加入该公共课程并开启社群的人均可下载。修改或删除私人原件不会影响副本，撤回后无法再下载。</small>
          <label><input v-model="licensed" type="checkbox" required/> 我有权分享清单中的文件，同意按上述范围公开。</label>
          <button class="button-primary" :disabled="!licensed || !title.trim()">提交审核</button>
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
