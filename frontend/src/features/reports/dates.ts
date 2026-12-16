const shanghaiDate = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
})

const shanghaiTime = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'short',
})

export function shiftDate(day: string, days: number) {
  const date = new Date(`${day}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}

export function shanghaiMonday(now = new Date()) {
  const parts = shanghaiDate.formatToParts(now)
  const year = parts.find((part) => part.type === 'year')?.value
  const month = parts.find((part) => part.type === 'month')?.value
  const date = parts.find((part) => part.type === 'day')?.value
  const day = `${year}-${month}-${date}`
  const weekday = new Date(`${day}T00:00:00Z`).getUTCDay()
  return shiftDate(day, -((weekday + 6) % 7))
}

export function displayTime(instant: string) {
  return shanghaiTime.format(new Date(instant))
}
