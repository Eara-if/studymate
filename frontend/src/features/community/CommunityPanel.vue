<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import Icon from '../../Icon.vue'
import { api, explain } from '../../api'
import ShareFiles from './ShareFiles.vue'
import CircleDirectory from './CircleDirectory.vue'
import ReferenceBank from './ReferenceBank.vue'
import { categories, type Circle } from './circles'

defineEmits<{ catalog: [] }>()

interface Post {
  id:string; parentId:string|null; status:'submitted'|'published'|'rejected'|'withdrawn'
  text:string; own:boolean; nickname:string
  title:string|null; courseId:string|null; course:string|null; reason:string|null
  files:{id:string;path:string;size:number}[]
  reports:string[];disputed:boolean
  circleId?:string; details?:{category:string;tags:string[];allowImport?:boolean;allowAI?:boolean;
    card?:{origin:string;stem:string;answer:string;publicCourseId?:string}}
}
interface Settings { nickname:string; share:boolean; comment:boolean; ranking:boolean }
interface Dashboard extends Settings { enabled:boolean; posts:Post[]; points:number; canReview:boolean }
interface Course { courseId:string; title:string; personal:boolean; selected:boolean }
const defaults = () => ({nickname:'',share:false,comment:false,ranking:false})
const settings = ref<Settings>(defaults())
const preferences = ref<HTMLDialogElement>()
const directory = ref<InstanceType<typeof CircleDirectory>>()
const nextAction = ref<'browse'|'create'|'publish'|'comment'>('browse')
const data = ref<Dashboard>()
const courses = ref<Course[]>([])
const destination=ref('')
const newTitle=ref('')
async function importFile(file:string) {
  if(!circle.value || busy.value || !destination.value) return
  if(!confirm('将这份文件复制到个人课程并解析。不会自动调用 AI，确认导入？')) return
  busy.value=true
  notice.value=error.value=''
  try {
    if(destination.value==='new') {
      const c=await api<Course>('/courses','POST',{title:newTitle.value.trim()})
      destination.value=c.courseId
      courses.value.push(c)
      newTitle.value=''
    }
    const info=await api<{processingStatus:string}>('/community/circles/'+circle.value.id+'/files/'+file+'/import','POST',{courseId:destination.value})
    notice.value=info.processingStatus==='completed'?'已保存到个人课程，可在课程资料中查看。':'已导入，未能提取文字，请查看原文件。'
  } catch(e) { error.value=explain(e) }
  finally { busy.value=false }
}
const queue = ref<Post[]>([])
const reasons = ref<Record<string,string>>({})
const filter = ref('')
const reviewing = ref(false)
const legacy=ref(false)
const bank=ref(false)
const mine=ref<{id:string;title:string;reason:string;status:Post['status']}[]>([])
const circle=ref<Circle>()
const composing=ref(false)
const category=ref('')
const query=ref('')
const circleRows=ref<Post[]>([])
const rows=computed(()=>circle.value?circleRows.value:data.value?.posts || [])
function choose(group?:Circle,old=false,review=false,questions=false) {
  if (busy.value) return
  circle.value=group
  bank.value=questions
  legacy.value=old
  reviewing.value=review
  composing.value=false
  filter.value=query.value=category.value=''
  circleRows.value=[]
  queue.value=[]
  replies.value={}
  update()
}
const revision = ref(0)
const replies = ref<Record<string,string>>({})
const ids = new Map<string,string>()
const busy = ref(false)
const error = ref('')
const notice = ref('')
const confirming = ref(false)
const posts = computed(() => reviewing.value ? queue.value : rows.value.filter(p =>
  !p.parentId && (!filter.value || (filter.value==='mine' ? p.own : p.courseId===filter.value))) ?? [])
const names = {submitted:'等待审核',published:'已公开',rejected:'审核未通过',withdrawn:'已撤回'}
async function refresh() {
  const d = await api<Dashboard>('/community')
  if (!d.enabled) { circle.value=undefined; composing.value=false }
  const g=circle.value
  mine.value=d.enabled&&!g?await api('/community/my-circle-posts'):[]
  if (!d.canReview && !g?.owner) reviewing.value = false
  circleRows.value=[]
  queue.value=[]
  if (d.canReview || g?.owner) queue.value=await api<Post[]>('/community/reviews'+(g?'?circleId='+g.id:''))
  if (g&&!reviewing.value) {
    const search=new URLSearchParams({q:query.value,category:category.value})
    circleRows.value=await api<Post[]>('/community/circles/'+g.id+'/posts?'+search)
  }
  courses.value = d.enabled ? await api<Course[]>('/courses') : []
  data.value = d
}
async function update(path='', method='GET', body?:unknown, message='') {
  if (busy.value) return false
  error.value = notice.value = ''
  busy.value = true
  try {
    if (method !== 'GET') await api('/community'+path,method,body)
    await refresh()
    notice.value = message
    return true
  } catch(e) { error.value = explain(e); return false }
  finally { busy.value = false }
}
onMounted(() => update())
function openSettings(action:typeof nextAction.value='browse') {
  const d=data.value
  if (!d || busy.value) return
  nextAction.value=action
  settings.value=d.enabled ? {nickname:d.nickname,share:d.share,comment:d.comment,ranking:d.ranking} : defaults()
  confirming.value=false
  error.value=''
  preferences.value?.showModal()
}
async function save() {
  if (!settings.value.nickname.trim()) return
  if (!await update('/preferences','PUT',settings.value,'授权设置已保存。')) return
  preferences.value?.close()
  await nextTick()
  if (nextAction.value==='create') directory.value?.edit()
  if (circle.value) composing.value=!!data.value?.share && (composing.value || nextAction.value==='publish')
}
async function share(form:FormData) {
  if(circle.value){
    filter.value=query.value=category.value=''
    if(await update('/resources','POST',form,'已提交。带附件或题卡的内容需审核后展示。')) composing.value=false
    return
  }
  if (await update('/resources','POST',form,'已提交审核，可在「我的分享」中查看进度。')) {
    revision.value++
    filter.value = 'mine'
  }
}
function decide(post:Post,decision:string) {
  const reason = reasons.value[post.id]?.trim() || ''
  if (['reject','withdraw'].includes(decision) && !reason) {
    error.value = '请填写驳回或下架原因。'
    return
  }
  if (!confirm('确认提交本次审核结果？')) return
  update('/reviews/'+post.id,'POST',{decision,reason},'审核结果已保存。')
}
async function submit(parentId:string) {
  const body = replies.value[parentId]?.trim()
  if (!body) { error.value = '内容不能为空。'; return }
  const key = JSON.stringify([parentId,body])
  if (!ids.has(key)) ids.set(key,crypto.randomUUID())
  if (await update('/posts','POST',{text:body,parentId,submissionId:ids.get(key)},'评论已发布。')) {
    ids.delete(key)
    replies.value[parentId] = ''
  }
}
function confirmRemoval(id:string) {
  if(confirm('确认撤回？该帖对应的题卡也会移出公共题库。')) update('/posts/'+id,'DELETE',undefined,'已撤回。')
}
function act(post:Post) {
  if(!post.own&&post.details?.card) {
    const reason=prompt('请描述题目或答案的问题，提交后将暂时隐藏题目并交由审核员复核。')?.trim()
    if(reason) update('/posts/'+post.id+'/report','POST',{reason:reason.slice(0,300)},'已提交纠错。')
    return
  }
  if (!confirm(post.own ? '确认撤回？公开分享的贡献将同时冲正。' : '举报后将为你隐藏这条内容，确认继续？')) return
  update('/posts/'+post.id+(post.own?'':'/report'),post.own?'DELETE':'POST',undefined,post.own?'已撤回。':'已举报并隐藏。')
}
async function leave(keep:boolean) {
  if (await update('?keep='+keep,'DELETE',undefined,'已退出，全部授权已关闭。')) {
    preferences.value?.close()
    bank.value=legacy.value=reviewing.value=false
    confirming.value = false
    filter.value = ''
    replies.value = {}
    ids.clear()
  }
}
</script>

<template>
  <div class="community">
    <header class="community-head">
      <h1><Icon name="people" :size="30"/> 学习社群</h1>
      <button v-if="data?.enabled" class="text-action" :disabled="busy" @click="openSettings()"><Icon name="pencil" :size="16"/>社群设置</button>
    </header>
    <p>找同伴、问问题、分享笔记。加入学习圈无需选课，私人资料不会自动公开。</p>
    <p v-if="error" role="alert">{{ error }} <button class="text-action" @click="update()">重新加载</button></p>
    <p v-if="busy||notice" role="status">{{ busy ? '正在同步…' : notice }}</p>
    <template v-if="data">
      <nav aria-label="社群视图">
        <button :disabled="busy" :class="!legacy&&!reviewing&&!bank?'button-primary':'button-secondary'" @click="choose()">学习圈</button>
        <button :disabled="busy" :class="bank?'button-primary':'button-secondary'" @click="choose(undefined,false,false,true)">公共题库</button>
        <button :disabled="busy" :class="legacy?'button-primary':'button-secondary'" @click="choose(undefined,true)">课程共享</button>
        <button v-if="data.canReview" :disabled="busy" :class="reviewing&&!circle?'button-primary':'button-secondary'" @click="choose(undefined,false,true)"><Icon name="review"/> 审核中心{{ circle?'':' · '+queue.length }}</button>
      </nav>
      <section v-if="bank" class="surface">
        <h2><Icon name="book"/> 考研练习题库</h2>
        <p>在「数据结构」和「大学物理」的课程练习中，可按年份选做 408 和高校物理考点改编题，提交后查看解析。无需开启社群。</p>
        <button class="button-secondary" @click="$emit('catalog')">前往课程列表 <Icon name="go"/></button>
      </section>
      <section v-if="!data.enabled&&!reviewing" class="welcome surface">
        <template v-if="bank">
          <h2><Icon name="book"/> 公共参考题库</h2>
          <p>查找已选预置课的题目，先作答，再查看经两位审核员核对的参考答案。自测不计入成绩。</p>
        </template>
        <template v-else-if="legacy">
          <h2><Icon name="folder"/> 课程共享</h2>
          <p>查看同一预置课的共享笔记，下载资料或提交自己的 PDF 和 PPTX。</p>
        </template>
        <template v-else>
          <h2><Icon name="people"/> 找到一起学习的人</h2>
          <p>按专业或课程搜索学习圈，加入后就能查看讨论和资料。也可以自己建圈，邀请同学一起交流。</p>
        </template>
        <small>社群尚未开启。设置公开昵称后即可继续，发帖和评论权限可稍后开启。</small>
        <div class="start-actions">
          <button class="button-primary" :disabled="busy" @click="openSettings()">{{ bank?'查看题库':legacy?'浏览共享笔记':'浏览学习圈' }}<Icon name="go"/></button>
          <button v-if="!bank&&!legacy" class="button-secondary" :disabled="busy" @click="openSettings('create')"><Icon name="plus"/>创建圈子</button>
        </div>
      </section>
      <ReferenceBank v-if="data.enabled&&bank" @updated="update()"/>
      <CircleDirectory v-if="data.enabled&&!bank&&!legacy&&(!reviewing||circle)" ref="directory" :current="circle" :syncing="busy" @selected="choose"/>
      <nav v-if="circle">
        <button v-if="!reviewing" class="button-primary" :disabled="busy" @click="data.share ? composing=!composing : openSettings('publish')"><Icon name="plus"/>{{ composing?'取消发帖':'发帖子' }}</button>
        <button v-if="circle.owner" :disabled="busy" class="button-secondary" @click="choose(circle,false,!reviewing)">{{ reviewing?'返回帖子':'圈内审核 · '+queue.length }}</button>
      </nav>
      <dialog ref="preferences" aria-labelledby="settings-title" @cancel="busy && $event.preventDefault()">
        <div class="dialog-head">
          <h2 id="settings-title">{{ data.enabled?'社群设置':'开启学习社群' }}</h2>
          <button class="text-action" aria-label="关闭设置" :disabled="busy" @click="preferences?.close()"><Icon name="close"/></button>
        </div>
        <small v-if="data.enabled">我的贡献 {{ data.points }}</small>
        <p v-if="nextAction==='create'">先设置你的公开昵称。开启后再填写圈子名称、简介和标签。</p>
        <p v-else-if="nextAction==='publish'">请勾选「允许发帖和分享笔记」并保存，才能发布内容。</p>
        <p v-else-if="nextAction==='comment'">请勾选「允许发表评论」并保存，再回到帖子下评论。</p>
        <p v-else-if="!data.enabled">公开昵称会显示在成员列表、帖子和评论中。只想浏览可以不勾选下方权限。</p>
        <p v-if="error" role="alert">{{ error }}</p>
        <form v-if="!confirming" @submit.prevent="save">
          <label>公开昵称 <input v-model.trim="settings.nickname" autofocus :disabled="busy" placeholder="你在社群中的名字" required maxlength="30" /></label>
          <label><input v-model="settings.share" type="checkbox" /> 允许发帖和分享笔记</label>
          <label><input v-model="settings.comment" type="checkbox" /> 允许发表评论</label>
          <label><input v-model="settings.ranking" type="checkbox" /> 允许参加周榜（尚未开放排名）</label>
          <small v-if="data.enabled">关闭分享时待审内容自动撤回，已公开内容可单独撤回。</small>
          <button class="button-primary" :disabled="busy||!settings.nickname.trim()">{{ data.enabled ? '保存设置' : nextAction==='create'?'开启社群，继续建圈':'开启社群' }}</button>
          <button v-if="data.enabled" type="button" class="text-action" :disabled="busy" @click="confirming=true">退出社群</button>
        </form>
        <fieldset v-if="confirming" :disabled="busy">
          <legend>退出会关闭授权、退出加入的圈子、暂停自己创建的圈子并撤回待审内容。如何处理已发布记录？</legend>
          <button class="button-secondary" @click="leave(false)">撤回全部并退出</button>
          <button class="text-action" @click="leave(true)">保留公开内容并退出</button>
          <button class="text-action" @click="confirming=false">取消</button>
        </fieldset>
      </dialog>
      <button v-if="data.enabled&&legacy&&!data.share" class="text-action" :disabled="busy" @click="openSettings('publish')">开启分享权限</button>
      <details v-if="!bank&&!reviewing&&!circle&&mine.length" class="surface">
        <summary>管理我的圈内发布 · {{ mine.length }}</summary>
        <p v-for="m in mine" :key="m.id">{{ m.title }} · {{ names[m.status] }} {{ m.reason }}
          <button class="text-action" :disabled="busy" @click="confirmRemoval(m.id)">撤回</button>
        </p>
      </details>
      <ShareFiles v-if="data.enabled && data.share && (legacy||composing)" :circle="circle" :key="revision" :courses="courses" :busy="busy" @submit="share"/>
      <template v-if="(data.enabled && (legacy || circle)) || reviewing">
        <section>
          <h2><Icon name="book"/> {{ reviewing?'待审核与举报':circle?'圈内帖子':'共享笔记' }}</h2>
          <form v-if="circle&&!reviewing" @submit.prevent="update()">
            <input v-model="query" type="search" maxlength="80" aria-label="圈内搜索" placeholder="搜标题、正文或标签"/>
            <select aria-label="筛选分类" v-model="category" @change="update()">
              <option value="">全部分类</option><option v-for="c in categories" :key="c">{{ c }}</option>
            </select>
            <button class="button-secondary" :disabled="busy">搜索帖子</button>
          </form>
          <select v-if="legacy" v-model="filter" aria-label="筛选共享笔记">
            <option value="">全部可见</option>
            <option value="mine">我的分享</option>
            <option v-for="c in courses.filter(c=>c.selected && !c.personal)" :key="c.courseId" :value="c.courseId">{{ c.title }}</option>
          </select>
          <button class="text-action" :disabled="busy" @click="update()">刷新列表</button>
          <p v-if="!posts.length">{{ reviewing?'暂时没有待处理内容。':'这里还没有笔记。' }}</p>
          <article v-for="post in posts" :key="post.id">
            <small>{{ post.details?.category || post.course || (post.circleId?'圈内评论':'全站社群') }} · {{ post.nickname }} · {{ reviewing && post.status==='published'?'收到举报':names[post.status] }}</small>
            <h3>{{ post.title || (post.parentId?'评论':'文字笔记') }}</h3>
            <button v-for="t in post.details?.tags" :key="t" class="text-action" :disabled="reviewing||busy" @click="query=t;category='';update()">#{{ t }}</button>
            <p v-if="post.text">{{ post.text }}</p>
            <div v-if="post.details?.card" class="question">
              <small>{{ post.details.card.origin }} · 圈内参考题 · 不计成绩</small>
              <p v-if="post.disputed&&!reviewing">纠错核查中，暂停练习。</p>
              <template v-else>
                <p>{{ post.details.card.stem }}</p>
                <textarea v-if="!reviewing" rows="2" placeholder="尝试作答，草稿不保存" maxlength="2000"/>
                <details :open="reviewing"><summary>查看参考答案</summary><p>{{ post.details.card.answer }}</p></details>
              </template>
            </div>
            <p v-for="(r,i) in post.reports" :key="i">举报反馈 · {{ r }}</p>
            <p v-if="post.reason">审核反馈 · {{ post.reason }}</p>
            <div v-for="f in post.files" :key="f.id">
            <a :href="'/api/community/files/'+f.id" download>
              <Icon name="down"/><span>{{ f.path }}</span><small>{{ Math.ceil(f.size/1024) }} KB</small>
            </a>
            <details v-if="circle&&!reviewing&&post.status==='published'&&post.details?.allowImport">
              <summary class="text-action">保存到我的课程</summary>
              <small>独立副本 · {{ post.details.allowAI?'允许另行授权 AI 使用':'仅供个人阅读，不可用于 AI' }} · 不可直接转发</small>
              <form @submit.prevent="importFile(f.id)">
                <select v-model="destination" aria-label="导入到个人课程" required>
                  <option value="">请选择</option>
                  <option v-for="c in courses.filter(c=>c.personal)" :key="c.courseId" :value="c.courseId">{{ c.title }}</option>
                  <option value="new">新建个人课程</option>
                </select>
                <input v-if="destination==='new'" v-model="newTitle" required maxlength="100" placeholder="新课程名称"/>
                <button class="button-secondary" :disabled="busy">确认导入</button>
              </form>
            </details>
            </div>
            <template v-if="reviewing">
              <p v-if="post.own">自己的内容需由另一位审核员处理。</p>
              <div v-else>
                <input v-model="reasons[post.id]" aria-label="审核原因" maxlength="300" placeholder="驳回或下架时请填写原因"/>
                <button class="button-primary" :disabled="busy" @click="decide(post,post.status==='submitted'?'approve':'dismiss')">{{ post.status==='submitted'?'通过并发布':'保留内容' }}</button>
                <button class="button-secondary" :disabled="busy" @click="decide(post,post.status==='submitted'?'reject':'withdraw')">{{ post.status==='submitted'?'驳回':'下架' }}</button>
              </div>
            </template>
            <button v-else-if="post.status!=='withdrawn'" class="text-action" :disabled="busy" @click="act(post)">{{ post.own ? '撤回分享' : post.details?.card?'纠错或举报':'举报并隐藏' }}</button>
            <template v-if="!reviewing && post.status==='published'">
              <div v-for="reply in rows.filter(p=>p.parentId===post.id)" :key="reply.id" class="reply">
                {{ reply.nickname }} · {{ reply.text }}
                <button class="text-action" :disabled="busy" @click="act(reply)">{{ reply.own ? '删除评论' : '举报并隐藏' }}</button>
              </div>
              <form v-if="data.comment" @submit.prevent="submit(post.id)">
                <input v-model="replies[post.id]" required maxlength="600" aria-label="评论内容" placeholder="围绕这份笔记交流" />
                <button class="button-secondary" :disabled="busy">发表评论</button>
              </form>
              <button v-else class="text-action" :disabled="busy" @click="openSettings('comment')">开启评论权限</button>
            </template>
          </article>
        </section>
      </template>
      <ReferenceBank v-if="reviewing&&!circle&&data.canReview" review @updated="update()"/>
    </template>
  </div>
</template>

<style scoped>
.community { max-width: 44rem; margin-inline: auto; }
.question { padding:1rem; border-radius:12px; background:#f2f7ff; }
.question textarea { width:100%; }
summary { color:var(--color-accent); }
.community > details { margin-top:1rem; overflow-wrap:anywhere; }
article { overflow-wrap:anywhere; margin-top:1rem; }
article input { width:100%; margin-block:.7rem; }
article a { display:flex; gap:.6rem; align-items:center; padding:.75rem; margin-block:.6rem; border-radius:12px; background:#edf4ff; color:#244bc4; text-decoration:none; }
article a span { flex:1; min-width:0; }
article a:hover { text-decoration:underline; }
article small { color:var(--color-muted); }
article h3 { margin-block:.45rem; }
nav { display:flex; flex-wrap:wrap; gap:.5rem; }
.community-head, .dialog-head { display:flex; align-items:center; justify-content:space-between; gap:.5rem; flex-wrap:wrap; }
.community-head { padding:1.25rem clamp(.8rem,3vw,1.7rem); border-radius:20px; background:linear-gradient(115deg,#d1f6ed,#e0eaff 65%,#f1e6ff); color:#284779; }
.community-head button { background:#ffffffba; padding-inline:.7rem; }
.community-head button, .dialog-head button, nav button { margin:0; }
.start-actions { display:flex; flex-wrap:wrap; gap:.6rem; margin-top:1.25rem; }
.start-actions button { margin:0; }
.welcome small,dialog small { color:var(--color-muted); }
dialog { width:min(28rem,94vw); color:var(--color-ink); border:1px solid var(--color-rule); padding:1.35rem; border-radius:20px; box-shadow:0 16px 54px #102d6e30; }
dialog::backdrop { background:rgb(22 40 77 / 38%); }
.dialog-head h2 { margin:0; }
dialog label:first-child input { width:100%; margin-top:.35rem; }
@media(max-width:480px) {
  nav button,.start-actions button { padding-inline:.8rem; }
  .community-head h1 { font-size:1.4rem; }
}
h2 { margin-bottom:.8rem; }
h2 svg { color:var(--color-accent); }
h1,h2 { font-family: var(--font-heading); }
section, article { border-top: 1px solid var(--color-rule); padding-block: 1rem; }
form { display: flex; gap: .8rem; flex-wrap: wrap; align-items: center; }
form > label,form > small { flex-basis: 100%; }
input[type=checkbox] { width: 1rem; height: 1rem; accent-color: var(--color-accent); }
button { margin-right: .7rem; }
.reply { margin-block: .75rem; padding-inline: .75rem; background: var(--color-accent-wash); }
p { white-space: pre-wrap; }
</style>
