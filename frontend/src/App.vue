<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import { api, explain, RequestError } from './api'
import studymateMark from './assets/studymate-mark.svg'
import CourseHub from './features/courses/CourseHub.vue'
import CommunityPanel from './features/community/CommunityPanel.vue'

const view = ref<'courses' | 'community'>('courses')
async function navigate(to: 'courses' | 'community') {
  view.value = to
  await nextTick()
  document.querySelector<HTMLElement>('main')?.focus()
}
const status = ref('正在检查后端连接…')

async function checkHealth() {
  try {
    const response = await fetch('/api/health')
    if (!response.ok) throw new Error('Health request failed')
    const health: { status: string } = await response.json()
    status.value = health.status === 'ok' ? '后端已连接' : '后端状态异常'
  } catch {
    status.value = '后端未连接'
  }
}

const user = ref('')
const token = ref('')
const busy = ref(false)
const error = ref('')
async function authenticate(action: 'check' | 'login' | 'logout') {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    if (action === 'logout') {
      await api('/session', 'DELETE')
      user.value = ''
      view.value = 'courses'
    } else {
      const me = await api<{userId:string}>('/session', action === 'login' ? 'POST' : 'GET',
        action === 'login' ? { token: token.value.trim() } : undefined)
      user.value = me.userId
    }
  } catch (e) {
    if (!(action === 'check' && e instanceof RequestError && e.status === 401)) error.value = explain(e)
  } finally { busy.value = false; token.value = '' }
}
onMounted(() => { checkHealth(); authenticate('check') })
</script>

<template>
  <a class="skip-link" href="#main-content">跳到主要内容</a>
  <div class="app-shell">
    <header class="site-header">
      <div class="site-header-inner page-width">
        <div class="wordmark">
          <img :src="studymateMark" alt="" width="32" height="28" />
          <span>StudyMate</span>
        </div>
        <nav v-if="user" class="site-nav" aria-label="主导航">
          <button type="button" :class="{ 'nav-active': view === 'courses' }" :aria-current="view === 'courses' ? 'page' : undefined" @click="navigate('courses')">课程</button>
          <button type="button" :class="{ 'nav-active': view === 'community' }" :aria-current="view === 'community' ? 'page' : undefined" @click="navigate('community')">社群</button>
        </nav>
        <button v-if="user" class="text-action" :disabled="busy" @click="authenticate('logout')">{{ user }} · 退出登录</button>
      </div>
    </header>

    <p v-if="error" role="alert" class="page-width">{{ error }}</p>
    <main v-if="!user" id="main-content" class="page-width login">
      <h1>进入学习空间</h1>
      <form @submit.prevent="authenticate('login')">
        <label for="token">演示会话码</label>
        <input id="token" v-model="token" type="password" autocomplete="off" required />
        <button class="button-primary" :disabled="busy">进入课程</button>
      </form>
      <p>在后端目录运行 <code>python -m app.demo_session demo-a</code> 获取临时会话码，仅供本机演示。</p>
    </main>
    <template v-else>
      <KeepAlive><CourseHub v-if="view === 'courses'" :key="user" :user-id="user" /></KeepAlive>
      <main v-if="view === 'community'" id="main-content" tabindex="-1" class="page-width community-view">
        <CommunityPanel />
      </main>
    </template>

    <footer class="site-footer page-width">
      <p role="status">{{ status }}</p>
      <button class="text-action" type="button" @click="checkHealth">重新检查</button>
    </footer>
  </div>
</template>

<style scoped>
.login { max-width: 32rem; padding-block: 4rem; }
.login form { display: grid; gap: 0.7rem; }
.login input { min-height: 2.75rem; min-width: 0; }
.site-header-inner { flex-wrap: wrap; }
.app-shell {
  display: flex;
  flex-direction: column;
  min-block-size: 100vh;
}

.skip-link {
  position: absolute;
  inset: 0.5rem auto auto 0.5rem;
  z-index: 1;
  padding: 0.4rem 0.6rem;
  transform: translateY(-175%);
  background: var(--color-surface);
  color: var(--color-accent);
}

.skip-link:focus {
  transform: none;
}

.site-header {
  border-block: 0.25rem solid var(--color-accent);
  border-block-end: 1px solid var(--color-rule);
  background: var(--color-surface);
}

.site-header-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  min-block-size: 4.25rem;
}

.wordmark {
  display: inline-flex;
  align-items: center;
  gap: 0.6rem;
  color: var(--color-accent);
  font-family: var(--font-heading);
  font-size: clamp(1.55rem, 4vw, 1.9rem);
  font-weight: 700;
  line-height: 1;
  letter-spacing: -0.045em;
}

.wordmark img {
  display: block;
  flex: none;
  width: clamp(1.65rem, 4vw, 2rem);
  height: auto;
}

.site-nav {
  display: flex;
  gap: 0.4rem;
}

.site-nav button {
  padding: 0.4rem 0.7rem;
  border-radius: var(--control-radius);
  font-weight: 650;
}

.site-nav .nav-active {
  background: var(--color-accent-wash);
  color: var(--color-accent);
}

.community-view {
  padding-block: clamp(2rem, 6vw, 4.75rem);
}

.site-footer {
  color: var(--color-muted);
  font-size: 0.88rem;
}

.site-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.9rem;
  margin-block-start: auto;
  padding-block: 0.5rem 1rem;
  border-block-start: 1px solid var(--color-rule);
}

.site-footer p {
  margin: 0;
}
</style>
