import type { DraftInput, PlanDraft } from '../planning/types'

export interface ScoreSummary {
  count: number
  earned: number
  possible: number
  correct: number
  percent: number | null
}

export interface Sample {
  count: number
  distinctQuestions: number
  correct: number
  percent: number | null
}

export interface Attempt {
  attemptId: string
  questionVersionId: string
  topic: string
  submittedAt: string
  revision: number
  redoOf: string | null
  category: 'verified' | 'aiObjective' | 'reference' | 'selfAssessment' | 'skipped'
  score: number | null
  maximum: number | null
}

export interface Review {
  taskId: string
  topic: string
  originalDue: string
  due: string
  status: 'pending' | 'postponed' | 'ignored' | 'completed'
  completedByWeekEnd: boolean
}

export interface Adjustment {
  kind: 'review' | 'weak'
  topic: string
  reason: 'review_due' | 'verified_below_60' | 'topic_below_60' | 'recent_miss'
  taskId: string | null
  originalDue: string | null
}

export interface WeeklyReport {
  aggregateId: string
  courseId: string
  weekStart: string
  weekEnd: string
  version: number
  dataCutoff: string
  dataRevision: number
  ruleVersion: string
  supersedesAggregateId: string | null
  verified: ScoreSummary
  reference: ScoreSummary
  selfAssessments: number
  redone: number
  skipped: number
  review: { completed: number; due: number; percent: number | null }
  recentPerformance: { topic: string; sample: Sample }[]
  trend: { current: Sample; previous: Sample; changePoints: number | null }
  attempts: Attempt[]
  reviews: Review[]
  adjustments: Adjustment[]
}

export interface PlanSuggestion {
  aggregateId: string
  courseId: string
  weekStart: string
  dataRevision: number
  ruleVersion: string
  limitMinutes: number
  adjustments: (Adjustment & { minutes: number })[]
  uncovered: Adjustment[]
}

const apiBase = (import.meta.env.VITE_API_BASE as string | undefined) ?? ''
const weeklyPath = '/api/reports/weekly'

async function read<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBase}${path}`, init)
  if (response.ok) return (await response.json()) as T
  if (response.status === 401) throw new Error('请先登录 StudyMate。')
  if (response.status === 404) throw new Error('找不到这门课程或周报。')
  if (response.status === 409) throw new Error('当前课程无法从个人周报创建计划草案。')
  if (response.status === 422) throw new Error('请检查所选周、考核日期或计划时间。')
  throw new Error('请求失败，请稍后重试。')
}

export function getReport(courseId: string, weekStart: string, signal: AbortSignal) {
  const query = new URLSearchParams({ courseId, weekStart })
  return read<WeeklyReport>(`${weeklyPath}?${query}`, { signal })
}

export function getHistoricalReport(aggregateId: string, signal: AbortSignal) {
  return read<WeeklyReport>(`${weeklyPath}/${encodeURIComponent(aggregateId)}`, { signal })
}

export function getPlanSuggestion(aggregateId: string, minutes: number, signal: AbortSignal) {
  return read<PlanSuggestion>(
    `${weeklyPath}/${encodeURIComponent(aggregateId)}/plan-suggestion?weeklyBudgetMinutes=${minutes}`,
    { signal },
  )
}

export function createReportDraft(aggregateId: string, baseline: DraftInput) {
  return read<PlanDraft>(`${weeklyPath}/${encodeURIComponent(aggregateId)}/plan-draft`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(baseline),
  })
}
