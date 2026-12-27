<script setup lang="ts">
import { ref } from 'vue'
import type { ActivePlan, TaskKind } from './types'
import { ApiFailure, editTask, readActivePlan } from './api'
import { KIND_LABEL } from './format'

const props = defineProps<{ courseId: string; week: string; plan: ActivePlan }>()
const emit = defineEmits<{ saved: [plan: ActivePlan] }>()
const editing = ref(false)
const position = ref<number | null>(null)
const topic = ref('')
const kind = ref<TaskKind>('new')
const day = ref('')
const start = ref('')
const minutes = ref(30)
const busy = ref(false)
const error = ref('')

function open(index: number | null) {
  const task = index === null ? undefined : props.plan.tasks[index]
  position.value = index
  topic.value = task?.topic ?? ''
  kind.value = task?.kind ?? 'new'
  day.value = task?.date ?? props.week
  start.value = task?.start ?? '09:00'
  minutes.value = task?.estimatedMinutes ?? 30
  error.value = ''
  editing.value = true
}

async function save(index: number | null, remove = false) {
  if (!props.plan.planVersionId || busy.value) return
  if (!remove && (!topic.value.trim() || !day.value || !start.value || !Number.isInteger(minutes.value) || minutes.value < 1 || minutes.value > 1440)) {
    error.value = '请填写任务名称、日期、开始时间和有效的时长。'
    return
  }
  busy.value = true
  try {
    const plan = await editTask(props.courseId, props.week, {
      version: props.plan.planVersionId, position: index, remove,
      topic: topic.value, kind: kind.value, day: remove ? props.week : day.value,
      start: remove ? '00:00' : start.value, minutes: remove ? 1 : minutes.value,
    })
    emit('saved', plan)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '保存失败，请重试。'
    if (e instanceof ApiFailure && e.status === 409) {
      emit('saved', await readActivePlan(props.courseId, props.week))
    }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <fieldset :disabled="busy">
    <legend>修改本周计划</legend>
    <ul>
      <li v-for="(task, index) in plan.tasks" :key="index">
        <span>{{ task.date }} {{ task.start }}–{{ task.end }} · {{ task.topic }}</span>
        <button type="button" @click="open(index)">修改</button>
        <button type="button" @click="save(index, true)">删除</button>
      </li>
    </ul>
    <button type="button" @click="open(null)">添加任务</button>
    <div v-if="editing" class="editor">
      <label>任务名称<input v-model="topic" /></label>
      <label>任务类型<select v-model="kind"><option v-for="(label, key) in KIND_LABEL" :key="key" :value="key">{{ label }}</option></select></label>
      <label>日期<input v-model="day" type="date" /></label>
      <label>开始时间<input v-model="start" type="time" /></label>
      <label>时长（分钟）<input v-model.number="minutes" type="number" min="1" max="1440" /></label>
      <button type="button" class="button-primary" @click="save(position)">保存任务</button>
      <button type="button" @click="editing = false">取消</button>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
  </fieldset>
</template>

<style scoped>
fieldset { min-width: 0; padding: 1rem; border: 1px solid #cbd5e1; border-radius: 12px }
ul { padding: 0; list-style: none }
li, .editor { display: flex; align-items: end; gap: .5rem; flex-wrap: wrap; margin: .75rem 0 }
li span { flex: 1; min-width: 12rem }
label { display: grid; gap: .25rem }
</style>
