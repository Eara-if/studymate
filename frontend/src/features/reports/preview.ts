import { createApp } from 'vue'
import '../../styles/theme.css'
import WeeklyReportPage from './WeeklyReport.vue'
import type { Attempt, WeeklyReport } from './api'

const weekStart = '2026-11-02'
const weekEnd = '2026-11-08'
const cutoff = '2026-11-09T00:00:00+08:00'
const topics = ['递归调用', '二叉树遍历', '二叉树遍历', '链表基本操作']
const attempts: Attempt[] = [1, 1, 0.5, 0, 1, 0, null, null].map((score, index) => ({
  attemptId: `sample-attempt-${index}`,
  questionVersionId: `sample-question-${index}`,
  topic: topics[index % topics.length],
  submittedAt: '2026-11-05T19:00:00+08:00',
  revision: 1,
  redoOf: null,
  category: index < 4 ? 'verified' : index < 6 ? 'reference' : 'selfAssessment',
  score,
  maximum: score === null ? null : 1,
}))
const sample: WeeklyReport = {
  aggregateId: 'sample-report', courseId: 'sample-course', weekStart, weekEnd,
  version: 1, dataCutoff: cutoff, dataRevision: 12, ruleVersion: 'if04-weekly-v1',
  supersedesAggregateId: null,
  verified: { count: 4, earned: 2.5, possible: 4, correct: 2, percent: 62.5 },
  reference: { count: 2, earned: 1, possible: 2, correct: 1, percent: 50 },
  selfAssessments: 2, redone: 0, skipped: 0,
  review: { completed: 3, due: 4, percent: 75 },
  recentPerformance: [],
  trend: {
    current: { count: 4, distinctQuestions: 4, correct: 2, percent: null },
    previous: { count: 0, distinctQuestions: 0, correct: 0, percent: null },
    changePoints: null,
  },
  attempts,
  reviews: topics.map((topic, index) => ({
    taskId: `sample-review-${index}`, topic, originalDue: weekEnd,
    due: index < 3 ? weekEnd : '2026-11-10',
    status: index < 3 ? 'completed' : 'postponed', completedByWeekEnd: index < 3,
  })),
  adjustments: [{
    kind: 'weak', topic: '链表基本操作', reason: 'verified_below_60', taskId: null, originalDue: null,
  }],
}

const courseId = new URLSearchParams(window.location.search).get('courseId')
createApp(WeeklyReportPage, {
  courseId: courseId || sample.courseId,
  courseTitle: courseId ? undefined : '数据结构 · 固定样例',
  sample: courseId ? undefined : sample,
}).mount('#report-preview')
