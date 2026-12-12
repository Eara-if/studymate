// SM-07 练习预览、作答恢复与结果展示：固定题目、提交回执与样例（IF03 / BR-04/06/07/08）。

export type QuestionType = 'single' | 'multiple' | 'fill' | 'trueFalse' | 'short'
export type VerificationStatus = 'teamVerified' | 'selfVerified' | 'aiUnverified'

// 作答值：single/trueFalse/fill/short 为字符串，multiple 为字符串数组；undefined 表示未答。
export type AnswerValue = string | string[] | undefined

export interface Question {
  questionVersionId: string
  type: QuestionType
  stem: string
  options?: string[]
  correct?: string // single / trueFalse 的正确答案
  correctMany?: string[] // multiple 的正确答案集合
  acceptedAnswers?: string[] // fill 的等价答案
  referencePoints?: string[] // short 的参考要点
  sourcePage?: number // 来源页码
  verification: VerificationStatus
}

export type Verdict = 'correct' | 'wrong' | 'skipped' | 'selfAssess'

export interface SubmissionReceipt {
  submissionId: string
  status: 'pending' | 'confirmed'
  submittedAt: string
  answerSnapshot: string
}

export interface PracticeScenario {
  id: string
  label: string
  questions: Question[]
}

export const questionTypeLabels: Record<QuestionType, string> = {
  single: '单选',
  multiple: '多选',
  fill: '填空',
  trueFalse: '判断',
  short: '简答',
}

export const verificationLabels: Record<VerificationStatus, string> = {
  teamVerified: '团队已核对',
  selfVerified: '本人已核对',
  aiUnverified: 'AI 待核对',
}

const fullPractice: Question[] = [
  {
    questionVersionId: 'qv-1', type: 'single', verification: 'teamVerified',
    stem: '函数 f(x) = x² 在 x = 1 处的导数值是？',
    options: ['0', '1', '2', '3'], correct: '2', sourcePage: 3,
  },
  {
    questionVersionId: 'qv-2', type: 'single', verification: 'teamVerified',
    stem: 'lim(n→∞) (1 + 1/n)^n 的值是？',
    options: ['1', 'e', 'π', '∞'], correct: 'e', sourcePage: 5,
  },
  {
    questionVersionId: 'qv-3', type: 'single', verification: 'aiUnverified',
    stem: '下列哪一项是牛顿第二定律的表达式？',
    options: ['F = mv', 'F = ma', 'F = m/a', 'F = mv²'], correct: 'F = ma', sourcePage: 12,
  },
  {
    questionVersionId: 'qv-4', type: 'single', verification: 'selfVerified',
    stem: '幂函数 x^3 的不定积分是？',
    options: ['3x² + C', 'x⁴/4 + C', 'x⁴ + C', 'x²/2 + C'], correct: 'x⁴/4 + C', sourcePage: 8,
  },
  {
    questionVersionId: 'qv-5', type: 'multiple', verification: 'teamVerified',
    stem: '下列哪些函数是奇函数？',
    options: ['y = x³', 'y = sin x', 'y = cos x', 'y = x²'],
    correctMany: ['y = x³', 'y = sin x'], sourcePage: 6,
  },
  {
    questionVersionId: 'qv-6', type: 'multiple', verification: 'aiUnverified',
    stem: '关于动能定理，下列说法正确的是？',
    options: ['合外力做功等于动能变化', '动能是标量', '动能与速度成正比', '动能恒为正或零'],
    correctMany: ['合外力做功等于动能变化', '动能是标量', '动能恒为正或零'], sourcePage: 15,
  },
  {
    questionVersionId: 'qv-7', type: 'multiple', verification: 'selfVerified',
    stem: '下列哪些是导数的运算法则？',
    options: ['(uv)′ = u′v′', '(uv)′ = u′v + uv′', '(u/v)′ = (u′v − uv′)/v²', '(cu)′ = cu′'],
    correctMany: ['(uv)′ = u′v + uv′', '(u/v)′ = (u′v − uv′)/v²', '(cu)′ = cu′'], sourcePage: 7,
  },
  {
    questionVersionId: 'qv-8', type: 'fill', verification: 'teamVerified',
    stem: '圆的面积公式中，半径为 r 时面积等于 π 乘以 ____。',
    acceptedAnswers: ['r²', 'r^2', 'r的平方'], sourcePage: 2,
  },
  {
    questionVersionId: 'qv-9', type: 'fill', verification: 'aiUnverified',
    stem: '一物体从静止自由下落，经过时间 t 后的速度为 ____（重力加速度 g）。',
    acceptedAnswers: ['gt', 'g·t', 'g*t'], sourcePage: 14,
  },
  {
    questionVersionId: 'qv-10', type: 'fill', verification: 'selfVerified',
    stem: '函数 f(x) = e^x 的导数是 ____。',
    acceptedAnswers: ['e^x', 'e的x次方'], sourcePage: 4,
  },
  {
    questionVersionId: 'qv-11', type: 'trueFalse', verification: 'teamVerified',
    stem: '可导函数一定连续。',
    options: ['正确', '错误'], correct: '正确', sourcePage: 9,
  },
  {
    questionVersionId: 'qv-12', type: 'trueFalse', verification: 'aiUnverified',
    stem: '作用力与反作用力大小相等、方向相反，作用在同一物体上。',
    options: ['正确', '错误'], correct: '错误', sourcePage: 16,
  },
  {
    questionVersionId: 'qv-13', type: 'trueFalse', verification: 'selfVerified',
    stem: '定积分表示曲边梯形的有向面积。',
    options: ['正确', '错误'], correct: '正确', sourcePage: 11,
  },
  {
    questionVersionId: 'qv-14', type: 'short', verification: 'teamVerified',
    stem: '简述导数在几何上的意义。',
    referencePoints: ['切线的斜率', '瞬时变化率'], sourcePage: 3,
  },
  {
    questionVersionId: 'qv-15', type: 'short', verification: 'aiUnverified',
    stem: '举例说明动能定理在生活场景中的应用。',
    referencePoints: ['合外力做功改变动能', '如刹车时摩擦力做负功'], sourcePage: 15,
  },
]

// 题量不足样例：只有 6 题，覆盖五类题型与三类核对状态。
const smallPractice: Question[] = [
  fullPractice[0],
  fullPractice[4],
  fullPractice[7],
  fullPractice[11],
  fullPractice[13],
  fullPractice[14],
]

export const practiceScenarios: PracticeScenario[] = [
  { id: 'p-full', label: '完整 15 题', questions: fullPractice },
  { id: 'p-small', label: '题量不足（6 题）', questions: smallPractice },
  { id: 'p-empty', label: '零题', questions: [] },
]

export function findScenario(id: string): PracticeScenario | undefined {
  return practiceScenarios.find((s) => s.id === id)
}

// 客观题判定；short 为自评，未答/跳过不参与客观正确率。
export function evaluate(question: Question, answer: AnswerValue): Verdict {
  if (question.type === 'short') return 'selfAssess'
  if (answer === undefined || (Array.isArray(answer) && answer.length === 0)) return 'skipped'

  switch (question.type) {
    case 'single':
    case 'trueFalse':
      return typeof answer === 'string' && answer === question.correct ? 'correct' : 'wrong'
    case 'multiple': {
      const given = Array.isArray(answer) ? answer : []
      const expected = question.correctMany ?? []
      const same = given.length === expected.length && expected.every((k) => given.includes(k))
      return same ? 'correct' : 'wrong'
    }
    case 'fill': {
      const given = typeof answer === 'string' ? answer.trim().toLowerCase() : ''
      const ok = (question.acceptedAnswers ?? []).some((a) => a.trim().toLowerCase() === given)
      return ok ? 'correct' : 'wrong'
    }
  }
}

export function isObjective(question: Question): boolean {
  return question.type !== 'short'
}

export function countComposition(questions: Question[]) {
  const byType = new Map<QuestionType, number>()
  const byVerification = new Map<VerificationStatus, number>()
  for (const q of questions) {
    byType.set(q.type, (byType.get(q.type) ?? 0) + 1)
    byVerification.set(q.verification, (byVerification.get(q.verification) ?? 0) + 1)
  }
  return { byType, byVerification, total: questions.length }
}

// —— 作答进度与提交回执的本地持久化（预览用 sessionStorage）——

export interface SavedPractice {
  practiceId: string
  currentIndex: number
  answers: Record<string, AnswerValue>
  attempt: number
  submission?: SubmissionReceipt | null
}

const storageKey = 'studymate.practice.v1'

export function readSavedPractice(): SavedPractice | null {
  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey) ?? 'null')
    if (!saved || typeof saved !== 'object') return null
    if (typeof saved.practiceId !== 'string' || typeof saved.answers !== 'object') return null
    return saved as SavedPractice
  } catch {
    return null
  }
}

export function savePractice(practice: SavedPractice) {
  try {
    sessionStorage.setItem(storageKey, JSON.stringify(practice))
  } catch {
    // 存储被拦截时页面仍可继续工作。
  }
}

export function clearSavedPractice() {
  try {
    sessionStorage.removeItem(storageKey)
  } catch {
    // ignore
  }
}
