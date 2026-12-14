// Run from the repository root with Playwright available to Node and a backend venv.
import { strict as assert } from 'node:assert'
import { spawn, execFileSync } from 'node:child_process'
import { once } from 'node:events'
import { mkdirSync, mkdtempSync, rmSync } from 'node:fs'
import { resolve, join } from 'node:path'
import { tmpdir } from 'node:os'
import { createServer as tcpServer } from 'node:net'
import { createServer } from '../frontend/node_modules/vite/dist/node/index.js'

const { chromium } = await import(process.env.PLAYWRIGHT_TEST_MODULE || 'playwright')
const py = process.env.STUDY_TEST_PYTHON || 'python'
const dir = mkdtempSync(join(tmpdir(), 'studymate-ui-'))
const evidence = resolve('docs/evidence/wjw')
mkdirSync(evidence, {recursive:true})
const env = { ...process.env, DATABASE_URL: 'sqlite:///' + join(dir, 'test.sqlite'), PYTHONIOENCODING:'utf-8' }
const opts = { cwd: resolve('backend'), env, windowsHide:true }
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
  run('-c', 'import sys; sys.path.insert(0,"tests"); from test_documents import pdf; open(sys.argv[1],"wb").write(pdf())', join(dir,'notes.pdf'))
  backend = spawn(py, ['-m','uvicorn','app.main:app','--port',String(port),'--log-level','warning'], {...opts,stdio:'inherit'})
  const target = 'http://127.0.0.1:' + port
  server = await createServer({ root:resolve('frontend'), server:{host:'127.0.0.1',port:0,hmr:false,proxy:{'/api':target}} })
  await server.listen()
  for (let i=0; i<60; i++) {
    if (await fetch(target+'/api/health').then(r=>r.ok).catch(()=>false)) break
    await new Promise(r=>setTimeout(r,250))
  }
  browser = await chromium.launch({ channel: process.env.STUDY_BROWSER || 'msedge', headless:true })
  const page = await browser.newPage({viewport:{width:1280,height:900}})
  const errors = []
  page.on('pageerror', e=>errors.push(e.message))
  page.setDefaultTimeout(8000)
  page.on('dialog', d=>d.accept())
  const button = name=>page.getByRole('button',{name,exact:true})
  const see = text=>page.getByText(text,{exact:false}).first().waitFor()
  const shot = async name=>{
    await page.evaluate(()=>window.scrollTo(0,0))
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth <= window.innerWidth), true, name)
    await page.screenshot({path:join(evidence,name+'.png'),fullPage:true})
  }
  await page.goto('http://127.0.0.1:' + server.httpServer.address().port)
  await page.locator('#token').fill(run('-m','app.demo_session','demo-a'))
  await page.locator('#token').press('Enter')
  await see('高等数学')
  await shot('catalog')
  await page.locator('#course-name').fill('线性代数')
  await page.locator('#course-name').press('Enter')
  await button('选择文件并解析').waitFor()
  await page.locator('input[type=file]').setInputFiles(join(dir,'notes.pdf'))
  await button('第 1 页').click()
  await see('Calculus')
  await see('没有可用题目')
  await shot('source')
  await button('← 返回我的课程').click()
  const math = page.locator('li.course-row').filter({hasText:'高等数学'})
  await math.getByText('加入课程').click()
  await button('学习计划').click()
  await page.locator('#planning-title').waitFor()
  await button('课程内容').click()
  await page.setViewportSize({width:390,height:844})
  await button('开始练习').press('Enter')
  const radio = page.getByRole('radio').nth(1)
  await radio.press('Space')
  await button('保存并退出').press('Enter')
  await math.getByText('进入课程').click()
  await radio.waitFor()
  assert(await radio.isChecked())
  await shot('answer-mobile')
  const submissions = []
  await page.route('**/api/practice/submissions', async route=>{
    submissions.push(route.request().postDataJSON())
    if (submissions.length === 2) {
      await route.fetch()
      await route.abort()
    } else await route.continue()
  })
  await button('提交练习').press('Enter')
  await button('重试提交').waitFor()
  await page.reload()
  await math.getByText('进入课程').click()
  await button('重试提交').click()
  await see('练习结果')
  assert.deepEqual(submissions[1],submissions[2])
  assert.equal(submissions.length,16)
  assert.equal(run('-c','from app.db import engine; from sqlalchemy import text; print(engine.connect().scalar(text("select count(*) from attempts")))'),'15')
  await button('查看错题复习').click()
  await see('标记已回顾')
  await shot('review-mobile')
  await button('课程内容').click()
  await button('重做本组').click()
  await page.getByRole('radio').first().check()
  await button('提交练习').click()
  await see('练习结果')
  assert(submissions.slice(16).every(s=>s.redoOf))
  await button('社群').click()
  await see('默认关闭')
  await page.getByLabel('公开昵称').fill('测试同学')
  await page.getByLabel('允许分享笔记').check()
  await button('开启社群').click()
  await page.getByLabel('笔记内容').fill('导数与微分 · 自建学习笔记')
  await page.getByLabel(/我有权分享/).check()
  await button('提交审核').click()
  await see('等待审核')
  const postId = run('-m','app.community.moderate','list').split(' ')[0]
  run('-m','app.community.moderate','approve',postId)
  await button('刷新讨论').click()
  await see('贡献 1')
  await shot('community-mobile')
  await button('退出社群').click()
  await button('撤回全部并退出').click()
  await see('默认关闭')
  await button('课程').click()
  await see('练习结果')
  await button('demo-a · 退出登录').click()
  await page.locator('#token').waitFor()
  await page.locator('#token').fill(run('-m','app.demo_session','demo-b'))
  await page.locator('#token').press('Enter')
  await see('高等数学')
  assert.equal(await page.getByText('线性代数').count(),0)
  assert.deepEqual(errors,[])
  console.log('PASS browser: course selection, PDF sources, keyboard, resume, lost response, 15 unique attempts, review, redo, moderated sharing, exit, second account')
} finally {
  await browser?.close()
  await server?.close()
  if (backend && backend.exitCode===null) { backend.kill(); await once(backend,'exit') }
  rmSync(dir,{recursive:true,force:true})
}
