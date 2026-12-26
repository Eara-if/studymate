import type { ContentKind, TaskKind } from './types'

export const WEEKDAYS = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']

export const KIND_LABEL: Record<TaskKind, string> = {
  review: '到期复习',
  prerequisite: '前置补充',
  weak: '薄弱知识点',
  new: '未学内容',
  important: '重点',
  difficult: '难点',
  practice: '错题练习',
}

export const CONTENT_KIND_OPTIONS: { value: ContentKind; label: string }[] = [
  { value: 'prerequisite', label: '前置补充' },
  { value: 'weak', label: '薄弱知识点' },
  { value: 'new', label: '未学内容' },
  { value: 'important', label: '重点' },
  { value: 'difficult', label: '难点' },
]

export function toMinutes(value: string): number {
  const [hour, minute] = value.split(':').map(Number)
  return hour * 60 + minute
}

export function durationLabel(start: string, end: string): string {
  const minutes = toMinutes(end) - toMinutes(start)
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (hours === 0) return `${rest} 分钟`
  return rest === 0 ? `${hours} 小时` : `${hours} 小时 ${rest} 分钟`
}

export function minutesLabel(minutes: number): string {
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (hours === 0) return `${rest} 分钟`
  return rest === 0 ? `${hours} 小时` : `${hours} 小时 ${rest} 分钟`
}

/** 取给定日期所在周的周一，返回 YYYY-MM-DD。 */
export function mondayOf(value: Date): string {
  const day = new Date(value)
  const weekday = (day.getDay() + 6) % 7
  day.setDate(day.getDate() - weekday)
  return toISODate(day)
}

export function toISODate(value: Date): string {
  const year = value.getFullYear()
  const month = String(value.getMonth() + 1).padStart(2, '0')
  const day = String(value.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

/** 按本地时区解析 YYYY-MM-DD，避免 `new Date('2026-01-05')` 被当成 UTC。 */
export function parseISODate(value: string): Date {
  const [year, month, day] = value.split('-').map(Number)
  return new Date(year, (month ?? 1) - 1, day ?? 1)
}

export function weekdayOf(isoDate: string): string {
  const [year, month, day] = isoDate.split('-').map(Number)
  const date = new Date(year, month - 1, day)
  return WEEKDAYS[(date.getDay() + 6) % 7]
}

export function createSubmissionId(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return crypto.randomUUID()
  }
  return `sub-${Date.now()}-${Math.random().toString(16).slice(2)}`
}
