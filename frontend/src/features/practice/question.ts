export type Answer = string | string[]
export type Kind = 'single' | 'multiple' | 'fill' | 'trueFalse' | 'short'
export interface Source {
  title: string
  page?: number
  text?: string
  year?: number
  number?: string
  url?: string
}

export function sourceLabel(source?: Source) {
  if (!source) return '暂无来源'
  if (source.year) return `${source.year} 年 ${source.title} · ${source.number} · 考点改编`
  return source.page ? `${source.title} · 第 ${source.page} 页` : source.title
}

export interface Question {
  completedAttemptId?:string | null
  mastery?: number | null
  hint?: string
  questionVersionId: string; stem: string; type: Kind; options: string[]; topic: string
  checkedAt?: string; checkedBy?: string; paused?: boolean; reportAttemptId?: string
  verification: string; recent: boolean; due: boolean; blankCount?: number
  source?: Source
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


export const labels: Record<Kind, string> = {
  single: '单选', multiple: '多选', fill: '填空', trueFalse: '判断', short: '简答',
}

export function verification(q: Question) {
  if (q.verification === 'teamVerified') return '团队已核对'
  if (q.verification === 'selfVerified') return '本人已核对'
  if (q.verification === 'verified') return '已核对'
  return 'AI 生成待核对'
}

export function localDate(iso: string) {
  return new Date(iso).toLocaleString('zh-CN', { timeZone:'Asia/Shanghai', dateStyle:'short', timeStyle:'short' })
}

export interface Assessment {
  attemptId: string; questionVersionId: string; stem: string; answer: Answer; createdAt: string
  revision: number; value?: string; reviewTaskId?: string; assessedAt?: string
}
