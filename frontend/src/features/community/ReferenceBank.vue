<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api, explain } from '../../api'

const props=defineProps<{review?:boolean}>()
const emit=defineEmits<{updated:[]}>()
interface Reference {
  id:string;course:string;checks:number;checked:boolean;own:boolean
  card:{origin:string;stem:string;answer:string}
}
const list=ref<Reference[]>([])
const busy=ref(false)
const error=ref('')
const keyword=ref('')
const filtered=computed(()=>list.value.filter(q=>(q.course+q.card.stem).toLowerCase().includes(keyword.value.toLowerCase())))
async function refresh(action?:()=>Promise<void>){
  if(busy.value)return
  busy.value=true
  error.value=''
  try {
    if(action){ await action(); emit('updated') }
    list.value=await api<Reference[]>('/community/questions?check='+!!props.review)
  } catch(e) {error.value=explain(e)}
  finally{busy.value=false}
}
function vote(q:Reference){
  if(confirm('我已独立核对题干、答案和来源，确认适合该课程。提交核对记录？'))
    refresh(()=>api('/community/questions/'+q.id+'/check','PUT'))
}
function report(q:Reference){
  const reason=prompt('请指出题干或答案的问题。提交后该题将暂停公开，等待复核。')?.trim()
  if(reason)refresh(()=>api('/community/posts/'+q.id+'/report','POST',{reason:reason.slice(0,300)}))
}
onMounted(()=>refresh())
</script>
<template>
  <section class="surface bank">
    <h2>{{ review?'公共题卡核验':'公共参考题库' }}</h2>
    <p>{{ review?'仅显示作者同意投稿的题目。须由两位不同的平台审核员独立核对。':'仅展示已加入预置课的双人核对题卡。自测不计入成绩。' }}</p>
    <input type="search" v-model.trim="keyword" maxlength="80" placeholder="搜索课程或题干"/>
    <button class="text-action" :disabled="busy" @click="refresh()">刷新题库</button>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="!busy&&!filtered.length">暂无匹配题卡。</p>
    <article v-for="q in filtered" :key="q.id">
      <small>{{ q.course }} · {{ q.card.origin }} · {{ review?'已核对 '+q.checks+'/2':'团队已核对' }}</small>
      <h3>{{ q.card.stem }}</h3>
      <textarea v-if="!review" placeholder="尝试回答，仅在此页显示" rows="2" maxlength="2000"/>
      <details :open="review"><summary>参考答案</summary><p>{{ q.card.answer }}</p></details>
      <button v-if="review" class="button-secondary" :disabled="q.checked||busy" @click="vote(q)">{{ q.checked?'你已核对':'确认核对' }}</button>
      <button v-if="!q.own" class="text-action" :disabled="busy" @click="report(q)">报告错误</button>
    </article>
  </section>
</template>
<style scoped>
article {border-top:1px solid var(--color-rule);padding-block:1rem;overflow-wrap:anywhere}
article p,h3 {white-space:pre-wrap}
small {color:var(--color-muted)}
textarea {width:100%; margin-block:.75rem}
summary {color:var(--color-accent)}
</style>
