<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { readOccupiedTimes, type OccupiedTime } from './api'
import type { PlanTask } from './types'
import { WEEKDAYS } from './format'
import { shanghaiMonday, shiftDate } from '../reports/dates'

const props = defineProps<{ courseId?: string; weekStart?: string; refresh?: number; currentTasks?: PlanTask[]; courseTitle?: string; preview?: boolean }>()
const selected = ref(shanghaiMonday())
const week = computed(() => props.weekStart ?? selected.value)
const days = computed(() => week.value ? WEEKDAYS.map((label, i) => ({ label, date: shiftDate(week.value, i) })) : [])
const slots = ref<OccupiedTime[]>([])
const retry = ref(0)
const state = ref<'loading' | 'ready' | 'error'>('loading')
watch([week, () => props.courseId, () => props.refresh, retry], async (_, __, cleanup) => {
  const controller = new AbortController()
  cleanup(() => controller.abort())
  slots.value = []
  state.value = 'loading'
  if (!week.value) return
  try {
    const data = await readOccupiedTimes(props.courseId, week.value, controller.signal)
    if (!controller.signal.aborted) {
      slots.value = data
      state.value = 'ready'
    }
  } catch {
    if (!controller.signal.aborted) state.value = 'error'
  }
}, { immediate: true })

// Group by the actual starting time so short, adjacent and overlapping legacy tasks are all visible.
const rows = computed(() => {
  const current = (props.currentTasks ?? [])
    .filter(task => days.value.some(day => day.date === task.date))
    .map(task => ({ ...task, courseTitle: props.courseTitle ?? '本课', current: true }))
  const byTime = new Map<string, Map<string, (OccupiedTime & { current?: boolean })[]>>()
  for (const slot of [...slots.value, ...current]) {
    const byDay = byTime.get(slot.start) ?? new Map<string, (OccupiedTime & { current?: boolean })[]>()
    const entries = byDay.get(slot.date) ?? []
    entries.push(slot)
    byDay.set(slot.date, entries)
    byTime.set(slot.start, byDay)
  }
  return [...byTime.entries()].sort(([a], [b]) => a.localeCompare(b))
})
function color(title: string) {
  let hash = 0
  for (const char of title) hash = (hash * 31 + char.charCodeAt(0)) >>> 0
  return String(hash % 360)
}
</script>

<template>
  <section class="calendar" :aria-label="courseId ? '本周学习计划' : '总学习计划'">
    <header>
      <component :is="courseId ? 'h3' : 'h1'">{{ courseId ? '本周学习计划' : '总学习计划' }}</component>
      <p v-if="week">{{ week }} 至 {{ days[6]?.date }} · {{ preview ? '本课草案预览' : '已确认任务' }}</p>
      <nav v-if="!courseId" aria-label="选择课表周">
        <button type="button" @click="selected = shiftDate(selected, -7)">上一周</button>
        <button type="button" @click="selected = shanghaiMonday()">本周</button>
        <button type="button" @click="selected = shiftDate(selected, 7)">下一周</button>
      </nav>
    </header>
    <p v-if="!week">请选择计划周。</p>
    <p v-else-if="state === 'loading'" role="status">正在读取课表…</p>
    <p v-else-if="state === 'error'" role="alert">课表读取失败。<button type="button" @click="retry++">重试</button></p>
    <div v-else class="scroll" tabindex="0" role="region" aria-label="七天学习课表，可横向滚动">
      <table>
        <thead><tr>
          <th scope="col">开始</th>
          <th v-for="day in days" :key="day.date" scope="col">{{ day.label }}<small>{{ day.date.slice(5) }}</small></th>
        </tr></thead>
        <tbody>
          <tr v-if="!rows.length"><td colspan="8" class="empty">{{ preview ? '本周暂无排入的任务' : '本周还没有已确认的学习计划' }}</td></tr>
          <tr v-for="[start, byDay] in rows" :key="start">
            <th scope="row">{{ start }}</th>
            <td v-for="day in days" :key="day.date">
              <article v-for="(slot, i) in byDay.get(day.date)" :key="i" :style="{ '--hue': color(slot.courseTitle) }">
                <b>{{ slot.courseTitle }}</b><small v-if="slot.current">{{ preview ? '本课 · 草案' : '本课 · 已确认' }}</small><span>{{ slot.start }}–{{ slot.end }}</span>{{ slot.topic }}
              </article>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.calendar { min-width: 0; background: white; border: 1px solid var(--color-rule); border-radius: 16px; overflow: hidden; }
header { padding: 1rem 1.2rem; }
h1, h3 { margin: 0; }
p { margin: .4rem 0; color: var(--color-muted); }
.calendar > p { padding: 0 1.2rem 1rem; }
nav { display: flex; gap: .5rem; margin-top: .8rem; }
button { background: var(--color-accent-wash); color: var(--color-accent); padding: .35rem .75rem; }
.scroll { overflow: auto; max-height: 68vh; }
table { width: 100%; min-width: 37rem; border-spacing: 0; table-layout: fixed; font-size: .82rem; }
th, td { padding: .3rem; border-top: 1px solid var(--color-rule); border-right: 1px solid var(--color-rule); vertical-align: top; }
th { background: var(--color-page); font-variant-numeric: tabular-nums; }
thead th { position: sticky; top: 0; z-index: 1; }
th:first-child { width: 3.4rem; }
small, article span { display: block; font-size: .72rem; font-variant-numeric: tabular-nums; }
article { border-left: 3px solid hsl(var(--hue) 45% 40%); background: hsl(var(--hue) 52% 94%); padding: .4rem; border-radius: 4px; overflow-wrap: anywhere; }
article + article { margin-top: .25rem; }
.empty { padding: 2rem; text-align: center; color: var(--color-muted); }
</style>
