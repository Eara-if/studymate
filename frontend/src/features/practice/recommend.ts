import type { Question } from './question'

export function byType(pool: Question[], count: number) {
  const quota = { single: 4, multiple: 3, fill: 3, trueFalse: 3, short: 2 }
  const first: Question[] = [], extra: Question[] = []
  for (const q of pool) (quota[q.type]-- > 0 ? first : extra).push(q)
  return first.concat(extra).slice(0, count)
}

export function recommend(pool: Question[], count: number, policy: 'weak' | 'adaptive'): Question[] {
  const remaining = new Map(pool.filter(q => !q.paused).map(q => [q.questionVersionId, q]))
  const selected: Question[] = []
  const frequency = new Map<string, number>()
  function score(q: Question) {
    const weakness = 1 - (q.mastery ?? .5)
    if (policy === 'weak') return weakness
    const n = frequency.get(q.topic) ?? 0
    return .35 * weakness + (q.due ? .3 : 0) + (q.recent ? 0 : .24)
      + (q.mastery == null && !n ? .1 : 0) - .125 * n
  }
  while (selected.length < count && remaining.size) {
    let best: Question | undefined
    let max = -Infinity
    for (const q of remaining.values()) {
      const value = score(q)
      if (value > max) { best = q; max = value }
    }
    if (!best) break
    const q = best
    const hint = q.due ? '到期复习' : q.mastery == null ? '补充练习记录'
      : q.mastery < .6 ? '加强薄弱知识点' : '巩固与拓展'
    selected.push({ ...q, hint })
    frequency.set(q.topic, (frequency.get(q.topic) ?? 0) + 1)
    remaining.delete(q.questionVersionId)
  }
  return selected
}
