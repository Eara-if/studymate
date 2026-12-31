/** IF01（docs/contracts/interfaces.md）的外部数据结构，字段一律 camelCase。 */

export type ContentKind = 'weak' | 'new' | 'important' | 'difficult'
export type TaskKind = 'review' | ContentKind | 'practice'

export interface AvailabilityWindow {
  /** 0 = 周一 … 6 = 周日 */
  weekday: number
  /** HH:MM */
  start: string
  /** HH:MM */
  end: string
}

export interface PlanGoal {
  practiceMinutes?: number
  examDate: string
  scope: string[]
  availability: AvailabilityWindow[]
}

export interface ReviewDemand {
  originalDueDate?: string
  taskId: string
  topic: string
  dueDate: string
  estimatedMinutes: number
}

export interface ContentItem {
  activity?: 'learn' | 'exercise'
  allowSplit?: boolean
  autoEstimate?: boolean
  topic: string
  kind: ContentKind
  estimatedMinutes: number
}

export interface PlanTask {
  activity?: 'learn' | 'exercise'
  taskId: string
  date: string
  start: string
  end: string
  kind: TaskKind
  topic: string
  estimatedMinutes: number
  reason: string
  originalDueDate: string | null
}

export interface UncoveredTask {
  topic: string
  kind: TaskKind
  originalDueDate: string | null
  reason: string
}

export interface PlanDraft {
  draftId: string
  courseId: string
  status: 'draft' | 'confirmed' | 'rejected'
  draftRevision: number
  baseActivePlanVersionId: number | null
  dataRevision: string
  policyVersion: string
  weekStart: string
  weeklyBudgetMinutes: number
  capacityMinutes: number
  bufferMinutes: number
  scheduledMinutes: number
  tasks: PlanTask[]
  uncovered: UncoveredTask[]
  warnings: string[]
}

export interface ConfirmedPlan {
  planVersionId: number
  courseId: string
  draftId: string
  supersededPlanVersionId: number | null
  expectedVersion: number | null
  dataRevision: string
  policyVersion: string
  tasks: PlanTask[]
  uncovered: UncoveredTask[]
  confirmedAt: string
  submissionId: string
  /** true 表示本次按 submissionId 返回了既有确认结果 */
  replay: boolean
}

export interface ActivePlan {
  examDate: string | null
  courseId: string
  hasActivePlan: boolean
  planVersionId: number | null
  dataRevision: string | null
  policyVersion: string | null
  tasks: PlanTask[]
  uncovered: UncoveredTask[]
}

export interface DraftInput {
  weekStart: string
  goal: PlanGoal
  reviewDemands: ReviewDemand[]
  contentItems: ContentItem[]
  dataRevision: string
  policyVersion: string
}
