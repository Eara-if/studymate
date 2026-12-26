<script setup lang="ts">
import { onMounted, ref } from 'vue'
import Icon from '../../Icon.vue'
import { api, explain } from '../../api'

interface Score { earned:number; possible:number; percent:number | null; correct:number }
interface Week {
  aggregateId:string; version:number; weekStart:string; weekEnd:string; dataRevision:number; ruleVersion:string
  verified:Score; reference:Score; assessments:Record<string,number>; unassessed:number
  skipped:number; redone:number; review:{due:number;completed:number}
  attempts:{category:string;redoOf:string|null;selfAssessment:string|null}[]
  adjustments:{topic:string;kind:string}[]; trend:{changePoints:number|null}
}

interface Totals {
  verified: Pick<Score, 'percent' | 'possible' | 'earned'>
  reference: Pick<Score, 'percent' | 'possible' | 'earned'>
  review: { completed: number; due: number }
  selfAssessments: number
  skipped: number
  redone: number
}
interface Overview {
  weekStart: string
  weekEnd: string
  totals: Totals
  courses: (Totals & { courseId: string; title: string })[]
}
const overview = ref<Overview>()
const overviewError = ref('')
async function loadOverview(start: string) {
  overviewError.value = ''
  try {
    overview.value = await api<Overview>('/reports/overview?' + new URLSearchParams({ weekStart: start }))
  } catch (cause) { overviewError.value = explain(cause) }
}

const props = defineProps<{ courseId:string }>()
defineEmits<{ planning:[]; report:[id:string]; review:[] }>()
const week = ref<Week>()
const error = ref('')
const scores = { verified:'已核对客观题', reference:'AI 参考分' }
async function load() {
  error.value = ''
  try {
    const data = await api<Week>('/reports/weekly?' + new URLSearchParams({courseId:props.courseId}))
    data.assessments = {'掌握':0,'部分掌握':0,'需要复习':0}
    data.unassessed = 0
    for (const a of data.attempts) {
      if (a.category !== 'selfAssessment' || a.redoOf) continue
      if (a.selfAssessment) data.assessments[a.selfAssessment]++
      else data.unassessed++
    }
    week.value = data
    void loadOverview(data.weekStart)
  }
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
      <section aria-label="全课程总周报">
        <h3>全课程总周报</h3>
        <p v-if="overviewError" role="alert">{{ overviewError }} <button class="text-action" @click="loadOverview(week.weekStart)">重试</button></p>
        <p v-else-if="!overview" role="status">正在汇总各课记录…</p>
        <template v-else>
          <div class="stats">
            <article v-for="(name,k) in scores" :key="k" :class="k">
              <h3>{{ name }}</h3>
              <strong>{{ overview.totals[k].percent == null ? '暂无作答' : overview.totals[k].percent + '%' }}</strong>
              <p>合计得分 {{ overview.totals[k].earned }} / {{ overview.totals[k].possible }}</p>
            </article>
            <article class="reviews"><h3>原定本周复习</h3><strong>{{ overview.totals.review.completed }} / {{ overview.totals.review.due }}</strong><p>已完成 / 应复习</p></article>
          </div>
          <p>简答自评 {{ overview.totals.selfAssessments }} 题 · 首次跳过 {{ overview.totals.skipped }} 题 · 重做 {{ overview.totals.redone }} 次</p>
          <details><summary>各课程明细（{{ overview.courses.length }} 门）</summary>
            <ul><li v-for="course in overview.courses" :key="course.courseId">{{ course.title }} · 客观题得分 {{ course.verified.earned }} / {{ course.verified.possible }} · 复习完成 {{ course.review.completed }} / {{ course.review.due }}</li></ul>
          </details>
        </template>
      </section>
      <h3>当前课程周报</h3>
      <div class="stats">
        <article v-for="(name,k) in scores" :key="k" :class="k">
          <h3>{{ name }}</h3>
          <strong>{{ week[k].percent == null ? '暂无作答' : week[k].percent + '%' }}</strong>
          <p v-if="week[k].possible">得分 {{ week[k].earned }} / {{ week[k].possible }} · 全对 {{ week[k].correct }} 题</p>
        </article>
        <article class="reviews">
          <h3>原定本周复习</h3>
          <strong>{{ week.review.due ? Math.round(week.review.completed / week.review.due * 1000)/10 + '%' : '不适用' }}</strong>
          <p>已完成 {{ week.review.completed }} / {{ week.review.due }} 项</p>
        </article>
      </div>
      <h3>简答自评</h3>
      <div class="row">
        <span v-for="(n, label) in week.assessments" :key="label">{{ label }} {{ n }}</span>
        <span>未自评 {{ week.unassessed }}</span>
      </div>
      <p>首次跳过 {{ week.skipped }} 题 · 重做 {{ week.redone }} 次</p>
      <small>重做单列，已暂停的题目不计入得分。推迟和忽略仍按原定复习日统计。</small>
      <article class="verified">
        <h3>下周建议 · 周报第 {{week.version}} 版</h3>
        <p>{{ week.trend.changePoints == null ? '相邻两周样本不足，暂不比较。' : '与上周相比变化 '+week.trend.changePoints+' 个百分点' }}</p>
        <ul v-if="week.adjustments.length"><li v-for="(item,i) in week.adjustments" :key="i">{{item.kind==='review'?'到期复习':'加强练习'}} · {{item.topic}}</li></ul>
        <p v-else>当前没有额外建议，可以自行安排下周学习。</p>
        <button class="button-primary" @click="$emit('report',week.aggregateId)">用周报规划下周 <Icon name="go"/></button>
      </article>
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
