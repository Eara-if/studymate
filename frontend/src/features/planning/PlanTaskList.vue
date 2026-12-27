<script setup lang="ts">
import { computed, useId } from 'vue'

import TaskResources from './TaskResources.vue'
import { KIND_LABEL, minutesLabel, weekdayOf } from './format'
import type { PlanTask, UncoveredTask } from './types'
import { useCompanion } from '../companion/state'
const {data, saving, toggle, error, refresh} = useCompanion()
const marks = computed(()=>data.value?.tasks.filter(t=>t.version===props.version) ?? [])
const counted = computed(()=>marks.value.filter(t=>t.state!=='inactive'))
const finished = computed(()=>counted.value.filter(t=>t.state==='done').length)
type Row = PlanTask & { position:number }

const props = defineProps<{
  courseId?:string
  tasks: PlanTask[]
  uncovered?: UncoveredTask[]
  title?: string
  version?: number | null
}>()

const titleId = useId()
const grouped = computed(() => {
  const groups: { date: string; tasks: Row[] }[] = []
  const ordered = props.tasks
    .map((task,position)=>({...task,position}))
    .sort((left, right) =>
      left.date === right.date
        ? left.start.localeCompare(right.start)
        : left.date.localeCompare(right.date),
    )
  for (const task of ordered) {
    const last = groups[groups.length - 1]
    if (last && last.date === task.date) {
      last.tasks.push(task)
    } else {
      groups.push({ date: task.date, tasks: [task] })
    }
  }
  return groups
})

const totalMinutes = computed(() =>
  props.tasks.reduce((sum, task) => sum + task.estimatedMinutes, 0),
)
</script>

<template>
  <section class="task-list" :aria-labelledby="titleId">
    <h3 :id="titleId">
      {{ title ?? '本周任务' }}
      <span class="summary">
        共 {{ tasks.length }} 项 · {{ minutesLabel(totalMinutes) }}
      </span>
    </h3>

    <div v-if="version && counted.length" class="completion">
      <span>已完成 {{ finished }} / {{ counted.length }}</span>
      <progress :max="counted.length" :value="finished" aria-label="在用计划完成进度" />
    </div>
    <p v-if="version && error" role="alert">{{ error }} <button @click="refresh">刷新进度</button></p>
    <p v-if="tasks.length === 0" class="empty">
      本周没有能排入的任务。可以补充可用时段，或减少学习范围。
    </p>

    <div v-for="group in grouped" :key="group.date" class="group">
      <h4>
        {{ group.date }}（{{ weekdayOf(group.date) }}）
        · {{ minutesLabel(group.tasks.reduce((sum, task) => sum + task.estimatedMinutes, 0)) }}
      </h4>
      <table>
        <thead>
          <tr>
            <th scope="col">时间</th>
            <th scope="col">类型</th>
            <th scope="col">内容</th>
            <th scope="col">预计</th>
            <th scope="col">安排理由</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="task in group.tasks" :key="task.position">
            <td class="time">{{ task.start }}–{{ task.end }}</td>
            <td class="kind">{{ KIND_LABEL[task.kind] }}</td>
            <td class="topic"><span>{{ task.topic }}</span>
              <TaskResources v-if="courseId" :key="courseId+task.topic+task.taskId" :course-id="courseId" :topic="task.topic"
                :activity="task.kind==='review'?'review':task.kind==='practice'?'exercise':task.activity || 'learn'" />
              <template v-for="mark in marks.filter(m=>m.index===task.position)" :key="mark.index">
                <small v-if="mark.linked">{{ mark.state==='inactive'?'已调整，不计进度':mark.state==='done'?'已复习':'请到错题复习完成' }}</small>
                <button v-else class="check" :aria-pressed="mark.state==='done'" :disabled="saving"
                  :aria-label="(mark.state==='done'?'撤销完成 ':'完成任务 ')+task.topic" @click="toggle(mark)">
                  {{ mark.state==='done'?'✓ 已完成 · 撤销':'标记完成' }}
                </button>
              </template>
            </td>
            <td class="duration">{{ minutesLabel(task.estimatedMinutes) }}</td>
            <td class="reason">
              {{ task.reason }}
              <span v-if="task.originalDueDate" class="due">
                原复习截止日 {{ task.originalDueDate }}
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="uncovered && uncovered.length" class="uncovered">
      <h4>本周未能覆盖（保留了原复习截止日）</h4>
      <ul>
        <li v-for="(item, index) in uncovered" :key="`${item.topic}-${index}`">
          <strong>{{ item.topic }}</strong>
          <span class="kind">{{ KIND_LABEL[item.kind] }}</span>
          <span v-if="item.originalDueDate"> · 原定 {{ item.originalDueDate }}</span>
          <span class="reason"> · {{ item.reason }}</span>
        </li>
      </ul>
    </div>
  </section>
</template>

<style scoped>
.completion{display:flex;gap:12px;align-items:center;color:#16695d}
progress{accent-color:#148175;flex:1;min-width:0}
.topic small,.check{display:block;font-size:.8rem;margin-top:.35rem;color:#3454a7}
.check{background:#e9efff;padding:.35rem .55rem;border-radius:.55rem}
.check[aria-pressed=true]{color:#14604c;background:#dcf6ea}
.task-list {
  display: grid;
  gap: 0.75rem;
}

h3 {
  margin: 0;
  font-size: 1.05rem;
}

.summary {
  margin-inline-start: 0.5rem;
  color: var(--color-muted);
  font-size: 0.85rem;
  font-weight: 400;
}

h4 {
  margin: 0 0 0.35rem;
  font-size: 0.95rem;
}

.empty {
  margin: 0;
  color: var(--color-muted);
}

.group {
  padding: 0.75rem 1rem;
  border: 1px solid var(--color-rule);
  border-radius: var(--control-radius);
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.9rem;
}

th,
td {
  padding: 0.4rem 0.5rem;
  border-block-end: 1px solid var(--color-rule);
  text-align: start;
  vertical-align: top;
  overflow-wrap: anywhere;
}

th {
  color: var(--color-muted);
  font-weight: 650;
}

.time {
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.reason {
  color: var(--color-muted);
}

.due {
  display: block;
  font-size: 0.8rem;
}

.uncovered {
  padding: 0.75rem 1rem;
  border: 1px dashed var(--color-field);
  border-radius: var(--control-radius);
}

.uncovered ul {
  display: grid;
  gap: 0.25rem;
  margin: 0;
  padding-inline-start: 1.25rem;
  font-size: 0.9rem;
}

.uncovered .kind {
  margin-inline-start: 0.35rem;
  color: var(--color-muted);
}

@media (min-width: 641px) {
  table { table-layout: fixed; }
  th:nth-child(1) { width: 17%; }
  th:nth-child(2) { width: 16%; }
  th:nth-child(3) { width: 24%; }
  th:nth-child(4) { width: 12%; }
}

@media (max-width: 640px) {
  table, tbody { display: block; }
  thead {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
  tbody tr {
    display: grid;
    grid-template-columns: 1fr auto;
    gap: 0.3rem 0.5rem;
    padding-block: 0.75rem;
    border-top: 1px solid var(--color-rule);
  }
  tbody tr:last-child { padding-bottom: 0; }
  td { border: 0; padding: 0; }
  .time { font-weight: 650; color: var(--color-accent); }
  .duration { grid-area: 1 / 2; color: var(--color-muted); }
  .topic { grid-area: 2 / 1; font-weight: 650; }
  .kind { grid-area: 2 / 2; font-size: 0.82rem; text-align: end; }
  .reason { grid-column: 1 / -1; font-size: 0.82rem; }
}
</style>
