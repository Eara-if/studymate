<script setup lang="ts">
import { computed, ref, onMounted } from 'vue'
import { api, explain } from '../../shared/api'
import Icon from '../../shared/Icon.vue'
import mark from '../../assets/studymate-mark.svg'
defineProps<{sessionError:string}>()
const emit = defineEmits<{entered:[]}>()
const link = location.hash.match(/^#(register|reset)=([\w-]+)$/)
if (link) history.replaceState(null, '', location.pathname + location.search)
type Mode = 'mail'|'recover'|'login'|'register'|'reset'|'verify'|'demo'
const mode = ref<Mode>(link ? 'verify' : 'login')
const email = ref('')
const username = ref('')
const nickname = ref('')
const again = ref('')
const code = ref('')
const recovery = ref('')
const config = ref({email:'off',demo:false})
onMounted(async () => {
  try { config.value = await api('/accounts/options') }
  catch (e) { error.value = explain(e) }
})
const password = ref('')
const token = ref('')
const busy = ref(false)
const visible = ref(false)
const error = ref('')
const sent = ref('')
const titles = computed(() => ({
  login: '欢迎回来', recover:'恢复账号', mail:'邮箱注册', register: '创建账号', reset: '找回密码',
  verify: link?.[1] === 'reset' ? '设置新密码' : '设置登录密码', demo:'演示登录',
}))
const actions = {login:'登录', register:'创建账号',recover:'重设密码',mail:'发送验证邮件', reset:'发送重置邮件',verify:'确认并登录',demo:'进入课程'}
function switchTo(next:Mode) {
  mode.value = next
  visible.value = false
  again.value = code.value = token.value = password.value = error.value = sent.value = ''
}
async function submit() {
  if (busy.value) return
  const page = mode.value
  busy.value = true
  error.value = sent.value = ''
  try {
    if (page === 'register' || page === 'recover') {
      if (password.value !== again.value) { error.value = '两次输入的密码不一致。'; return }
      if ([...password.value].length < 15) { error.value = '密码至少需要 15 个字符。'; return }
      const result = await api<{recoveryCode:string}>('/accounts/' + page,'POST',{
        username:username.value,password:password.value,
        ...(page==='register' ? {nickname:nickname.value} : {recoveryCode:code.value})
      })
      recovery.value = result.recoveryCode
      password.value = again.value = code.value = ''
      return
    }
    if (page === 'mail' || page === 'reset') {
      const result = await api<{local:boolean}>('/accounts/links','POST',{email:email.value,purpose:page==='mail'?'register':'reset'})
      sent.value = (page === 'mail' ? '若该邮箱未注册，' : '若该邮箱已注册，') +
        (result.local ? '请到后端本机测试信箱查看链接。' : '请查收邮件。') + '链接在 15 分钟内有效。'
      return
    }
    if (page === 'verify') {
      if ([...password.value].length < 15) { error.value = '密码至少需要 15 个字符。'; return }
      await api('/accounts/verify','POST',{code:link?.[2],password:password.value})
    } else if (page === 'demo') await api('/session','POST',{token:token.value.trim()})
    else await api('/accounts/login','POST',{[username.value.includes('@')?'email':'username']:username.value,password:password.value})
    emit('entered')
  } catch(e) { error.value = explain(e) }
  finally { busy.value = false }
}
</script>

<template>
  <main class="auth">
    <aside>
      <div class="wordmark"><img :src="mark" alt="" />StudyMate</div>
      <div class="intro">
        <h1>今天，想学点<span>什么？</span></h1>
        <p>整理课件、制定计划、练习与复习，都在一个地方。</p>
      </div>
    </aside>
    <section aria-labelledby="auth-title">
      <div class="panel">
        <div v-if="recovery" class="saved">
          <h2 id="auth-title">请保存恢复码</h2>
          <p>忘记密码时，用用户名和这段恢复码重设密码。仅显示一次，旧码已失效。请离线保存并保密。</p>
          <code>{{ recovery }}</code>
          <a download="StudyMate-recovery.txt" :href="'data:text/plain;charset=utf-8,'+encodeURIComponent(recovery)">下载恢复码</a>
          <button class="button-primary" @click="recovery=''; emit('entered')">已保存，进入课程</button>
        </div>
        <template v-else>
        <div class="welcome-icon"><Icon :name="mode==='login' ? 'book' : mode==='mail' ? 'mail' : 'key'" :size="29"/></div>
        <h2 id="auth-title">{{ titles[mode] }}</h2>
        <p v-if="mode==='login'">登录 StudyMate，继续你的学习。</p>
        <p v-else-if="mode==='demo'">使用项目提供的临时会话码进入示例课程。</p>
        <p v-else-if="mode==='verify'">请使用至少 15 个字符，可使用方便记忆的长句。</p>
        <p v-else-if="mode==='register'">无需邮箱。用户名用于登录，昵称用于页面展示。</p>
        <p v-else-if="mode==='recover'">使用注册时保存的恢复码。重置后其他设备将退出。</p>
        <p v-else>{{ mode==='mail' ? '验证邮箱后，即可设置密码并创建学习空间。' : '输入注册邮箱，获取一次性密码重置链接。' }}</p>
        <form @submit.prevent="submit">
          <label v-if="mode==='demo'">演示会话码
            <span><Icon name="key"/><input id="token" v-model="token" autocomplete="off" type="password" required placeholder="请输入会话码"></span>
          </label>
          <label v-else-if="mode==='mail'||mode==='reset'">{{ mode==='mail' && config.email==='campus' ? '同济邮箱 @tongji.edu.cn' : '邮箱' }}
            <span><Icon name="mail"/><input v-model.trim="email" type="email" required placeholder="请输入邮箱地址" autocomplete="email" /></span>
          </label>
          <label v-else-if="mode!=='verify'">{{mode==='login'?'用户名或已验证邮箱':'用户名'}}
            <span><Icon name="people"/><input id="username" v-model.trim="username" required autocomplete="username"
              :pattern="mode==='login'?undefined:'[A-Za-z0-9_]{3,32}'" :placeholder="mode==='login'?'请输入用户名或邮箱':'3–32 位字母、数字或下划线'"></span>
          </label>
          <label v-if="mode==='register'">昵称
            <span><Icon name="book"/><input v-model.trim="nickname" required maxlength="32" autocomplete="nickname" placeholder="想让我们怎么称呼你？"></span>
          </label>
          <label v-if="mode==='recover'">恢复码
            <span><Icon name="key"/><input v-model.trim="code" type="password" required autocomplete="off" placeholder="请输入保存的恢复码"></span>
          </label>
          <div v-if="mode!=='mail' && mode!=='reset' && mode!=='demo'">
            <div class="row"><label for="password">{{ mode==='verify' ? '新密码' : '密码' }}</label>
            <button v-if="mode==='login'" type="button" :disabled="busy" @click="switchTo('recover')">忘记密码？</button></div>
            <span><Icon name="lock"/><input id="password" v-model="password" :type="visible?'text':'password'" required maxlength="256" :placeholder="mode==='login'?'请输入密码':'至少 15 个字符，可使用长句'" :autocomplete="mode==='login'?'current-password':'new-password'"/>
              <button type="button" :aria-label="visible?'隐藏密码':'显示密码'" @click="visible=!visible"><Icon :name="visible?'hidden':'eye'"/></button>
            </span>
          </div>
          <label v-if="mode==='register'||mode==='recover'">确认密码
            <span><Icon name="lock"/><input v-model="again" required type="password" maxlength="256" autocomplete="new-password" placeholder="再次输入密码"></span>
          </label>
          <div v-if="error || sessionError" role="alert">{{ error || sessionError }}</div>
          <div v-if="sent" role="status">{{ sent }}</div>
          <button class="button-primary" :disabled="busy">{{ busy ? '请稍候…' : actions[mode] }} <Icon name="go"/></button>
        </form>
        <div v-if="mode==='login'" class="switch">还没有账号？ <button :disabled="busy" @click="switchTo('register')">立即注册</button></div>
        <button v-else class="switch" :disabled="busy" @click="switchTo('login')"><Icon name="back" :size="16"/>返回登录</button>
        <small v-if="config.email==='local' && (mode==='mail'||mode==='reset')" class="switch">本机测试信箱不会向外发送邮件。</small>
        <div v-if="config.email!=='off' && (mode==='register'||mode==='recover')" class="switch">
          <button :disabled="busy" @click="switchTo(mode==='register'?'mail':'reset')">{{ mode==='register'?'使用邮箱注册':'通过已验证邮箱重置' }}</button>
        </div>
        <div class="demo" v-if="mode==='login' && config.demo"><button :disabled="busy" @click="switchTo('demo')"><Icon name="key" :size="16"/>使用演示会话码</button></div>
        </template>
      </div>
    </section>
  </main>
</template>

<style scoped>
.saved { display:grid; gap:1.2rem; min-width:0; }
.saved code { padding:1rem; border-radius:.8rem; background:#eaf1ff; overflow-wrap:anywhere; font-size:1rem; }
.auth { min-height: 100dvh; display: grid; grid-template-columns: 53% 47%; background: #fff; padding: 20px; }
aside { position:relative; overflow:hidden; border-radius: 30px; background:#c5e5ff url('../../assets/campus.svg') center bottom / 100% auto no-repeat; display: flex; flex-direction:column; padding: clamp(26px,3.5vw,60px); }
aside::after { content:''; flex: 1; min-height: min(42vw, 75vh); }
@media(min-width:801px) and (min-aspect-ratio: 17/10){
  aside { background-position:center bottom; background-size:100% 100%; background-image:none; }
  aside::before { content:''; position:absolute; inset:32% 0 0; background:url('../../assets/campus.svg') center 11% / cover; }
  aside::after { min-height: 0; }
  aside .intro { margin-top:clamp(1rem,3vh,2rem); }
}
.intro { margin-top: clamp(38px,6vh,94px); z-index:1; }
h1 { font-size: clamp(32px,3.4vw,68px); letter-spacing:-.045em; margin:0; color:#123761; line-height:1.3; }
h1 span { color: #2655d2; }
.intro p { color:#244c76; margin-top: 12px; font-size:clamp(.94rem,1.2vw,1.3rem); }
section { padding: 2.8rem 7%; display:grid; align-content:center; justify-items:center; }
.panel { width:min(100%,400px); min-width:0; }
.panel form { grid-template-columns:minmax(0,1fr); }
.panel form span button { min-width:32px; min-height:40px; }
.welcome-icon { border-radius: 17px; color:var(--color-accent); background:#eaf0ff; width:56px; height:56px; display:grid; place-items:center; }
h2 { margin: 1rem 0 .3rem; font-size:2.05rem; letter-spacing:-.04em; }
.panel p,.switch { color:var(--color-muted); margin:0; font-size:.95rem; }
form { display:grid; gap:1.3rem; margin-top: 2rem; }
label { color:var(--color-ink); font-weight:650; font-size:.93rem; }
form span { display:flex; align-items:center; gap: .75rem; margin-top:.48rem; color:#77869f; border:1px solid #cbd5e5; border-radius:13px; padding:0 .9rem; background:#fcfdff; }
form span:focus-within { border-color:var(--color-accent); box-shadow:0 0 0 4px var(--color-accent-wash); }
.panel form span input { border-radius:0; flex:1; min-width:0; border:0; padding:0; height:52px; outline:none; font-weight:400; font-size:1rem; background: transparent; box-shadow:none; }
form span button { color:var(--color-muted); min-height:44px; }
.row { display:flex; justify-content:space-between; align-items:center; }
button:not(.button-primary) { color:var(--color-accent); padding:0; min-height:initial; font-size:.9rem; }
.button-primary { min-height:52px; margin-top:.4rem; font-size:1.04rem; }
.switch { text-align:center; margin:1.15rem auto 0; }
button.switch { display:flex; }
.demo { margin-top:1.7rem; border-top:1px solid var(--color-rule); padding-top:1.3rem; text-align:center; }
.panel .demo button { color: var(--color-muted); font-weight:500; }
[role=status] { background:#e6faf0; color:#116547; padding:.8rem; border-radius:10px; }
@media(max-width:800px){
  .auth { grid-template-columns: 100%; padding:0; align-content:start; }
  aside { height:clamp(145px,39vw,210px); border-radius:0 0 24px 24px; background-size: clamp(235px,65vw,430px) auto; background-position:right 9%; padding:24px; }
  aside::before { content:''; position:absolute; inset:0; background:linear-gradient(90deg,#c5e5ff 39%,transparent 62%); }
  .wordmark { position:relative; }
  .intro { display:none; }
  section { padding:1.8rem 7%; }
  .welcome-icon { display:none; }
  h2 { margin:0; font-size:1.75rem; }
  form { margin-top:1.35rem; gap:1.1rem; }
}
</style>
