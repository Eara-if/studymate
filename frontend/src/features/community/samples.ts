// SM-11 可选社群：同意、退出与体验验证的交互原型（FR-COM-01/02、P06）。

export type ConsentKey = 'share' | 'comment' | 'ranking'

export interface CommunitySettings {
  enabled: boolean // 社群总开关，默认关闭
  nickname: string // 公开昵称
  consents: Record<ConsentKey, boolean> // 各项授权分开
}

export interface Contribution {
  contributionId: string
  kind: ConsentKey
  title: string
  status: 'published' | 'reversed' // 已发布 / 已冲正
}

export const nicknameLimit = 30

export const consentLabels: Record<ConsentKey, string> = {
  share: '分享资料与笔记',
  comment: '评论与讨论',
  ranking: '参与周榜',
}

export const consentDescriptions: Record<ConsentKey, string> = {
  share: '自愿公开你选定的资料或笔记片段，供他人按权限查看。',
  comment: '在他人公开内容下发表评论。',
  ranking: '按周复习坚持记录参与榜单；不显示成绩，不因答错或低完成扣分。',
}

export const defaultSettings: CommunitySettings = {
  enabled: false,
  nickname: '',
  consents: { share: false, comment: false, ranking: false },
}

export const sampleContributions: Contribution[] = [
  { contributionId: 'c-1', kind: 'share', title: '高等数学 · 导数公式整理', status: 'published' },
  { contributionId: 'c-2', kind: 'comment', title: '对「极限」笔记的补充说明', status: 'published' },
  { contributionId: 'c-3', kind: 'ranking', title: '第 3 周复习坚持榜', status: 'published' },
]

const settingsKey = 'studymate.community.v1'
const contributionsKey = 'studymate.community.contributions.v1'

function isConsentKey(value: unknown): value is ConsentKey {
  return value === 'share' || value === 'comment' || value === 'ranking'
}

export function readSettings(): CommunitySettings {
  try {
    const saved = JSON.parse(sessionStorage.getItem(settingsKey) ?? 'null')
    if (!saved || typeof saved !== 'object') return { ...defaultSettings, consents: { ...defaultSettings.consents } }
    const consents: Record<ConsentKey, boolean> = { ...defaultSettings.consents }
    for (const key of Object.keys(consents) as ConsentKey[]) {
      if (typeof saved.consents?.[key] === 'boolean') consents[key] = saved.consents[key]
    }
    return {
      enabled: saved.enabled === true,
      nickname: typeof saved.nickname === 'string' ? saved.nickname.slice(0, nicknameLimit) : '',
      consents,
    }
  } catch {
    return { ...defaultSettings, consents: { ...defaultSettings.consents } }
  }
}

export function saveSettings(settings: CommunitySettings) {
  try {
    sessionStorage.setItem(settingsKey, JSON.stringify(settings))
  } catch {
    // 存储被拦截时页面仍可继续工作。
  }
}

function isContribution(value: unknown): value is Contribution {
  if (!value || typeof value !== 'object') return false
  const c = value as Record<string, unknown>
  return (
    typeof c.contributionId === 'string' &&
    isConsentKey(c.kind) &&
    typeof c.title === 'string' &&
    (c.status === 'published' || c.status === 'reversed')
  )
}

export function readContributions(): Contribution[] {
  try {
    const saved = JSON.parse(sessionStorage.getItem(contributionsKey) ?? 'null')
    if (!saved || !Array.isArray(saved)) return sampleContributions.map((c) => ({ ...c }))
    return saved.filter(isContribution)
  } catch {
    return sampleContributions.map((c) => ({ ...c }))
  }
}

export function saveContributions(list: Contribution[]) {
  try {
    sessionStorage.setItem(contributionsKey, JSON.stringify(list))
  } catch {
    // 存储被拦截时页面仍可继续工作。
  }
}
