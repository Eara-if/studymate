<script setup lang="ts">
import { computed } from 'vue'

import { WEEKDAYS, toMinutes } from './format'
import type { AvailabilityWindow } from './types'

const props = defineProps<{
  modelValue: AvailabilityWindow[]
  disabled?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: AvailabilityWindow[]]
}>()

function patch(index: number, change: Partial<AvailabilityWindow>) {
  emit(
    'update:modelValue',
    props.modelValue.map((item, current) =>
      current === index ? { ...item, ...change } : item,
    ),
  )
}

function removeWindow(index: number) {
  emit(
    'update:modelValue',
    props.modelValue.filter((_, current) => current !== index),
  )
}

function addWindow() {
  emit('update:modelValue', [
    ...props.modelValue,
    { weekday: 0, start: '19:00', end: '21:00' },
  ])
}

/** 前端先提示明显问题，服务端仍会做同一套硬约束校验。 */
const problems = computed(() => {
  const messages: string[] = []
  for (let weekday = 0; weekday < 7; weekday += 1) {
    const items = props.modelValue
      .filter((item) => item.weekday === weekday)
      .slice()
      .sort((left, right) => toMinutes(left.start) - toMinutes(right.start))

    items.forEach((item, index) => {
      if (toMinutes(item.end) - toMinutes(item.start) < 15) {
        messages.push(
          `${WEEKDAYS[weekday]} ${item.start}-${item.end} 短于 15 分钟，无法排入任务`,
        )
      }
      const next = items[index + 1]
      if (next && toMinutes(next.start) < toMinutes(item.end)) {
        messages.push(
          `${WEEKDAYS[weekday]} 的 ${item.start}-${item.end} 与 ${next.start}-${next.end} 重叠`,
        )
      }
    })
  }
  return messages
})

const totalMinutes = computed(() =>
  props.modelValue.reduce(
    (sum, item) => sum + Math.max(0, toMinutes(item.end) - toMinutes(item.start)),
    0,
  ),
)
</script>

<template>
  <fieldset class="availability">
    <legend>每周可用时段</legend>
    <p class="hint">
      共 {{ modelValue.length }} 个时段，合计
      {{ Math.floor(totalMinutes / 60) }} 小时 {{ totalMinutes % 60 }} 分钟；排程粒度为
      15 分钟。结束选 00:00 表示当天 24:00，跨日请分两段填写。
    </p>

    <p v-if="modelValue.length === 0" class="empty">
      还没有可用时段。添加后才能在对应日期排入任务。
    </p>

    <ol v-else class="rows">
      <li v-for="(window, index) in modelValue" :key="index" class="row">
        <label class="field">
          <span class="label">日期</span>
          <select
            :value="window.weekday"
            :disabled="disabled"
            @change="patch(index, { weekday: Number(($event.target as HTMLSelectElement).value) })"
          >
            <option v-for="(name, day) in WEEKDAYS" :key="day" :value="day">
              {{ name }}
            </option>
          </select>
        </label>

        <label class="field">
          <span class="label">开始</span>
          <input
            type="time"
            step="900"
            :value="window.start"
            :disabled="disabled"
            @input="patch(index, { start: ($event.target as HTMLInputElement).value })"
          />
        </label>

        <label class="field">
          <span class="label">结束{{window.end==='24:00'?'（当日末）':''}}</span>
          <input
            type="time"
            step="900"
            :value="window.end==='24:00'?'00:00':window.end"
            :disabled="disabled"
            @change="patch(index, { end: ($event.target as HTMLInputElement).value==='00:00'?'24:00':($event.target as HTMLInputElement).value })"
          />
        </label>

        <button
          type="button"
          class="button-secondary button-remove"
          :disabled="disabled"
          :aria-label="`删除 ${WEEKDAYS[window.weekday]} ${window.start}-${window.end}`"
          @click="removeWindow(index)"
        >
          删除
        </button>
      </li>
    </ol>

    <button type="button" class="button-secondary button-add" :disabled="disabled" @click="addWindow">
      添加时段
    </button>

    <ul v-if="problems.length" class="problems" role="status">
      <li v-for="message in problems" :key="message">{{ message }}</li>
    </ul>
  </fieldset>
</template>

<style scoped>
.availability {
  margin: 0;
  padding: 1rem 1.25rem 1.25rem;
  border: 1px solid var(--color-rule);
  border-radius: var(--control-radius);
}

legend {
  padding: 0 0.35rem;
  font-weight: 650;
}

.hint {
  margin: 0 0 0.75rem;
  color: var(--color-muted);
  font-size: 0.875rem;
}

.empty {
  margin: 0 0 0.75rem;
  color: var(--color-muted);
}

.rows {
  display: grid;
  gap: 0.5rem;
  margin: 0 0 0.75rem;
  padding: 0;
  list-style: none;
}

.row {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: 0.5rem;
}

.field {
  display: grid;
  gap: 0.25rem;
}

.label {
  color: var(--color-muted);
  font-size: 0.8rem;
}

select,
input {
  min-block-size: 2.5rem;
  padding: 0.45rem 0.55rem;
  border: 1px solid var(--color-field);
  border-radius: var(--control-radius);
  background: var(--color-surface);
  color: var(--color-ink);
  font: inherit;
}

button:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.button-add {
  border-style: dashed;
}

.button-remove {
  border-color: var(--color-danger);
  color: var(--color-danger);
}

.problems {
  margin: 0.75rem 0 0;
  padding-inline-start: 1.25rem;
  color: var(--color-danger);
  font-size: 0.875rem;
}
</style>
