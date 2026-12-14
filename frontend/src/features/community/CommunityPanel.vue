<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Icon from '../../Icon.vue'
import { api, explain } from '../../api'

interface Post {
  id:string; parentId:string|null; status:'submitted'|'published'|'rejected'|'withdrawn'
  text:string; own:boolean; nickname:string
}
interface Settings { nickname:string; share:boolean; comment:boolean; ranking:boolean }
interface Dashboard extends Settings { enabled:boolean; posts:Post[]; points:number }
const defaults = () => ({nickname:'',share:false,comment:false,ranking:false})
const settings = ref<Settings>(defaults())
const data = ref<Dashboard>()
const text = ref('')
const licensed = ref(false)
const replies = ref<Record<string,string>>({})
const ids = new Map<string,string>()
const busy = ref(false)
const error = ref('')
const notice = ref('')
const confirming = ref(false)
const posts = computed(() => data.value?.posts.filter(p => !p.parentId) ?? [])
const names = {submitted:'等待审核',published:'已公开',rejected:'审核未通过',withdrawn:'已撤回'}
async function refresh() {
  const d = await api<Dashboard>('/community')
  data.value = d
  settings.value = d.enabled ? {nickname:d.nickname,share:d.share,comment:d.comment,ranking:d.ranking} : defaults()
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
function save() {
  update('/preferences','PUT',settings.value,'授权设置已保存。')
}
async function submit(parentId?:string) {
  const body = (parentId ? replies.value[parentId] : text.value)?.trim()
  if (!body) { error.value = '内容不能为空。'; return }
  const key = JSON.stringify([parentId,body])
  if (!ids.has(key)) ids.set(key,crypto.randomUUID())
  if (await update('/posts','POST',{text:body,parentId,licensed:!parentId && licensed.value,submissionId:ids.get(key)},
    parentId ? '评论已发布。' : '已提交审核，通过后才会公开。')) {
    ids.delete(key)
    if (parentId) replies.value[parentId] = ''
    else { text.value = ''; licensed.value = false }
  }
}
function act(post:Post) {
  if (!confirm(post.own ? '确认撤回？公开分享的贡献将同时冲正。' : '举报后将为你隐藏这条内容，确认继续？')) return
  update('/posts/'+post.id+(post.own?'':'/report'),post.own?'DELETE':'POST',undefined,post.own?'已撤回。':'已举报并隐藏。')
}
async function leave(keep:boolean) {
  if (await update('?keep='+keep,'DELETE',undefined,'已退出，全部授权已关闭。')) {
    confirming.value = false
    text.value = ''
    licensed.value = false
    replies.value = {}
    ids.clear()
  }
}
</script>

<template>
  <div class="community">
    <h1><Icon name="people" :size="34"/> 学习社群</h1>
    <p>仅使用公开昵称。私人文件、成绩和错题不会自动公开，贡献与成绩独立。</p>
    <p v-if="error" role="alert">{{ error }} <button class="text-action" @click="update()">重新加载</button></p>
    <p role="status">{{ busy ? '正在同步…' : notice }}</p>
    <template v-if="data">
      <section>
        <h2>{{ data.enabled ? '已开启 · 贡献 ' + data.points : '默认关闭' }}</h2>
        <form @submit.prevent="save">
          <label>公开昵称 <input v-model.trim="settings.nickname" required maxlength="30" /></label>
          <label><input v-model="settings.share" type="checkbox" /> 允许分享笔记</label>
          <label><input v-model="settings.comment" type="checkbox" /> 允许发表评论</label>
          <label><input v-model="settings.ranking" type="checkbox" /> 允许参加周榜（尚未开放排名）</label>
          <small>取消授权将停止新操作。取消分享时待审内容自动撤回，已公开内容可单独撤回。</small>
          <button class="button-primary" :disabled="busy">{{ data.enabled ? '保存授权' : '开启社群' }}</button>
          <button v-if="data.enabled" type="button" class="text-action" :disabled="busy" @click="confirming=true">退出社群</button>
        </form>
        <fieldset v-if="confirming" :disabled="busy">
          <legend>退出后关闭全部授权并撤回待审内容，如何处理已公开记录？</legend>
          <button class="button-secondary" @click="leave(false)">撤回全部并退出</button>
          <button class="text-action" @click="leave(true)">保留公开内容并退出</button>
          <button class="text-action" @click="confirming=false">取消</button>
        </fieldset>
      </section>
      <template v-if="data.enabled">
        <section v-if="data.share">
          <h2><Icon name="pencil"/> 分享笔记</h2>
          <form @submit.prevent="submit()">
            <textarea v-model="text" aria-label="笔记内容" placeholder="填写你有权分享的内容，最多 600 字" rows="4" maxlength="600" required></textarea>
            <p v-if="text">预览 · {{ data.nickname }} · 社群成员可见<br>{{ text }}</p>
            <label><input v-model="licensed" type="checkbox" required /> 我有权分享此内容，同意审核通过后向社群成员公开。</label>
            <button class="button-primary" :disabled="busy || !licensed">提交审核</button>
          </form>
        </section>
        <section>
          <h2><Icon name="people"/> 讨论区</h2>
          <button class="text-action" :disabled="busy" @click="update()">刷新讨论</button>
          <p v-if="!posts.length">暂无公开分享或个人提交。</p>
          <article v-for="post in posts" :key="post.id">
            <strong>{{ post.nickname }} · {{ names[post.status] }}</strong>
            <p>{{ post.text }}</p>
            <button v-if="post.status!=='withdrawn'" class="text-action" :disabled="busy" @click="act(post)">{{ post.own ? '撤回分享' : '举报并隐藏' }}</button>
            <template v-if="post.status==='published'">
              <div v-for="reply in data.posts.filter(p=>p.parentId===post.id)" :key="reply.id" class="reply">
                {{ reply.nickname }} · {{ reply.text }}
                <button class="text-action" :disabled="busy" @click="act(reply)">{{ reply.own ? '删除评论' : '举报并隐藏' }}</button>
              </div>
              <form v-if="data.comment" @submit.prevent="submit(post.id)">
                <input v-model="replies[post.id]" required maxlength="600" aria-label="评论内容" placeholder="评论将向社群成员公开" />
                <button class="button-secondary" :disabled="busy">发表评论</button>
              </form>
            </template>
          </article>
        </section>
      </template>
    </template>
  </div>
</template>

<style scoped>
.community { max-width: 44rem; margin-inline: auto; }
h1 { padding:1.7rem; border-radius:20px; background:linear-gradient(115deg,#d1f6ed,#e0eaff 65%,#f1e6ff); color:#284779; }
h2 { margin-bottom:.8rem; }
h2 svg { color:var(--color-accent); }
h1,h2 { font-family: var(--font-heading); }
section, article { border-top: 1px solid var(--color-rule); padding-block: 1rem; }
form { display: flex; gap: .8rem; flex-wrap: wrap; align-items: center; }
label,textarea,small { flex-basis: 100%; }
input[type=checkbox] { width: 1rem; height: 1rem; accent-color: var(--color-accent); }
button { margin-right: .7rem; }
.reply { margin-block: .75rem; padding-inline: .75rem; background: var(--color-accent-wash); }
p { white-space: pre-wrap; }
</style>
