// Run from the repository root with Playwright available to Node and a backend venv.
import { strict as assert } from 'node:assert'
import { spawn, execFileSync } from 'node:child_process'
import { once } from 'node:events'
import { mkdirSync, mkdtempSync, rmSync } from 'node:fs'
import { resolve, join } from 'node:path'
import { tmpdir } from 'node:os'
import { createServer as tcpServer } from 'node:net'
import { createServer } from '../../frontend/node_modules/vite/dist/node/index.js'

const { chromium } = await import(process.env.PLAYWRIGHT_TEST_MODULE || 'playwright')
const py = process.env.STUDY_TEST_PYTHON || 'python'
const dir = mkdtempSync(join(tmpdir(), 'studymate-ui-'))
const evidence = resolve(process.env.STUDY_SMOKE_EVIDENCE || '../planning-evidence')
mkdirSync(evidence, {recursive:true})
const env = { ...process.env, STUDYMATE_LOCAL_MAIL:'1', STUDYMATE_MAIL_DIR:dir, DATABASE_URL: 'sqlite:///' + join(dir, 'test.sqlite'), PYTHONIOENCODING:'utf-8' }
const opts = { cwd: resolve('backend'), env, windowsHide:true }
env.STUDYMATE_AI_PROVIDER = 'demo'
env.STUDYMATE_AI_EMBEDDED_WORKER = '1'
const run = (...args) => execFileSync(py, args, opts).toString().trim()
const socket = tcpServer().listen(0, '127.0.0.1')
await once(socket, 'listening')
const port = socket.address().port
socket.close()
await once(socket, 'close')
let backend, browser, server
try {
  run('-m', 'alembic', 'upgrade', 'head')
  run('-m', 'app.seed')
  backend = spawn(py, ['-m','uvicorn','app.main:app','--port',String(port),'--log-level','warning'], {...opts,stdio:'inherit'})
  const target = 'http://127.0.0.1:' + port
  server = await createServer({ root:resolve('frontend'), server:{host:'127.0.0.1',port:52873,hmr:false,proxy:{'/api':target}} })
  await server.listen()
  for (let i=0; i<60; i++) {
    if (await fetch(target+'/api/health').then(r=>r.ok).catch(()=>false)) break
    await new Promise(r=>setTimeout(r,250))
  }
  browser = await chromium.launch({ channel: process.env.STUDY_BROWSER || 'msedge', headless:true })
  const context = await browser.newContext({viewport:{width:1280,height:900}})
  const page = await context.newPage()
  const errors = []
  page.on('pageerror', e=>errors.push(e.message))
  page.on('response', r=>{ if (r.status()>=500) errors.push(new URL(r.url()).pathname) })
  page.setDefaultTimeout(8000)
  const button = name=>page.getByRole('button',{name,exact:true})
  const see = text=>page.getByText(text,{exact:false}).first().waitFor()
  const shot = async name=>{
    await page.evaluate(()=>window.scrollTo(0,0))
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth <= window.innerWidth), true, name)
    await page.screenshot({path:join(evidence,name+'.png'),fullPage:true,animations:'disabled'})
  }
  await page.goto('http://127.0.0.1:' + server.httpServer.address().port)
// Temporary SQLite only. Use known task IDs to check the payload and the saved draft.
  run('-c', `
from sqlalchemy.orm import Session
from app.db import engine
from app.models import ReviewTask
from app.review.progress import SHANGHAI
from datetime import datetime,timedelta
today=datetime.now(SHANGHAI).date()
with Session(engine) as db, db.begin():
    for k,topic,user,course,days in [
        ('r1','sample-topic','demo-a','sample-course',0),
        ('r2','极限','demo-a','sample-course',0),
        ('r3','未来','demo-a','sample-course',2),
        ('r4','他人','demo-b','sample-course',0),
        ('r5','他课','demo-a','demo-a-course',0)]:
        db.add(ReviewTask(id=k,user_id=user,course_id=course,knowledge_point=topic,
            original_due=today-timedelta(days=2) if k=='r1' else today+timedelta(days=days),
            due=today+timedelta(days=days),status='open',streak=0))
`)
  const test = (name,want,actual) => {
    assert.deepEqual(actual,want,name)
    console.log('PASS',name,JSON.stringify(actual))
  }
  await button('使用演示会话码').click()
  await page.locator('#token').fill(run('-m','app.demo_session','demo-a'))
  await page.locator('#token').press('Enter')
  const math=page.locator('li.course-row').filter({hasText:'高等数学'})
  await math.getByRole('button',{name:/加入课程|进入课程/}).click()
  const dueURL='/api/reviews?courseId=sample-course&dueOnly=true'
  const api=async (url,body)=>page.evaluate(async ([url,body])=>{
    const response=await fetch(url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})
    if(!response.ok)throw Error(url+' '+response.status)
    return response.json()
  },[url,body])
  const fields=page.getByPlaceholder('例如：函数极限')
  const names=()=>fields.evaluateAll(a=>a.map(x=>x.value))
  const refresh=async()=>{
    const res=page.waitForResponse(r=>r.url().endsWith(dueURL))
    await button('刷新到期复习').click()
    await (await res).finished()
    await page.waitForFunction(()=>document.querySelector('.review-sync .hint').innerText.length>0)
    await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
  }
  const fillGoal=async()=>{
    const exam=new Date(await page.getByLabel('计划周（周一）').inputValue())
    exam.setUTCDate(exam.getUTCDate()+40)
    await page.getByLabel('考核日期').fill(exam.toISOString().slice(0,10))
    await page.getByLabel('学习范围（用逗号分隔）').fill('微分、极限')
    await button('添加时段').click()
  }
  const draft=async suffix=>{
    const p=page.waitForResponse(r=>r.url().endsWith(suffix)&&r.request().method()==='POST')
    await button('生成草案').click()
    const resp=await p
    assert.equal(resp.status(),201)
    await page.locator('.draft').waitFor()
    return [resp.request().postDataJSON(),await resp.json()]
  }
  const due=await api(dueURL)
  test('过滤未来、他人和其他课程',['r1','r2'],due.map(t=>t.taskId))
  const pet=button('我的学习搭子')
  await pet.click()
  await see('还有 2 项错题复习')
  await shot('companion-due')
  await page.locator('.reminder').filter({hasText:'还有 2 项错题复习'}).getByRole('button',{name:'去复习 →'}).click()
  await page.locator('#review-title').waitFor()
  const rect=await pet.boundingBox()
  await page.mouse.move(rect.x+20,rect.y+20)
  await page.mouse.down()
  await page.mouse.move(100,250,{steps:8})
  await page.mouse.up()
  assert((await pet.boundingBox()).x < 150)
  await pet.click()
  await button('设置').click()
  await button('恢复默认位置').click()
  await button('收起学习搭子').click()
  const checks=await page.evaluate(async()=>{
    const {reminders,beijing}=await import('/src/features/companion/reminders.ts')
    const time=Date.parse('2026-12-19T10:50:00Z')
    const task={version:1,index:0,date:'2026-12-19',courseId:'c',start:'19:00',end:'19:30',state:'pending'}
    const data={tasks:[task],exams:[{courseId:'c',date:'2026-12-22'}],due:{},streak:7,courses:{c:'高数'}}
    const keys=now=>reminders(data,now,3).map(r=>r.id)
    const result=[keys(time),keys(time+30*60000)]
    task.state='done'
    return [...result,keys(time),beijing(Date.parse('2026-12-19T16:00:00Z')).slice(0,10)]
  })
  assert(checks[0].includes('1-0-soon') && checks[0].includes('welcome') && checks[0].includes('streak'))
  assert(checks[0].includes('exam-c-2026-12-22') && checks[1].includes('1-0-ending'))
  assert(checks[2].includes('complete') && checks[3]==='2026-12-20')
  console.log('PASS companion: due review navigation, drag, start/end, exam, return, streak, completion, midnight')
  await button('本周记录').click()
  await button('用周报规划下周').click()
  await see('从个人周报带入建议')
  test('周报仅使用预算内建议，不额外自动添加',0,await fields.count())
  const pending=page.waitForResponse(r=>r.url().includes('/plan-suggestion?weeklyBudgetMinutes=90'))
  await page.getByLabel('每周学习预算（小时）').fill('1')
  await page.getByLabel('另加分钟').fill('30')
  const suggestion=await (await pending).json()
  await see('18 分钟')
  await fillGoal()
  const [req,created]=await draft('/plan-draft')
  const old=await api('/api/reports/weekly/'+suggestion.aggregateId+'/plan-draft',{...req,reviewDemands:[]})
  const mins=d=>d.tasks.filter(t=>t.kind==='review').map(t=>t.estimatedMinutes)
  test('周报建议预算及调度基准',[18,[15],1,[15]],[suggestion.limitMinutes,suggestion.adjustments.map(t=>t.minutes),suggestion.uncovered.length,mins(old)])
  test('周报未手动添加时沿用建议时长与条数',mins(old),mins(created))
  test('推迟后保留最初截止日',due[0].originalDue,created.tasks.find(t=>t.taskId==='r1').originalDueDate)
  await shot('周报草案')
  await button('课程内容').click()
  await button('学习计划').click()
  await see('已从复习任务载入 2 项')
  test('进入计划自动导入',2,await fields.count())
  test('高数知识点中文名','导数与微分',(await names())[0])
  await refresh()
  test('重复刷新按 ID 去重',2,await fields.count())
  await fields.first().fill('已编辑')
  await button('添加到期复习').click()
  await fields.last().fill('手填保留')
  // Exercise a whole future week regardless of weekday/time on the test runner.
  const week = page.getByLabel('计划周（周一）')
  const future = new Date(await week.inputValue())
  future.setUTCDate(future.getUTCDate()+7)
  const date = future.toISOString().slice(0,10)
  await week.fill(date)
  await page.getByLabel('原复习截止日').last().fill(date)
  await refresh()
  test('手填和修改在刷新后保留',['已编辑','极限','手填保留'],await names())
  await api('/api/reviews/r1/actions',{action:'complete'})
  await api('/api/reviews/r2/actions',{action:'postpone'})
  test('完成与推迟后接口到期数',0,(await api(dueURL)).length)
  await refresh()
  await see('当前没有到期复习任务')
  test('刷新后仅保留手填项或提示解决冲突',['手填保留'],await names())
  await fillGoal()
  await page.getByLabel('学习范围（用逗号分隔）').fill('矩阵变换，雅各比矩阵，海森矩阵，正定半正定')
  await page.getByLabel('每周学习预算（小时）').fill('5')
  await page.getByLabel('另加分钟').fill('30')
  await button('添加时段').click()
  await page.locator('.availability select').last().selectOption('1')
  await button('添加时段').click()
  await page.locator('.availability select').last().selectOption('2')
  await button('添加时段').click()
  await page.locator('.availability select').last().selectOption('3')
  await fields.last().fill('雅各比矩阵')
  const sunday = new Date(date)
  sunday.setUTCDate(sunday.getUTCDate()+6)
  await page.getByLabel('原复习截止日').last().fill(sunday.toISOString().slice(0,10))
  await page.getByLabel('预计分钟').first().fill('120')
  await button('添加待补内容').click()
  await page.getByPlaceholder('例如：洛必达法则').fill('矩阵的求导')
  await page.getByLabel('预计分钟').last().fill('60')
  const [,rendered]=await draft('/plan-drafts')
  test('四项范围加独立待补，复习不重复', ['矩阵变换','雅各比矩阵','海森矩阵','正定半正定','矩阵的求导'].sort(), rendered.tasks.map(t=>t.topic).sort())
  test('保留手填时长并补全三项',270,rendered.tasks.reduce((n,t)=>n+t.estimatedMinutes,0))
  test('周一至周四都排入任务',4,new Set(rendered.tasks.map(t=>t.date)).size)
  await see('已安排 4 天')
  await shot('scope-five')
  test('草案不再排入已完成或已推迟的任务',[],rendered.tasks.filter(t=>['r1','r2'].includes(t.taskId)).map(t=>t.taskId))
  await shot('刷新后移除旧任务')
  await page.reload()
  await math.getByRole('button',{name:/进入课程/}).click()
  await button('学习计划').click()
  await see('当前没有到期复习任务')
  const dueMatch=url=>url.pathname==='/api/reviews' && url.searchParams.has('dueOnly')
  await page.route(dueMatch,r=>r.fulfill({status:503,json:{}}),{times:1})
  await button('刷新到期复习').click()
  await see('到期复习读取失败')
  await button('添加到期复习').click()
  await fields.first().fill('网络中断手填')
  test('读取失败后允许手填',['网络中断手填'],await names())
  await refresh()
  test('故障后能重试且手填项仍在',true,(await page.locator('.review-sync .hint').innerText()).includes('没有到期'))
  await week.fill(date)
  await page.getByLabel('原复习截止日').fill(date)
  await fillGoal()
  await page.evaluate(task=>{
    const fetchOriginal=window.fetch.bind(window)
    window.fetch=async (url,options)=>{
      if(String(url).includes('/reviews?')) {
        await new Promise(r=>window.allowReview=r)
        return Response.json([task])
      }
      const response=await fetchOriginal(url,options)
      if(String(url).endsWith('/plan-drafts')) await new Promise(r=>window.allowDraft=r)
      return response
    }
  },{...due[1],taskId:'later',knowledgePoint:'延迟到达'})
  await button('刷新到期复习').click()
  await page.waitForFunction(()=>!!window.allowReview)
  test('刷新期间禁止生成',true,await button('生成草案').isDisabled())
  await page.evaluate(()=>window.allowReview())
  await see('已从复习任务载入 1 项')
  await button('生成草案').click()
  await page.waitForFunction(()=>!!window.allowDraft)
  test('生成期间禁止刷新',true,await button('刷新到期复习').isDisabled())
  await page.evaluate(()=>window.allowDraft())
  await page.locator('.draft').waitFor()
  test('生成后草案包括新任务',true,(await page.locator('.draft').innerText()).includes('延迟到达'))
  await shot('刷新与生成并发')
  test('前端未捕获异常',[],errors.filter(e=>e!=='/api/reviews'))

} finally {
  await browser?.close()
  await server?.close()
  if (backend && backend.exitCode===null) { backend.kill(); await once(backend,'exit') }
  rmSync(dir,{recursive:true,force:true,maxRetries:8})
}
