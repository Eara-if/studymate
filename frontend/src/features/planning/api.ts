/** IF01 的接口调用封装：统一处理 If-Match、412/409 与错误体。 */

import type {
  ActivePlan,
  ConfirmedPlan,
  DraftInput,
  PlanDraft,
} from './types'

const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? ''

export class ApiFailure extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message)
    this.name = 'ApiFailure'
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init.headers ?? {}),
    },
  })

  if (!response.ok) {
    let code = 'E_UNKNOWN'
    let message = `请求失败（HTTP ${response.status}）`
    try {
      const body = (await response.json()) as {
        detail?: { code?: string; message?: string }
      }
      code = body.detail?.code ?? code
      message = body.detail?.message ?? message
    } catch {
      // 非 JSON 错误体时保留默认提示
    }
    throw new ApiFailure(response.status, code, message)
  }

  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

export interface Suggestion {
  weekStart:string; limitMinutes:number; adjustments:{topic:string;minutes:number}[]; uncovered:unknown[]
}
export function readSuggestion(id:string, minutes:number) {
  return request<Suggestion>('/api/reports/weekly/'+encodeURIComponent(id)+'/plan-suggestion?weeklyBudgetMinutes='+minutes)
}

export function createDraft(courseId: string, input: DraftInput, reportId?:string): Promise<PlanDraft> {
  const path = reportId ? '/api/reports/weekly/'+encodeURIComponent(reportId)+'/plan-draft'
    : '/api/courses/'+encodeURIComponent(courseId)+'/plan-drafts'
  return request<PlanDraft>(path, {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function updateDraft(
  draftId: string,
  input: Pick<DraftInput, 'goal' | 'reviewDemands' | 'contentItems'>,
  draftRevision: number,
): Promise<PlanDraft> {
  return request<PlanDraft>(`/api/plan-drafts/${encodeURIComponent(draftId)}`, {
    method: 'PATCH',
    headers: { 'If-Match': String(draftRevision) },
    body: JSON.stringify(input),
  })
}

export function readDraft(draftId: string): Promise<PlanDraft> {
  return request<PlanDraft>(`/api/plan-drafts/${encodeURIComponent(draftId)}`)
}

export function confirmDraft(
  draftId: string,
  payload: { expectedVersion: number | null; submissionId: string },
  draftRevision: number,
): Promise<ConfirmedPlan> {
  return request<ConfirmedPlan>(
    `/api/plan-drafts/${encodeURIComponent(draftId)}/confirm`,
    {
      method: 'POST',
      headers: { 'If-Match': String(draftRevision) },
      body: JSON.stringify(payload),
    },
  )
}

export function rejectDraft(
  draftId: string,
  draftRevision: number,
): Promise<PlanDraft> {
  return request<PlanDraft>(
    `/api/plan-drafts/${encodeURIComponent(draftId)}/reject`,
    {
      method: 'POST',
      headers: { 'If-Match': String(draftRevision) },
    },
  )
}

export function readActivePlan(courseId: string, weekStart: string): Promise<ActivePlan> {
  return request<ActivePlan>(
    `/api/courses/${encodeURIComponent(courseId)}/active-plan?weekStart=${encodeURIComponent(weekStart)}`,
  )
}

export function editTask(courseId: string, week: string, payload: {
  version: number; position: number | null; remove: boolean; topic: string
  kind: import('./types').TaskKind; day: string; start: string; minutes: number
}) {
  return request<ActivePlan>(`/api/courses/${encodeURIComponent(courseId)}/active-plan/tasks?weekStart=${encodeURIComponent(week)}`,
    { method: 'PATCH', body: JSON.stringify(payload) })
}

export interface DueReviewTask {
  originalDue: string
  taskId: string
  knowledgePoint: string
  due: string
  examCheck?: boolean
}

/** 包括逾期任务和所选周周日之前（含当天）到期的任务。首次填入的考核日期仅供预览。 */
export function readWeekReviews(
  courseId: string, weekStart: string, examDate: string | undefined, signal: AbortSignal,
): Promise<DueReviewTask[]> {
  const query = new URLSearchParams({ courseId, weekStart })
  if (examDate) query.set('examDate', examDate)
  return request<DueReviewTask[]>(`/api/reviews?${query}`, { signal })
}

export interface OccupiedTime {
  courseTitle: string
  date: string
  start: string
  end: string
  topic: string
}

export function readOccupiedTimes(courseId: string | undefined, weekStart: string, signal: AbortSignal) {
  const path = courseId ? `/api/courses/${encodeURIComponent(courseId)}/occupied-times` : '/api/planning/calendar'
  return request<OccupiedTime[]>(`${path}?${new URLSearchParams({ weekStart })}`, { signal })
}
