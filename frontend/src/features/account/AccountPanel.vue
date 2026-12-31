<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, explain } from '../../shared/api'

const props = defineProps<{demo:boolean; binding:string}>()
const emit = defineEmits<{saved:[];bound:[];courses:[];community:[]}>()
const fields = {nickname:'昵称',school:'学校（选填）',major:'专业（选填）',grade:'年级（选填）'}
const info = ref({username:'',email:'',nickname:'',school:'',major:'',grade:'',practiceCount:15})
const sessions = ref<{current:boolean;expires:string}[]>([])
const current = ref('')
const next = ref('')
const email = ref('')
const mail = ref('off')
const secret = ref('')
const busy = ref(false)
const notice = ref('')
const error = ref('')
async function refresh() {
  const [data, list, opts] = await Promise.all([
    api<Partial<typeof info.value>>('/accounts/profile'),
    api<typeof sessions.value>('/accounts/sessions'),
    api<{email:string}>('/accounts/options')])
  Object.assign(info.value,data)
  sessions.value = list
  mail.value = opts.email
}
async function act(op:string) {
  busy.value = true
  error.value = notice.value = ''
  try {
    if (op==='profile') {
      await api('/accounts/profile','PUT', info.value)
      emit('saved')
      notice.value = '个人资料与偏好已保存。'
    } else if (op==='logout') {
      await api('/accounts/sessions/others','DELETE')
      notice.value = '其他会话已退出。'
    } else if (op==='bind') {
      const result = await api<{local:boolean}>('/accounts/bind','POST',{email:email.value,password:current.value})
      notice.value = result.local ? '请查看本机测试信箱。' : '若该邮箱可用，请在同一浏览器打开验证链接。'
    } else if (op==='verify') {
      await api('/accounts/bind/verify','POST',{code:props.binding})
      emit('bound')
      notice.value = '已验证邮箱，可使用邮箱登录。'
    } else if (op==='security') {
      if (!confirm('将退出其他设备，并使原恢复码失效。确定继续吗？')) return
      const result = await api<{recoveryCode:string}>('/accounts/security','POST',{password:current.value,newPassword:next.value || undefined})
      secret.value = result.recoveryCode
      next.value = ''
      notice.value = '安全设置已更新。'
    }
    await refresh()
  } catch(e) { error.value = explain(e) }
  finally { busy.value = false; current.value = '' }
}
onMounted(()=>{ if (!props.demo) act('load') })
</script>

<template>
  <main id="main-content" tabindex="-1" class="page-width profile">
    <div class="row"><h1>个人中心</h1><button class="button-secondary" @click="emit('courses')">我的课程</button></div>
    <p v-if="demo">当前为演示会话，注册个人账号后可以管理资料和安全设置。</p>
    <template v-else>
      <p v-if="error" role="alert">{{error}}</p>
      <p v-if="notice" role="status">{{notice}}</p>
      <button v-if="binding" class="button-primary" :disabled="busy" @click="act('verify')">确认将邮箱绑定到当前账号</button>
      <div class="columns">
        <form class="surface" @submit.prevent="act('profile')">
          <h2>个人资料</h2>
          <p>{{info.username || info.email}} · 资料仅本人可见，学校为自填信息。</p>
          <label v-for="(label,key) in fields" :key="key">{{label}}
            <input v-model.trim="info[key]" :maxlength="key==='grade'||key==='nickname'?32:64" :required="key==='nickname'">
          </label>
          <label>每次练习默认题量<input type="number" v-model.number="info.practiceCount" required min="1" max="100"></label>
          <button class="button-primary" :disabled="busy">保存资料与偏好</button>
          <button type="button" class="text-action" @click="emit('community')">管理社群隐私与授权</button>
        </form>
        <div class="surface">
          <h2>账号与安全</h2>
          <p>{{info.email ? '已验证邮箱 · '+info.email : '未绑定邮箱'}}</p>
          <form @submit.prevent="act('security')">
            <label>当前密码<input type="password" autocomplete="current-password" required v-model="current"></label>
            <label>新密码<input type="password" autocomplete="new-password" minlength="15" maxlength="256" :required="!info.username" placeholder="至少 15 个字符" v-model="next"></label>
            <button class="button-primary" :disabled="busy">{{next || !info.username?'修改密码':'仅更换恢复码'}}</button>
          </form>
          <p v-if="secret" role="status">请离线保存新恢复码，仅显示一次。<code>{{secret}}</code></p>
          <form v-if="!info.email && mail!=='off'" @submit.prevent="act('bind')">
            <label>绑定同济邮箱<input type="email" v-model.trim="email" placeholder="name@tongji.edu.cn" required></label>
            <button class="button-secondary" :disabled="busy || !current">填写上方当前密码后发送验证邮件</button>
          </form>
          <h3>登录会话</h3>
          <small v-for="(item,i) in sessions" :key="i">{{ item.current?'当前会话':'其他会话' }} · {{new Date(item.expires).toLocaleString()}} 到期</small>
          <button class="button-secondary" :disabled="busy||sessions.length<2" @click="act('logout')">退出其他会话</button>
        </div>
      </div>
    </template>
  </main>
</template>

<style scoped>
.profile {padding-block:2rem;}
.row,.columns {display:flex;justify-content:space-between;gap:1rem;flex-wrap:wrap;align-items:center;}
.columns {align-items:start;}
.surface,form,label {display:grid;align-content:start;gap:.8rem;min-width:0;}
.surface {padding:clamp(1rem,3vw,2rem); flex:1 1 20rem;overflow-wrap:anywhere;}
input {min-width:0;width:100%;}
p,h2,h3 {margin:0;}
h3 {margin-top:1rem;}
p,small {color:var(--color-muted);}
[role=status],code {display:block;background:var(--practice-mint);padding:.8rem;border-radius:12px;}
[role=alert],[role=status] {margin-block:.8rem;}
</style>
