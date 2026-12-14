<script setup lang="ts">
import { useId } from 'vue'
import type { Answer, Question } from './question'

const radioGroup = useId()
const props = defineProps<{ question: Question; disabled?: boolean }>()
const answer = defineModel<Answer>({ required: true })
const letter = (i: number) => String.fromCharCode(65 + i)

function fillBlank(index: number, event: Event) {
  const values = Array.isArray(answer.value) ? [...answer.value] : Array(props.question.blankCount).fill('')
  values[index] = (event.target as HTMLInputElement).value
  answer.value = values
}
</script>

<template>
  <fieldset :disabled="disabled">
    <legend>{{ question.stem }}</legend>
    <template v-if="question.options.length">
      <label v-for="(option,i) in question.options" :key="i" class="choice">
        <input v-if="question.type==='multiple'" v-model="answer" type="checkbox" :value="letter(i)"/>
        <input v-else v-model="answer" type="radio" :name="radioGroup" :value="letter(i)" />
        {{ letter(i) }} · {{ option }}
      </label>
    </template>
    <textarea v-else-if="question.type==='short'" v-model="answer" aria-label="简答" rows="4"></textarea>
    <div v-else-if="(question.blankCount ?? 1) > 1" class="blanks">
      <label v-for="n in question.blankCount" :key="n">第 {{ n }} 空
        <input :value="answer[n-1]" @input="fillBlank(n-1, $event)" />
      </label>
      <small>每空单独计分，未填的空位不得分。</small>
    </div>
    <input v-else v-model="answer" aria-label="填空"/>
  </fieldset>
</template>

<style scoped>
.choice { display: flex; gap: .75rem; align-items: center; min-height: 44px; }
fieldset { min-width: 0; border: 1px solid var(--color-rule); border-radius: 14px; padding: 1rem; margin: 0; }
legend { color: var(--color-accent); font-weight: 650; }
.blanks { display: grid; gap: .8rem; }
.blanks label { display: grid; align-items: center; grid-template-columns: auto minmax(0, 1fr); gap: .75rem; }
textarea, input:not([type]) { width: 100%; min-width: 0; }
</style>
