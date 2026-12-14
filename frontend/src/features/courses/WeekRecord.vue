<script setup lang="ts">
import { onMounted, ref } from 'vue'
import Icon from '../../Icon.vue'
import { api, explain } from '../../api'

interface Score { earned:number; maximum:number; percent:number | null; correct:number }
interface Week {
  weekStart:string; weekEnd:string; dataRevision:number; ruleVersion:string
  verified:Score; reference:Score; assessments:Record<string,number>; unassessed:number
  skipped:number; redos:number; due:number; completed:number
}

const props = defineProps<{ courseId:string }>()
defineEmits<{ planning:[]; review:[] }>()
const week = ref<Week>()
const error = ref('')
const scores = { verified:'已核对客观题', reference:'AI 参考分' }
async function load() {
  error.value = ''
  try { week.value = await api<Week>('/practice/week?' + new URLSearchParams({courseId:props.courseId})) }
  catch (cause) { error.value = explain(cause) }
}
onMounted(load)
</script>

<template>
  <section class="surface week" aria-labelledby="week-title">
    <h2 id="week-title" tabindex="-1"><Icon name="grid"/> 本周记录</h2>
    <p v-if="error" role="alert">{{ error }} <button class="text-action" @click="load">重新加载</button></p>
    <p v-else-if="!week" role="status">读取本周练习与复习记录…</p>
    <template v-else>
      <small>{{ week.weekStart }} 至 {{ week.weekEnd }} · 北京时间</small>
      <div class="stats">
        <article v-for="(name,k) in scores" :key="k" :class="k">
          <h3>{{ name }}</h3>
          <strong>{{ week[k].percent == null ? '暂无作答' : week[k].percent + '%' }}</strong>
          <p v-if="week[k].maximum">得分 {{ week[k].earned }} / {{ week[k].maximum }} · 全对 {{ week[k].correct }} 题</p>
        </article>
        <article class="reviews">
          <h3>原定本周复习</h3>
          <strong>{{ week.due ? Math.round(week.completed / week.due * 1000)/10 + '%' : '不适用' }}</strong>
          <p>已完成 {{ week.completed }} / {{ week.due }} 项</p>
        </article>
      </div>
      <h3>简答自评</h3>
      <div class="row">
        <span v-for="(n, label) in week.assessments" :key="label">{{ label }} {{ n }}</span>
        <span>未自评 {{ week.unassessed }}</span>
      </div>
      <p>首次跳过 {{ week.skipped }} 题 · 重做 {{ week.redos }} 次</p>
      <small>重做单列，已暂停的题目不计入得分。推迟和忽略仍按原定复习日统计。</small>
      <div class="row">
        <button class="button-primary" @click="$emit('planning')">打开学习计划 <Icon name="go"/></button>
        <button class="button-secondary" @click="$emit('review')">查看错题复习</button>
      </div>
      <small>数据版本 {{ week.dataRevision }} · {{ week.ruleVersion }}</small>
    </template>
  </section>
</template>

<style scoped>
.week { display:grid; gap:1rem; }
.stats { display:grid; gap:1rem; grid-template-columns:repeat(auto-fit,minmax(min(100%,14rem),1fr)); }
article { padding:1.2rem; border-radius:16px; }
.verified { color:var(--color-accent); background:var(--color-accent-wash); }
.reference { color:var(--practice-brown); background:var(--practice-warm); }
.reviews { color:var(--practice-green); background:var(--practice-mint); }
strong { display:block; font-size:1.75rem; margin:.4rem 0; }
h3 { font-size:1rem; }
p { margin:0; }
small { color:var(--color-muted); }
.row { display:flex; flex-wrap:wrap; gap:.65rem; }
.row span { background:var(--color-page); padding:.45rem .8rem; border-radius:10px; }
</style>
