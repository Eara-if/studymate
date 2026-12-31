<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import TaskResources from '../planning/TaskResources.vue'
import { api } from '../../shared/api'
import { useCompanion, type Destination } from './state'
import { beijing, reminders } from './reminders'
import q from '../../assets/companion/avatar.png'
import portrait from '../../assets/companion/portrait.png'

const props=defineProps<{user:string}>()
const emit=defineEmits<{jump:[to:Destination]}>()
const {data,error,refresh,celebration}=useCompanion()
const key='studymate:companion:'+props.user+':'
function read(k:string){try{return localStorage.getItem(key+k)}catch{return null}}
function save(k:string,v:string){try{localStorage.setItem(key+k,v)}catch{/* In-memory mode */}}
const skin=ref(read('skin')==='portrait'?'portrait':'q')
const hidden=ref(read('hidden')==='yes')
const mute=ref(read('mute')||'')
const now=ref(Date.now())
const day=computed(()=>beijing(now.value).slice(0,10))
const gap=ref(0)
const panel=ref<'list'|'settings'|''>('')
const tip=ref('')
const silent=computed(()=>mute.value==='always'||mute.value===day.value)
const snapshot=computed(()=>data.value?.userId===props.user ? data.value : undefined)
const cards=computed(()=>snapshot.value?reminders(snapshot.value,now.value,gap.value):[])
const tasks=computed(()=>snapshot.value?.tasks.filter(t=>t.date===day.value&&t.state!=='inactive')||[])
const completed=computed(()=>tasks.value.filter(t=>t.state==='done').length)
const hello=['从一个小目标开始吧。','今天也一起学习吧！','按自己的节奏来，我陪着你。']
const greeting=ref(hello[Math.floor(Math.random()*hello.length)])
const actor=ref<HTMLButtonElement>()
let lastVisit='',lastFetch=0,interval=0,timeout=0,alive=true
const seen=new Set<string>()
let lastTip=0
function notify(){
  if(hidden.value||silent.value||panel.value||document.hidden||document.querySelector('[data-studying="true"],dialog[open]')){
    celebration.value=''
    return
  }
  const [date,...ids]=(read('seen')||'').split('\n')
  if(date===day.value)ids.forEach(id=>seen.add(id))
  const dueTask=cards.value.find(c=>c.active && c.task && !seen.has('start-'+c.task.version+'-'+c.task.index))
  if(dueTask?.task){
    seen.add('start-'+dueTask.task.version+'-'+dueTask.task.index)
    save('seen',[day.value,...seen].join('\n'))
    tip.value=''
    panel.value='list'
    return
  }
  if(!celebration.value && Date.now()-lastTip<60000)return
  const card=cards.value.find(c=>!seen.has(c.id))
  if(!celebration.value && !card)return
  if(card && !celebration.value){
    seen.add(card.id)
    save('seen',[day.value,...seen].join('\n'))
  }
  lastTip=Date.now()
  tip.value=celebration.value || (card ? card.title+'　'+card.text : '')
  celebration.value=''
  clearTimeout(timeout)
  timeout=window.setTimeout(()=>tip.value='',6500)
}
async function tick(force=false){
  if(document.hidden)return
  now.value=Date.now()
  if(lastVisit!==day.value){
    seen.clear()
    if(mute.value && mute.value!=='always' && mute.value!==day.value)mute.value=''
    gap.value=0
    const current=day.value
    lastVisit=current
    try {
      const result=await api<{gap:number}>('/companion/visit','POST')
      if(alive)gap.value=result.gap
    } catch {lastVisit=''}
  }
  if(!alive)return
  if(force || now.value-lastFetch>=120000 || data.value?.day!==day.value){
    lastFetch=now.value
    await refresh()
  }
  if(alive)notify()
}
// Wake at the next confirmed start even between periodic dashboard refreshes.
watch([snapshot, now], ([plan], _, cleanup) => {
  if (!plan) return
  const time=Date.now()
  const starts=plan.tasks.filter(t=>t.state==='pending')
    .map(t=>Date.parse(t.date+'T'+t.start+':00+08:00')).filter(t=>t>time)
  if (!starts.length) return
  const wait=Math.min(...starts)-time
  if (wait>2147483647) return
  const timer=window.setTimeout(()=>{now.value=Date.now();notify()},wait)
  cleanup(()=>clearTimeout(timer))
},{immediate:true})
function resume(){void tick(true)}
watch([cards,celebration],notify,{flush:'post'})
watch(skin,v=>save('skin',v))
watch(mute,v=>{save('mute',v);tip.value=''})
watch(hidden,v=>save('hidden',v?'yes':'no'))
function settings(){hidden.value=false;panel.value='settings';tip.value=''}
defineExpose({settings})
function close(){panel.value='';tip.value='';actor.value?.focus({preventScroll:true})}
function open(){
  if(dragged){dragged=false;return}
  if(panel.value){close();return}
  panel.value='list'
  tip.value=''
  void tick(true)
}
function jump(to:Destination){panel.value='';emit('jump',to)}
function hide(){panel.value='';tip.value='';hidden.value=true}

const pos=ref<{left:number;top:number}>()
let drag:{x:number;y:number;left:number;top:number}|undefined
let dragged=false
function clamp(left:number,top:number){
  const size=actor.value?.getBoundingClientRect()
  pos.value={left:Math.max(6,Math.min(left,innerWidth-(size?.width||100)-6)),
    top:Math.max(6,Math.min(top,innerHeight-(size?.height||115)-6))}
}
const popup = ref<HTMLElement>()
const popupStyle = ref<{left:string; top:string; maxHeight:string}>()
function placePopup(){
  if(!actor.value || !popup.value)return
  const pet=actor.value.getBoundingClientRect()
  const box=popup.value
  const gap=8
  const above=pet.top-2*gap, below=innerHeight-pet.bottom-2*gap
  const height=box.scrollHeight+box.offsetHeight-box.clientHeight
  let maxHeight=innerHeight-2*gap
  let x=pet.right-box.offsetWidth
  let y:number
  if(height>Math.max(above,below) && Math.max(pet.left,innerWidth-pet.right)>=box.offsetWidth+2*gap){
    x=pet.left>=box.offsetWidth+2*gap ? pet.left-box.offsetWidth-gap : pet.right+gap
    y=pet.top+(pet.height-Math.min(height,maxHeight))/2
  }else{
    const up=height<=above || above>=below
    maxHeight=Math.max(0,up?above:below)
    y=up ? pet.top-gap-Math.min(height,maxHeight) : pet.bottom+gap
  }
  popupStyle.value={
    left:Math.max(gap,Math.min(x,innerWidth-box.offsetWidth-gap))+'px',
    top:Math.max(gap,Math.min(y,innerHeight-Math.min(height,maxHeight)-gap))+'px',
    maxHeight:maxHeight+'px'
  }
}
watch([popup,actor],([box,pet],_,cleanup)=>{
  if(!box || !pet)return
  const observer=new ResizeObserver(placePopup)
  observer.observe(box)
  observer.observe(pet)
  cleanup(()=>observer.disconnect())
  placePopup()
},{flush:'post'})
watch([pos,panel,snapshot,cards],placePopup,{flush:'post'})
function resize(){
  if(pos.value)clamp(pos.value.left,pos.value.top)
  placePopup()
}
function down(e:PointerEvent){
  if(!e.isPrimary||e.button!==0||!actor.value)return
  const rect=actor.value.getBoundingClientRect()
  drag={x:e.clientX,y:e.clientY,left:rect.left,top:rect.top}
  actor.value.setPointerCapture(e.pointerId)
  dragged=false
}
function move(e:PointerEvent){
  if(!drag||!e.isPrimary)return
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y
  if(!dragged && Math.hypot(dx,dy)<6)return
  dragged=true
  clamp(drag.left+dx,drag.top+dy)
}
function end(){
  drag=undefined
  if(dragged&&pos.value)save('position',JSON.stringify(pos.value))
}
function reset(){pos.value=undefined;save('position','')}
const locationStyle=computed(()=>pos.value?{left:pos.value.left+'px',top:pos.value.top+'px',right:'auto',bottom:'auto'}:{})
onMounted(()=>{
  try{
    const saved=JSON.parse(read('position')||'null')
    if(Number.isFinite(saved?.left)&&Number.isFinite(saved?.top))clamp(saved.left,saved.top)
  } catch { reset() }
  resume()
  interval=window.setInterval(()=>void tick(),30000)
  document.addEventListener('visibilitychange',resume)
  window.addEventListener('resize',resize)
})
onUnmounted(()=>{
  alive=false
  clearInterval(interval)
  clearTimeout(timeout)
  document.removeEventListener('visibilitychange',resume)
  window.removeEventListener('resize',resize)
})
</script>

<template>
  <aside v-if="!hidden" class="buddy" aria-label="学习搭子" @keydown.esc="close">
    <button ref="actor" class="buddy-icon" :style="locationStyle" :class="{tall:skin==='portrait',happy:tip}"
      type="button" aria-label="我的学习搭子" :aria-expanded="!!panel" title="查看学习提醒 · 按住拖动"
      @click="open" @pointerdown="down" @pointermove="move" @pointerup="end" @pointercancel="end"
      @keydown="dragged=false">
      <img :src="skin==='q'?q:portrait" alt="" draggable="false" @load="resize">
      <span v-if="!silent && cards.length && !panel" class="dot"></span>
    </button>
    <div v-if="tip && !panel" ref="popup" :style="popupStyle" class="tip" role="status">{{ tip }}</div>
    <div v-if="panel" ref="popup" :style="popupStyle" class="sheet">
      <div class="top">
        <strong>{{ panel==='list'?'今日学习':'学习搭子设置' }}</strong>
        <button class="link" @click="panel=panel==='list'?'settings':'list'">{{panel==='list'?'设置':'返回提醒'}}</button>
        <button class="close" aria-label="收起学习搭子" @click="close">×</button>
      </div>
      <template v-if="panel==='list'">
        <p v-if="error" role="alert">{{error}} <button class="link" @click="resume">重试</button></p>
        <p v-else-if="!snapshot">正在查看学习进度…</p>
        <template v-else>
          <div class="stats">
            <span>今日实际完成 <b>{{snapshot.completedToday}} 项</b></span>
            <span>连续学习 <b>{{snapshot.streak}} 天</b></span>
            <span v-if="tasks.length">今日排程已完成 {{completed}} / {{tasks.length}}</span>
            <span v-else>今天没有排定任务</span>
            <progress v-if="tasks.length" :max="tasks.length" :value="completed" aria-label="今日任务进度"/>
          </div>
          <small>实际完成按打卡和复习日期统计，含提前完成与补做。</small>
          <p v-if="silent">主动提醒已静音</p>
          <p v-if="!cards.length">{{greeting}} 今天暂无待提醒的安排。</p>
          <div v-for="card in cards" :key="card.id" class="reminder">
            <b>{{card.title}}</b><p>{{card.text}}</p>
            <TaskResources v-if="card.task && card.active" :course-id="card.task.courseId" :topic="card.task.topic"
              :activity="card.task.activity || 'learn'" expanded/>
            <button v-if="card.to" class="link" @click="jump(card.to)">{{card.to.section==='review'?'去复习':'查看计划'}} →</button>
          </div>
          <small>按北京时间统计 · 作答、复习和任务打卡计入学习</small>
        </template>
      </template>
      <template v-else>
        <div class="skins">
          <button :aria-pressed="skin==='q'" @click="skin='q'"><img :src="q" alt="">十四行诗</button>
          <button :aria-pressed="skin==='portrait'" @click="skin='portrait'"><img :src="portrait" alt="">爱丝琳</button>
        </div>
        <label>主动提醒
          <select v-model="mute" aria-label="主动提醒">
            <option value="">开启</option><option :value="day">今天静音</option><option value="always">一直静音</option>
          </select>
        </label>
        <p>按住角色可以拖动。隐藏后，可在个人中心重新开启。</p>
        <button class="link" @click="reset">恢复默认位置</button>
        <button class="link" @click="hide">隐藏搭子</button>
        <small>设置仅在本机当前账号生效，关闭网页后不推送。</small>
      </template>
    </div>
  </aside>
</template>

<style scoped>
.buddy{--size:92px;color:#172d54;font-size:15px;line-height:1.55}
.buddy button{cursor:pointer}
.buddy-icon{position:fixed;bottom:22px;right:22px;z-index:12;width:var(--size);height:calc(var(--size)*1.1);touch-action:none;user-select:none;padding:0;background:none;cursor:grab;filter:drop-shadow(0 6px 7px #23397927)}
.buddy-icon.tall{width:calc(var(--size)*1.35);height:calc(var(--size)*1.25)}
.buddy-icon img{width:100%;height:100%;object-fit:contain;object-position:bottom;animation:breathe 4s ease-in-out infinite}
.buddy-icon.happy img{animation:cheer .45s ease-out 2}
.dot{position:absolute;right:3px;top:10px;border:3px solid white;border-radius:50%;width:15px;height:15px;background:#f38836}
.sheet,.tip{position:fixed;z-index:13;box-sizing:border-box;width:min(340px,calc(100vw - 36px));background:#fff;border:1px solid #dbe3fb;box-shadow:0 10px 38px #182f6426;border-radius:20px;padding:17px;overflow-wrap:anywhere}
.sheet{overflow:auto}
.tip{width:max-content;max-width:min(300px,85vw);pointer-events:none;overflow:auto;padding:10px 16px;border-radius:16px 16px 4px 16px}
.top,.stats,.skins,label{display:flex;align-items:center;gap:8px;justify-content:space-between}
.top strong{font-size:17px;margin-right:auto}
.close{font-size:23px;color:#56678e;padding:1px 10px}
.stats{background:linear-gradient(108deg,#e0f8f1,#eef1ff);padding:12px;color:#244471;border-radius:14px;flex-wrap:wrap;margin-top:9px;font-size:14px}
progress{width:100%;height:9px;accent-color:#1b9279}
.reminder{border-bottom:1px solid #e2e8f8;padding:13px 0}
p{color:#506382;margin:6px 0}
.link{color:#3154be;background:#edf2ff;font-weight:600;font-size:14px;padding:7px 12px;border-radius:10px;margin:3px}
small{display:block;color:#556987;font-size:12px;margin-top:12px}
.skins{margin:16px 0}
.skins button{display:grid;justify-items:center;gap:4px;flex:1;border:2px solid #e3eafb;padding:9px;border-radius:14px}
.skins img{display:block;margin:auto;height:76px}
.skins [aria-pressed=true]{border-color:#4467dc;background:#eef4ff;color:#2544a1}
select{padding:8px;border-radius:10px;color:inherit}
@keyframes breathe{50%{transform:translateY(-4px)}}
@keyframes cheer{50%{transform:translateY(-9px) rotate(4deg)}}
@media(max-width:670px){.buddy{--size:58px}.buddy-icon{bottom:12px;right:12px}}

:global(body:has([data-studying="true"]) .buddy-icon){--size:40px;opacity:.65}
:global(body:has([data-studying="true"]) .buddy .tip){display:none}
@media(prefers-reduced-motion:reduce){.buddy-icon img{animation:none!important}}
</style>
