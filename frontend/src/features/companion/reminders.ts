import type { Destination, Snapshot, Task } from './state'

export interface Reminder {
  id:string; title:string; text:string; to?:Destination; task?:Task; active?:boolean
}

// Keep browser-local timezone and DST out of course dates.
export function beijing(now: number) {
  return new Date(now + 8 * 3600000).toISOString()
}
const minute = (s:string) => Number(s.slice(0,2))*60 + Number(s.slice(3,5))
export function reminders(data: Snapshot, now:number, gap:number): Reminder[] {
  const time = beijing(now)
  const day = time.slice(0,10)
  const clock = minute(time.slice(11,16))
  const cards: Reminder[] = []
  const late: Reminder[] = []
  if(gap>=3) cards.push({id:'welcome',title:'欢迎回来！',text:'距离上次打开已经 '+gap+' 天。今天从一个小目标开始吧。'})
  const tasks = data.tasks.filter(t=>t.date===day && t.state!=='inactive')
  const todo = tasks.filter(t=>t.state==='pending').sort((a,b)=>a.start.localeCompare(b.start))
  for(const task of todo){
    const start = minute(task.start)-clock
    const end = minute(task.end)-clock
    const id = task.version+'-'+task.index
    const when = start>0 ? (start<=15 ? start+' 分钟后开始' : task.start+' 开始')
      : end>0 ? '距计划结束 '+end+' 分钟' : '已过计划时段'
    const phase = start>15?'later':start>0?'soon':end>15?'ongoing':end>0?'ending':'past'
    const urgent = phase==='soon'||phase==='ending'||phase==='ongoing'
    const card:Reminder = {
      task, active:start<=0 && end>0, id:id+'-'+phase,title:data.courses[task.courseId]+' · '+when,
      text:task.topic+'　'+task.start+'–'+task.end,
      to:{courseId:task.courseId,section:task.linked?'review':'planning'}
    }
    ;(urgent?cards:late).push(card)
  }
  for(const exam of [...data.exams].sort((a,b)=>a.date.localeCompare(b.date))){
    const days=(Date.parse(exam.date)-Date.parse(day))/86400000
    if(days<0||days>7) continue
    cards.push({id:'exam-'+exam.courseId+'-'+exam.date,
      title:data.courses[exam.courseId]+(days===0?'今天考试':'距考试还有 '+days+' 天'),
      text:days<=1?'相信自己的准备，也记得留点时间休息。':'挑一个最不熟悉的知识点，今天先巩固它吧。',
      to:{courseId:exam.courseId,section:'planning'}})
  }
  for(const [courseId,count] of Object.entries(data.due)){
    cards.push({id:'review-'+courseId,title:data.courses[courseId]+' · 到期复习',
      text:'还有 '+count+' 项错题复习，先自己试一遍，再看解析吧。',to:{courseId,section:'review'}})
  }
  if(tasks.length&&!todo.length) cards.unshift({id:'complete',title:'今天的计划完成啦！',text:'完成了 '+tasks.length+' 项任务，休息一下吧。'})
  if(data.streak>=7 && data.streak%7===0) cards.push({id:'streak',title:'连续学习 '+data.streak+' 天',text:'一步一步走到了今天，给坚持的自己点个赞！'})
  if(late.length) cards.push(...late)
  for(const [courseId,name] of Object.entries(data.courses)){
    const missed=data.tasks.filter(t=>t.courseId===courseId && t.date<day && !t.linked && t.state==='pending')
    if(missed.length) cards.push({id:'missed-'+courseId,title:name+' · 还有 '+missed.length+' 项往期任务',
      text:missed[0].date+' · '+missed[0].topic+'，可以回到计划里调整进度。',to:{courseId,section:'planning'}})
  }
  if(!cards.length) {
    const next=data.tasks.filter(t=>t.state==='pending'&&t.date>day)
      .sort((a,b)=>(a.date+a.start).localeCompare(b.date+b.start))[0]
    if(next) cards.push({id:'next',title:'下一项 · '+data.courses[next.courseId],
      text:next.date+' '+next.start+'–'+next.end+' '+next.topic,to:{courseId:next.courseId,section:'planning'}})
  }
  return cards
}
