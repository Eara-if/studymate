<script setup lang="ts">
import { ref, watch } from 'vue'
import { api, explain } from '../../shared/api'
import QuestionInput from '../practice/QuestionInput.vue'
import { cleanAnswer, emptyAnswer, hasAnswer, type Question, type Answer } from '../practice/question'
import StudyCard from '../ai/StudyCard.vue'
import type { Card, Material } from '../ai/types'

const props = defineProps<{courseId:string; topic:string; activity:'learn'|'exercise'|'review'; expanded?:boolean}>()
interface Resources {
  practiceId:string|null
  questions:Question[]
  cards:Card[]
  readings:{title:string;page:string;text:string;url:string|null}[]
}
const opened = ref(!!props.expanded)
const data = ref<Resources>()
const sources = ref<Material[]>([])
const error = ref('')
const retry = ref(0)
const answers = ref<Record<string,Answer>>({})
const receipts = ref<Record<string,string>>({})
const submitting = ref<Record<string,boolean>>({})
const submissions = new Map<string,string>()
watch([opened, () => props.courseId, () => props.topic, () => props.activity, retry], async (_,__,cleanup) => {
  if (!opened.value) return
  let live = true
  cleanup(()=>{live=false})
  error.value=''
  data.value=undefined
  try {
    const base='/courses/'+encodeURIComponent(props.courseId)
    const result=await api<Resources>(base+'/plan-resources?'+new URLSearchParams({topic:props.topic,activity:props.activity}))
    if (!live) return
    if(result.cards.length){
      const path=result.cards.some(c=>c.sourceRefs.some(r=>r.materialVersionId.startsWith('catalog-')))
        ? '/ai/catalog/'+encodeURIComponent(props.courseId) : base+'/materials'
      const list=await api<Material[]>(path)
      if(!live)return
      sources.value=list.map(m=>({...m,courseId:props.courseId}))
    }
    for(const q of result.questions) answers.value[q.questionVersionId] ??= emptyAnswer(q)
    data.value=result
  } catch(e){if(live)error.value=explain(e)}
},{immediate:true})

async function submit(q:Question){
  const id=q.questionVersionId
  if(submitting.value[id] || receipts.value[id])return
  submitting.value[id]=true
  error.value=''
  try {
    const answer=cleanAnswer(answers.value[id])
    const key=JSON.stringify([id,answer])
    if(!submissions.has(key))submissions.set(key,crypto.randomUUID())
    const r=await api<{score:number|null}>('/practice/submissions','POST',{
      courseId:props.courseId,practiceId:data.value?.practiceId,questionVersionId:id,answer,submissionId:submissions.get(key)
    })
    receipts.value[id]=r.score===null?'已提交，可到课程练习查看记录。':r.score===1?'回答正确':r.score===0?'回答错误':'部分正确'
  }catch(e){error.value=explain(e)}finally{submitting.value[id]=false}
}
</script>

<template>
  <details :open="opened" @toggle="opened=($event.currentTarget as HTMLDetailsElement).open">
    <summary>{{ activity==='exercise'?'做题 · 关联题目':activity==='review'?'复习 · 关联资料':'学新课 · 关联资料' }}</summary>
    <p v-if="error" role="alert">{{error}} <button type="button" @click="retry++">重试</button></p>
    <p v-else-if="opened && !data" role="status">正在查找「{{topic}}」…</p>
    <template v-if="data">
      <p v-if="!data.questions.length && !data.cards.length && !data.readings.length">本课程暂无与「{{topic}}」匹配的{{activity==='exercise'?'题目':'资料'}}。</p>
      <div v-for="r in data.readings" :key="r.title+r.page+r.url">
        <strong>{{r.title}} · 第 {{r.page}} 页</strong><p>{{r.text}}</p>
        <a v-if="r.url" :href="r.url" target="_blank" rel="noopener">打开原资料</a>
      </div>
      <div v-for="q in data.questions" :key="q.questionVersionId">
        <QuestionInput :question="q" v-model="answers[q.questionVersionId]" :disabled="!!receipts[q.questionVersionId] || submitting[q.questionVersionId]"/>
        <button v-if="!receipts[q.questionVersionId]" type="button" :disabled="submitting[q.questionVersionId] || !hasAnswer(answers[q.questionVersionId])" @click="submit(q)">提交答案</button>
        <p v-else role="status">{{receipts[q.questionVersionId]}}</p>
      </div>
      <StudyCard v-for="(c,i) in data.cards" :key="c.id" :card="c" :materials="sources" practice @changed="data.cards[i]=$event"/>
    </template>
  </details>
</template>
<style scoped>
details {margin-block:.4rem; min-width:0; overflow-wrap:anywhere}
summary,a,button {color:var(--color-accent)}
summary {cursor:pointer}
details>div {margin-block:.7rem}
</style>
