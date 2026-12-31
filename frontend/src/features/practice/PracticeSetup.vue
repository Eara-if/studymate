<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { recommend } from './recommend'
import Icon from '../../shared/Icon.vue'
import VerificationBadge from './VerificationBadge.vue'
import { labels, sourceLabel, verification, type Kind, type Question } from './question'

const props = defineProps<{ questions: Question[]; practiceCount:number; pending:string[] }>()
defineEmits<{ start: [ids: string[]] }>()
const kinds = (Object.keys(labels) as Kind[]).filter(k => props.questions.some(q => q.type === k))
const topics = computed(() => [...new Set(props.questions.map(q => q.topic))])
const years = computed(() => [...new Set(props.questions.flatMap(q => q.source?.year ? [q.source.year] : []))]
  .sort((a, b) => b - a))
const year = ref<number | ''>('')
const chosenTopics = ref([...topics.value])
const chosenKinds = ref([...kinds])
const archive = ref(false)
const picked = ref<string[]>([])
const smart = ref(false)
const count = ref<number | string>(props.practiceCount)
watch(() => props.practiceCount, n => { count.value = n })
const valid = computed(() => Number.isSafeInteger(count.value) && Number(count.value) > 0)
function reset() {
  archive.value = false
  picked.value = []
  year.value = ''
  smart.value = false
  chosenTopics.value = [...topics.value]
  chosenKinds.value = [...kinds]
  count.value = props.practiceCount
}
const available = computed(() => props.questions.filter(q => !q.completedAttemptId && !q.paused && !props.pending.includes(q.questionVersionId)
  && (!year.value || q.source?.year === year.value)
  && chosenKinds.value.includes(q.type)))
const topicCounts = computed(() => {
  const counts = new Map<string, number>()
  for (const q of available.value) counts.set(q.topic, (counts.get(q.topic) ?? 0) + 1)
  return counts
})
const pool = computed(() => available.value.filter(q => chosenTopics.value.includes(q.topic)))
const selected = computed(() => {
  if (!smart.value) return props.questions.filter(q => picked.value.includes(q.questionVersionId) && !q.paused && !props.pending.includes(q.questionVersionId))
  if (!valid.value) return []
  return recommend(pool.value, Number(count.value), 'adaptive')
})
const breakdown = computed(() => kinds.map(type => ({
  type, total: selected.value.filter(q => q.type === type).length,
})).filter(row => row.total))
const statusCounts = computed(() => {
  const counts = new Map<string, number>()
  for (const q of selected.value) counts.set(verification(q), (counts.get(verification(q)) ?? 0) + 1)
  return [...counts].map(([name,n]) => name + ' ' + n + ' 题').join(' · ')
})
</script>

<template>
  <div class="setup">
    <div class="configuration">
      <div class="amount">
        <button :aria-pressed="!smart" @click="smart=false">自主选题</button>
        <button :aria-pressed="smart" @click="smart=true; picked=[]">智能推荐</button>
      </div>
      <p v-if="smart">优先选到期、近期表现较弱的知识点，兼顾新题与不同考点。记录不足时按到期和多样性选题。</p>
      <div v-if="years.length" class="amount">
        <label>试卷年份
          <select v-model="year">
            <option value="">全部年份</option>
            <option v-for="y in years" :key="y" :value="y">{{ y }} 年</option>
          </select>
        </label>
        <small>考点改编 · 符合条件 {{ pool.length }} / {{ questions.length }} 题</small>
      </div>
      <fieldset v-for="part in (['topic','kind'] as const)" :key="part">
        <legend>{{ part === 'topic' ? '知识点' : '题型' }} <small>可多选</small></legend>
        <div v-if="part === 'topic'" class="options">
          <label v-for="t in topics" :key="t"><input type="checkbox" v-model="chosenTopics" :value="t"/>{{ t }}
            <small v-if="years.length">{{ topicCounts.get(t) ?? 0 }} 题</small>
          </label>
        </div>
        <div v-else class="options">
          <label v-for="k in kinds" :key="k"><input type="checkbox" v-model="chosenKinds" :value="k"/>{{ labels[k] }}</label>
        </div>
      </fieldset>
      <div v-if="!smart" class="bank">
        <div class="amount">
          <button :aria-pressed="!archive" @click="archive=false; picked=[]">未做 · {{ questions.filter(q=>!q.completedAttemptId).length }}</button>
          <button :aria-pressed="archive" @click="archive=true; picked=[]">已完成 · {{ questions.filter(q=>q.completedAttemptId).length }}</button>
        </div>
        <label v-for="q in questions.filter(q => !!q.completedAttemptId===archive && (!year || q.source?.year===year) && chosenKinds.includes(q.type) && chosenTopics.includes(q.topic))" :key="q.questionVersionId">
          <input type="checkbox" v-model="picked" :value="q.questionVersionId" :disabled="q.paused || pending.includes(q.questionVersionId)"/>
          <span><small>{{ labels[q.type] }} · {{ q.topic }} {{ q.paused?' · 已暂停':pending.includes(q.questionVersionId)?' · 待做':'' }}</small><br>{{ q.stem }}</span>
        </label>
      </div>
      <div v-else class="amount">
        <label>练习题量 <input type="number" min="1" step="1" v-model.number="count" :aria-invalid="!valid" /></label>
        <button v-for="n in [5,10,15]" :key="n" :aria-pressed="n===count" @click="count=n">{{ n }} 题</button>
      </div>
    </div>
    <div class="preview">
      <div role="status">
        <div class="total"><Icon name="book"/>本组 {{ selected.length }} 题</div>
        <div class="bar" aria-hidden="true">
          <span v-for="r in breakdown" :key="r.type" :class="r.type" :style="{ flex:r.total }"></span>
        </div>
        <div class="legend">
          <span v-for="r in breakdown" :key="r.type"><i :class="r.type"></i>{{ labels[r.type] }} {{ r.total }}</span>
        </div>
        <small>{{ statusCounts }}</small>
        <ul v-if="smart && selected.length">
          <li v-for="topic in new Set(selected.map(q=>q.topic))" :key="topic">
            {{ topic }} · {{ selected.filter(q=>q.topic===topic).length }} 题
            · {{ selected.find(q=>q.topic===topic)?.hint }}
          </li>
        </ul>
        <p v-if="smart && !valid">请输入大于零的整数。</p>
        <p v-else-if="!chosenTopics.length || !chosenKinds.length">请至少选择一个知识点和一种题型。</p>
        <p v-else-if="!smart && !selected.length">请勾选想做的题目。</p>
        <p v-else-if="!selected.length">当前组合没有可用题目，请调整选择。</p>
        <p v-else-if="smart && selected.length < Number(count)">不足 {{ count }} 题，可以按实际题量开始。</p>
        <p v-if="selected.some(q => q.recent)">含近 24 小时练过的题目。</p>
      </div>
      <div class="actions">
        <button class="button-primary" :disabled="!selected.length" @click="$emit('start',selected.map(q=>q.questionVersionId))">{{ !smart && archive ? '重做所选题目' : '开始练习' }} <Icon name="go" :size="17"/></button>
        <button class="text-action" @click="reset">恢复默认</button>
      </div>
    </div>
  </div>
  <details v-if="selected.length"><summary>查看题目来源</summary>
    <p v-for="(q,i) in selected" :key="q.questionVersionId">{{ i+1 }} · {{ q.topic }} · {{ sourceLabel(q.source) }}
      <VerificationBadge :question="q"/></p>
  </details>
</template>

<style scoped>
.setup { display:grid; grid-template-columns: 1.6fr minmax(18rem,1fr); gap:1.25rem; }
.bank { max-height:32rem; overflow:auto; overflow-wrap:anywhere; }
.bank label { display:flex; gap:.7rem; padding:.8rem 0; border-bottom:1px solid var(--color-rule); cursor:pointer; }
.bank input { flex:none; width:1rem; height:1rem; }
.configuration { display:grid; gap:1rem; }
fieldset { border:0; padding:0; margin:0; }
legend { padding:0; margin-bottom:.4rem; font-weight:650; }
small { color:var(--color-muted); font-weight:400; }
.options,.amount,.actions,.legend { display:flex; flex-wrap:wrap; align-items:center; gap:.5rem; }
.options label { border:1px solid var(--color-rule); border-radius:12px; display:flex; gap:.4rem; align-items:center;
  padding:.35rem .72rem; min-height:44px; cursor:pointer; font-size:.94rem; }
.options label:has(:checked),.amount [aria-pressed=true] { background:var(--color-accent-wash); color:var(--color-accent); border-color:var(--color-field); }
.options input { width:1rem; height:1rem; margin:0; }
.amount input { width:5rem; }
.amount select { width:auto; margin-left:.35rem; }
.amount label { font-weight:650; }
.amount button { font-size:.9rem; padding-inline:.55rem; }
.preview { display:flex; flex-direction:column; justify-content:space-between; gap:.8rem; background:var(--color-page);
  border-radius:16px; padding:1.1rem; }
.total { display:flex; align-items:center; gap:.55rem; font-size:1.18rem; font-weight:700; }
.total svg { color:var(--color-accent); }
.bar { display:flex; gap:3px; border-radius:8px; overflow:hidden; margin:.8rem 0; height:9px; }
.legend { font-size:.89rem; margin-bottom:.6rem; column-gap:.85rem; }
.legend i { display:inline-block; width:.55rem; height:.55rem; margin-right:.35rem; border-radius:50%; }
.single { background:var(--color-accent); }
.multiple { background:var(--practice-teal); }
.fill { background:var(--practice-amber); }
.trueFalse { background:var(--practice-purple); }
.short { background:var(--practice-coral); }
p { font-size:.9rem; margin:.35rem 0; }
summary { cursor:pointer; color:var(--color-accent); font-weight:650; }
@media(max-width:840px){ .setup { grid-template-columns:minmax(0,1fr); } }
@media(max-width:480px){
  .amount { display:grid; grid-template-columns:repeat(3,1fr); }
  .amount label { grid-column:1 / -1; display:flex; justify-content:space-between; align-items:center; }
  .amount small { grid-column:1 / -1; }
  .amount input { width:55%; }
  .amount button { border-color:var(--color-rule); }
}
</style>
