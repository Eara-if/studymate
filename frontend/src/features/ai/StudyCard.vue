<script setup lang="ts">
import { computed, ref } from 'vue'
import Icon from '../../Icon.vue'
import { questionTypes, type Card, type Material } from './types'
import { api, explain } from '../../api'

const props = defineProps<{ card:Card; materials:Material[]; practice:boolean }>()
const emit = defineEmits<{ changed:[updated:Card] }>()
const feedback = {helpful:'有帮助',unhelpful:'没帮助',incorrect:'答案有误'}
const citations=computed(()=>{
  const pages=new Map<string,Card['sourceRefs'][number]>()
  for(const ref of props.card.sourceRefs) {
    pages.set(ref.materialVersionId+':'+ref.location,ref)
  }
  return [...pages.values()]
})
const answer = computed(()=>{
  const value = props.card.answerOrPoints
  if (typeof value==='boolean') return value?'正确':'错误'
  return Array.isArray(value)?value.join('\n'):value || props.card.text
})
const visible = ref(!props.practice)
const attempt = ref('')
const busy = ref(false)
const error = ref('')
const page = ref('')
const current = ref('')
function material(id:string) {
  return props.materials.find(m=>m.materialVersionId===id)
}
async function showSource(version:string,location:string) {
  const source = material(version)
  const key = version+location
  error.value = page.value = ''
  if (current.value===key) { current.value=''; return }
  if (!source) { error.value='来源已不可用。'; return }
  busy.value = true
  try {
    const base = source.materialId === 'catalog' ? '/ai/catalog/'+source.courseId+'/'+version
      : '/courses/'+source.courseId+'/materials/'+source.materialId+'/versions/'+version
    page.value = (await api<{text:string}>(base+'/pages/'+location.split(':')[1])).text
    current.value = key
  } catch(e) { error.value=explain(e) }
  finally { busy.value=false }
}
async function mark(body: {saved?:boolean; feedback?:string}) {
  if (busy.value) return
  busy.value=true
  error.value=''
  try {
    const c=props.card
    emit('changed', await api<Card>('/ai/jobs/'+c.jobId+'/items/'+c.id,'PUT',body))
  } catch(e) { error.value=explain(e) }
  finally { busy.value=false }
}
</script>
<template>
  <article class="surface">
    <small>{{ card.demo?'本地演示 · 示例内容':'AI 生成 · 待核对' }}{{ card.feedback==='incorrect'?' · 已标记有误，已移出练习':'' }}</small>
    <h3><span v-if="card.type && questionTypes[card.type]">【{{ questionTypes[card.type] }}】</span>{{ card.stem || card.question || '资料解读' }}</h3>
    <ol v-if="card.options?.length" type="A"><li v-for="choice in card.options" :key="choice">{{ choice }}</li></ol>
    <template v-if="practice">
      <textarea v-model="attempt" aria-label="我的答案" placeholder="先试着回答，草稿仅在当前页面显示" rows="2" maxlength="2000"/>
      <button class="button-secondary" @click="visible=!visible">{{ visible?'收起答案':'查看参考答案' }}</button>
    </template>
    <template v-if="visible">
      <p class="answer">{{ answer }}</p>
      <div class="actions">
        <button class="text-action" v-for="s in citations" :key="s.materialVersionId+':'+s.location" :disabled="busy" :aria-expanded="current===s.materialVersionId+s.location" @click="showSource(s.materialVersionId,s.location)">
          <Icon name="book" :size="16"/>{{ material(s.materialVersionId)?.name || '资料' }} · 第 {{ s.location.split(':')[1] }} {{ s.location.startsWith('slide:')?'张':'页' }}
        </button>
      </div>
      <p v-if="page" class="excerpt">{{ page }}</p>
      <div class="actions">
        <span>对你有帮助吗？</span>
        <button v-for="(name,key) in feedback" :key="key" :aria-pressed="card.feedback===key" :disabled="busy" @click="mark({feedback:key})">{{ name }}</button>
      </div>
    </template>
    <button v-if="card.stem || card.question" class="text-action" :disabled="busy || card.feedback==='incorrect'" @click="mark({saved:!card.saved})">
      <Icon :name="card.saved?'trash':'plus'" :size="16"/>{{ card.saved?'移出个人题库':'加入个人题库' }}
    </button>
    <p v-if="error" role="alert">{{ error }}</p>
  </article>
</template>
<style scoped>
article { margin-top:1rem; overflow-wrap:anywhere; }
small { color:#785210; background:#fff3ce; padding:.32rem .65rem; border-radius:1rem; }
h3 { margin:1rem 0; }
.actions { display:flex; gap:.35rem; flex-wrap:wrap; align-items:center; margin-block:.55rem; font-size:.9rem; }
.actions button { font-weight:550; color:var(--color-muted); overflow-wrap:anywhere; min-width:0; }
.actions button:hover,.actions button[aria-pressed=true] { background:var(--color-accent-wash); color:var(--color-accent); }
textarea { width:100%; margin-bottom:.6rem; }
.answer,.excerpt { white-space:pre-wrap; line-height:1.85; }
.excerpt { background:#f3f7fd; padding:1rem; max-height:18rem; overflow:auto; border-left:3px solid var(--color-accent); }
</style>
