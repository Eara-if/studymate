<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import { api, explain, RequestError } from './shared/api'
import mark from './assets/studymate-mark.svg'
import Icon from './shared/Icon.vue'
import AccountPanel from './features/account/AccountPanel.vue'
import SignIn from './features/account/SignIn.vue'
import WeeklyCalendar from './features/planning/WeeklyCalendar.vue'
import CourseHub from './features/courses/CourseHub.vue'
import CommunityPanel from './features/community/CommunityPanel.vue'
import Companion from './features/companion/Companion.vue'
import { provideCompanion, type Destination } from './features/companion/state'

const companion = provideCompanion()
const hub = ref<InstanceType<typeof CourseHub>>()
const pet = ref<InstanceType<typeof Companion>>()
async function jump(to: Destination) {
  await navigate('courses')
  await hub.value?.jump(to)
}

const view = ref<'courses' | 'calendar' | 'community' | 'profile'>('courses')
const me = ref<{userId:string; displayName:string; demo:boolean; practiceCount:number}>()
const binding = ref(location.hash.match(/^#bind=([\w-]+)$/)?.[1] ?? '')
if (binding.value) history.replaceState(null,'',location.pathname+location.search)
const checking = ref(true)
const error = ref('')
const online = ref(false)
async function navigate(to: 'courses' | 'calendar' | 'community' | 'profile') {
  view.value = to
  await nextTick()
  document.querySelector<HTMLElement>('main')?.focus()
}
async function checkHealth() {
  online.value = await fetch('/api/health').then(r => r.ok).catch(() => false)
}
async function identify() {
  error.value = ''
  try { me.value = await api('/session')
    if (binding.value) view.value = 'profile' }
  catch (e) { if (!(e instanceof RequestError && e.status === 401)) error.value = explain(e) }
  finally { checking.value = false }
}
async function logout() {
  try {
    await api('/session', 'DELETE')
    me.value = undefined
    companion.reset()
    error.value = ''
    view.value = 'courses'
  } catch (e) { error.value = explain(e) }
}
onMounted(() => {
  checkHealth()
  if (/^#(reset|register)=/.test(location.hash)) checking.value = false
  else identify()
})
</script>

<template>
  <div v-if="checking" class="splash" role="status"><img :src="mark" width="44" alt="">正在打开学习空间…</div>
  <SignIn v-else-if="!me" :session-error="error" @entered="identify" />
  <div v-else class="app-shell">
    <a class="skip-link" href="#main-content">跳到主要内容</a>
    <header class="site-header">
      <div class="site-header-inner page-width">
        <div class="wordmark"><img :src="mark" alt="" />StudyMate</div>
        <nav class="site-nav" aria-label="主导航">
          <button :aria-current="view === 'courses' ? 'page' : undefined" @click="navigate('courses')"><Icon name="book"/>课程</button>
          <button :aria-current="view === 'calendar' ? 'page' : undefined" @click="navigate('calendar')"><Icon name="grid"/>总学习计划</button>
          <button :aria-current="view === 'community' ? 'page' : undefined" @click="navigate('community')"><Icon name="people"/>社群</button>
        </nav>
        <div class="account">
          <button class="avatar" title="个人中心" aria-label="个人中心" @click="navigate('profile')">{{ me.displayName.slice(0,1).toUpperCase() }}</button>
          <span>{{ me.displayName }}</span>
          <button :aria-label="me.displayName + ' · 退出登录'" title="退出登录" @click="logout"><Icon name="logout"/></button>
        </div>
      </div>
    </header>
    <p v-if="error" role="alert" class="page-width">{{ error }}</p>
    <KeepAlive><CourseHub ref="hub" v-if="view === 'courses'" :key="me.userId" :user-id="me.userId" :practice-count="me.practiceCount" /></KeepAlive>
    <main v-if="view === 'calendar'" id="main-content" tabindex="-1" class="page-width community-view">
      <WeeklyCalendar />
    </main>
    <Companion :key="me.userId" ref="pet" :user="me.userId" @jump="jump" />
    <button v-if="view==='profile'" class="button-secondary pet-settings" @click="pet?.settings()">学习搭子设置</button>
    <AccountPanel v-if="view==='profile'" :demo="me.demo" :binding="binding" @saved="identify"
      @bound="binding=''; identify()" @courses="navigate('courses')" @community="navigate('community')"/>
    <main v-if="view === 'community'" id="main-content" tabindex="-1" class="page-width community-view">
      <CommunityPanel />
    </main>
    <footer class="page-width"><span>StudyMate</span>
      <button @click="checkHealth" title="重新检查连接"><i :class="{online}"></i>{{ online ? '服务已连接' : '连接中断，点击重试' }}</button>
    </footer>
  </div>
</template>

<style scoped>
.pet-settings { align-self:center; margin-top:1rem }
.splash { display: grid; min-height: 100dvh; place-content: center; justify-items: center; gap: 1rem; }
.app-shell { min-height: 100dvh; display: flex; flex-direction: column; }
.site-header { background: white; border-bottom: 1px solid var(--color-rule); }
.site-header-inner, .account, .site-nav, footer { display: flex; align-items: center; gap: .6rem; }
.site-header-inner { min-height: 78px; gap: 4vw; }
.site-nav button { padding: .5rem 1.1rem; color: var(--color-muted); }
.site-nav [aria-current], .account button:hover { color: var(--color-accent); background: var(--color-accent-wash); }
.account { margin-left: auto; font-weight: 650; font-size: .9rem; min-width: 0; }
.account span:nth-child(2) { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 12rem; }
.account button.avatar { border-radius: 50%; background: #ffe9b6; color: #7d491a; width: 36px; flex: none; line-height: 36px; text-align: center; }
.account button { width: 42px; color: var(--color-muted); }
footer { margin-top: auto; padding-block: 1rem; border-top: 1px solid var(--color-rule); color: var(--color-muted); font-size: .82rem; justify-content: space-between; }
footer i { background: #df7656; width: 8px; height: 8px; border-radius: 50%; }
footer .online { background: #26b289; }
.community-view { padding-block: 2rem; }
.skip-link { position: absolute; top: -5rem; background:white; }
.skip-link:focus { top: 1rem; }
@media(max-width:670px){
  .site-header-inner { flex-wrap: wrap; gap: .4rem; padding-block: .6rem; }
  .site-nav { order: 3; width: 100%; }
  .site-nav button { flex: 1; }
  .account { max-width: 46%; }
}
</style>
