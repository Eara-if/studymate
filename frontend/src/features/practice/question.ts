export type Answer = string | string[]
export type Kind = 'single' | 'multiple' | 'fill' | 'trueFalse' | 'short'
export interface Question {
  questionVersionId: string; stem: string; type: Kind; options: string[]; topic: string
  verification: string; recent: boolean; due: boolean; blankCount?: number
  source?: { title: string; page: number; text: string }
}
export interface Preview { practiceId: string | null; questions: Question[] }

export function emptyAnswer(question?: Question): Answer {
  if (question?.type === 'multiple') return []
  if (question?.type === 'fill' && (question.blankCount ?? 1) > 1) {
    return Array(question.blankCount).fill('')
  }
  return ''
}

export function hasAnswer(answer: Answer) {
  return Array.isArray(answer) ? answer.some(value => !!value.trim()) : !!answer.trim()
}

export function cleanAnswer(answer: Answer) {
  return Array.isArray(answer) ? answer.map(value => value.trim()) : answer.trim()
}

export function displayAnswer(answer: Answer) {
  return Array.isArray(answer) ? answer.map(value => value.trim() || '未填').join('、') : answer
}

type ReferenceSlot = string | { accepted?: string[]; value?: string | number; tolerance?: string | number }
export type Reference = ReferenceSlot | ReferenceSlot[]

export function displayReference(reference: Reference) {
  return (Array.isArray(reference) ? reference : [reference]).map(slot => {
    if (typeof slot === 'string') return slot
    const choices = [...(slot.accepted ?? [])]
    if (slot.value != null) choices.push(String(slot.value) + (slot.tolerance != null ? ' ± ' + slot.tolerance : ''))
    return choices.join(' 或 ')
  }).join('、')
}
