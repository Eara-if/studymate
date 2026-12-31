<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import Icon from '../../shared/Icon.vue'
import { api, explain } from '../../shared/api'
import { tags, type Circle } from './circles'

const props = defineProps<{current?:Circle; syncing?:boolean}>()
const emit = defineEmits<{selected:[circle:Circle|undefined]}>()
const url='/community/circles'
const list=ref<Circle[]>([])
const members=ref<{id:string;nickname:string;blocked:boolean}[]>([])
const mode=ref('为你推荐')
const keyword=ref('')
const joining=ref('')
const answer=ref('')
const error=ref('')
const busy=ref(false)
const editing=ref(false)
const managing=ref(false)
const blank=()=>({name:'', intro:'', labels:'',notice:'',question:'',answers:'',gated:false})
const draft=ref(blank())
const shown=computed(()=>list.value.filter(c=>mode.value!=='我的圈子'||c.joined)
  .sort((a,b)=>mode.value==='全部圈子'&&!keyword.value?b.members-a.members:0))
async function run(action:()=>Promise<void>) {
  if(busy.value) return
  busy.value=true
  error.value=''
  try { await action() } catch(e) {error.value=explain(e)}
  finally {busy.value=false}
}
async function refresh() {
  list.value=await api<Circle[]>(url+'?q='+encodeURIComponent(keyword.value))
}
onMounted(()=>run(refresh))
watch(()=>props.current?.id,()=>{
  managing.value=editing.value=false
  error.value=joining.value=answer.value=''
  if(!props.current) run(refresh)
})
function edit() {
  const g=props.current
  draft.value=g?{name:g.name,intro:g.intro,labels:g.tags.join(' '),notice:g.notice,question:g.question,
    gated:!!g.question,answers:''}:blank()
  editing.value=true
}
defineExpose({edit})
function save() {
  run(async()=>{
    const d=draft.value
    const existing=props.current
    const {id}=await api<{id:string}>(url+(existing?'/'+existing.id:''),existing?'PUT':'POST',{
      name:d.name,intro:d.intro,tags:tags(d.labels),notice:d.notice,
      question:d.gated?d.question:'',answers:d.gated?d.answers.split(/[，,]/).map(x=>x.trim()).filter(Boolean):[]
    })
    keyword.value=''
    await refresh()
    editing.value=false
    emit('selected',list.value.find(c=>c.id===id))
  })
}
function enter(c:Circle) {
  if (c.joined) {emit('selected',c);return}
  if (c.question && joining.value!==c.id) {
    joining.value=c.id
    answer.value=error.value=''
    return
  }
  run(async()=>{
    await api(url+'/'+c.id+'/join','POST',{answer:c.question?answer.value:''})
    await refresh()
    emit('selected',list.value.find(x=>x.id===c.id))
  })
}
async function roster() {
  members.value=await api(url+'/'+props.current?.id+'/members')
  managing.value=true
}
function changeMember(id:string,blocked:boolean) {
  if (!blocked&&!confirm(id==='me'?'退出后无法再浏览圈内资料，待审帖会撤回，已发布内容保留。继续？':'移出后该成员无法重新加入，直到解除限制。确认移出？')) return
  run(async()=>{
    await api(url+'/'+props.current?.id+'/members/'+id+(blocked?'/unblock':''),blocked?'POST':'DELETE')
    if (id==='me') {
      await refresh()
      emit('selected',undefined)
    } else await roster()
  })
}
</script>
<template>
  <div class="directory">
    <div v-if="current" class="surface intro">
      <button class="text-action" @click="emit('selected',undefined)"><Icon name="back"/>返回学习圈</button>
      <h2>{{ current.name }}</h2>
      <p>{{ current.intro }}</p>
      <p v-if="current.notice" class="notice">公告 · {{ current.notice }}</p>
      <template v-if="current.owner">
        <button class="text-action" @click="edit">编辑圈子</button>
        <button class="text-action" @click="managing?managing=false:run(roster)">成员管理</button>
        <div v-if="managing">
          <p v-if="!members.length">暂无其他成员。</p>
          <div class="row" v-for="m in members" :key="m.id">
            <span>{{ m.nickname }} · {{ m.id.slice(0,6) }}</span>
            <button class="text-action" :disabled="busy" @click="changeMember(m.id,m.blocked)">{{ m.blocked?'解除限制':'移出成员' }}</button>
          </div>
        </div>
      </template>
      <button v-else class="text-action" :disabled="busy" @click="changeMember('me',false)">退出圈子</button>
    </div>
    <template v-else>
      <form class="row" @submit.prevent="run(refresh)">
        <input aria-label="搜索学习圈" type="search" v-model.trim="keyword" maxlength="80" placeholder="搜索圈名、专业或标签"/>
        <button class="button-secondary" :disabled="busy">搜索</button>
        <button type="button" class="button-primary" @click="edit"><Icon name="plus"/>创建圈子</button>
      </form>
      <nav>
        <button v-for="tab in ['为你推荐','我的圈子','全部圈子']" :aria-pressed="mode===tab" :key="tab"
          @click="mode=tab;keyword='';run(refresh)">{{ tab }}</button>
      </nav>
    </template>
    <form v-if="editing" @submit.prevent="save" class="surface editor">
      <h3>{{ current?'编辑圈子':'创建学习圈' }}</h3>
      <label>圈子名称<input v-model.trim="draft.name" required minlength="2" maxlength="48" placeholder="例如 软件工程互助圈"/></label>
      <label>圈子简介<textarea v-model.trim="draft.intro" required maxlength="300" placeholder="这里适合谁，大家可以一起做什么？"/></label>
      <label>圈子标签<input v-model="draft.labels" required placeholder="用空格分隔，例如 软件工程 数据结构"/></label>
      <small>圈名、简介和标签对社群用户可见，最多 6 个标签，每个不超过 24 字。</small>
      <label>圈内公告<input v-model="draft.notice" maxlength="300"/></label>
      <label><input type="checkbox" v-model="draft.gated"/> 回答问题后加入</label>
      <template v-if="draft.gated">
        <label>入圈问题<input required v-model.trim="draft.question" maxlength="120"/></label>
        <label>正确答案<input v-model="draft.answers" :required="!current?.question||draft.question!==current.question" placeholder="最多四个，用逗号分隔"/></label>
        <small>问题公开。答案忽略大小写。原问题不变时留空保留答案。该验证无法核实学生身份。</small>
      </template>
      <div><button class="button-primary" :disabled="busy">{{ current?'保存圈子':'确认创建' }}</button>
        <button type="button" @click="editing=false;error=''">取消</button></div>
    </form>
    <p role="alert" v-if="error">{{ error }}</p>
    <template v-if="!current && !editing">
      <p v-if="!busy&&!shown.length" class="surface">这里还没有匹配的圈子。换个关键词，或创建第一个学习圈。</p>
      <div class="cards">
        <article v-for="g in shown" :key="g.id" class="surface">
          <h3><Icon name="people"/> {{ g.name }}</h3>
          <p>{{ g.intro }}</p>
          <div class="labels"><span v-for="tag in g.tags" :key="tag">#{{ tag }}</span></div>
          <small v-if="mode==='为你推荐'&&g.matched.length">与你的课程「{{ g.matched[0] }}」相关</small>
          <small>{{ g.members }} 人 · {{ g.posts }} 篇帖子 {{ g.owner?' · 我创建的':'' }}</small>
          <label v-if="joining===g.id">{{ g.question }}<input v-model="answer" maxlength="80" placeholder="输入入圈答案" @keydown.enter="enter(g)"/></label>
          <button class="button-secondary" :disabled="busy||syncing||g.blocked" @click="enter(g)">{{ g.blocked?'加入受限':g.joined?'进入圈子':joining===g.id?'确认加入':g.question?'验证加入':'直接加入' }}</button>
        </article>
      </div>
    </template>
  </div>
</template>
<style scoped>
.directory { margin-block:1rem; overflow-wrap:anywhere; }
.row,nav { display:flex; gap:.5rem; align-items:center; flex-wrap:wrap; }
.row input,.row span { flex:1 1 11rem; }
nav { margin:1rem 0; }
nav button { color:var(--color-muted); font-size:.93rem; }
nav [aria-pressed=true] { background:#deeaff; color:#2349bd; }
.cards { display:grid; gap:1rem; grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr)); }
.labels { display:flex; gap:.5rem; flex-wrap:wrap; }
article,.editor { display:flex; flex-direction:column; gap:.65rem; }
article button { margin-top:auto; }
p { margin:.45rem 0; white-space:pre-wrap; }
article h3 svg { color:#3159d7; }
article span { color:#066758; font-size:.9rem; }
small { color:var(--color-muted); }
label input:not([type=checkbox]),textarea { width:100%; display:block; margin-top:.25rem; }
.notice { padding:.8rem; border-radius:12px; background:#fff4d6; }
.intro { background:linear-gradient(125deg,#edfaff,#f2eeff); }
</style>
