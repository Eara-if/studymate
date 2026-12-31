import { inject, provide, ref, type InjectionKey } from 'vue'
import { api, explain } from '../../shared/api'

export interface Task {
  activity?:'learn'|'exercise'|'review'
  version:number; index:number; courseId:string; date:string; start:string; end:string; topic:string
  state:'done'|'inactive'|'pending'; linked:boolean
}
export interface Snapshot {
  userId:string; day:string; completedToday:number; tasks:Task[]; courses:Record<string,string>; due:Record<string,number>
  exams:{courseId:string;date:string}[]; streak:number
}
export type Destination = {courseId:string; section:'planning'|'review'}
const key: InjectionKey<ReturnType<typeof makeState>> = Symbol('companion')

function makeState() {
  const data = ref<Snapshot>()
  const error = ref('')
  const saving = ref(false)
  const celebration = ref('')
  let sequence = 0
  async function refresh() {
    const request = ++sequence
    try {
      const next = await api<Snapshot>('/companion')
      if (request !== sequence) return
      const old = data.value
      data.value = next
      error.value = ''
      if (old?.userId === next.userId && old.day === next.day) {
        const completed = next.tasks.find(t=>t.state==='done' && old.tasks.some(o=>
          o.version===t.version && o.index===t.index && o.state==='pending'))
        if (completed) celebration.value = '完成了「'+completed.topic+'」，又向目标迈了一步！'
      }
    } catch(e) {
      if (sequence===request) error.value=explain(e)
    }
  }
  async function toggle(t:Task) {
    if (saving.value || t.linked || t.state==='inactive') return
    saving.value=true
    celebration.value=''
    try {
      await api('/companion/tasks/'+t.version+'/'+t.index,'PUT',{done:t.state!=='done'})
      await refresh()
    } catch(e) {
      await refresh()
      error.value=explain(e)
    } finally { saving.value=false }
  }
  function reset(){
    sequence++
    data.value=undefined
    error.value=celebration.value=''
  }
  return {data,error,saving,refresh,toggle,celebration,reset}
}
export function provideCompanion(){
  const state=makeState()
  provide(key,state)
  return state
}
export function useCompanion(){return inject(key)!}
