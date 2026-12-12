# 后端

当前入口为 `app/main.py`。启动和测试命令见[仓库首页](../README.md)。

按功能 PR 逐步落地模块。王天宇负责初始工程结构、迁移和会话边界，相关模块权限由各自负责人接入。

- `app/courses/`、`app/materials/` 由王婧雯负责课程资料。
- `app/planning/` 由李佳桐负责目标、计划与确认。
- `app/practice/`、`app/review/` 由王天宇负责作答、评分与复习。
- `app/ai/`、`app/reports/` 由郑涵月负责受控 AI 和周报。
- 由 SM-01 确定 PostgreSQL/Alembic 启动方式，由 SM-06 接入 Worker。同一个模块的迁移和测试随功能 PR 提交。

## PostgreSQL 与演示数据

从仓库根目录执行 `docker compose up -d --wait db`。本地数据库只监听回环地址。停止使用 `docker compose stop db`。

在 backend 目录运行以下 PowerShell 命令。已有虚拟环境时从安装依赖开始。

```powershell
python -m venv .venv
$p = '.\.venv\Scripts\python.exe'
& $p -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
& $p -m alembic upgrade head
& $p -m app.seed
& $p -m uvicorn app.main:app
```

若已有 .env，保留本地配置并核对 DATABASE_URL。样例初始化可重复运行。另开终端，从 backend 目录执行 `$token = & .\.venv\Scripts\python.exe -m app.demo_session demo-a` 生成八小时演示会话，第二名用户为 demo-b。此命令仅供本地合成数据演示。使用 `curl.exe -b "session=$token" http://127.0.0.1:8000/api/courses` 验证身份与课程。团队正式登录入口可以复用 app.access.current_user。前端启动命令见仓库首页。

## 作答和复习联调

- POST /api/practice/submissions 接收 IF03 字段，跳过时发送 skipped，主动重做时以新 submissionId 和 redoOf 关联原作答。样例课程 sample-course，练习 demo-a-practice，题目 sample-v1 的正确答案为 A。
- GET /api/reviews?courseId=sample-course 返回当前用户的复习任务。可用 dueOnly=true 筛选已到期任务。
- POST /api/reviews/{task_id}/actions 接受 complete、ignore 或 postpone。complete 可带已提交的同知识点 attemptId，postpone 可带北京时间日期 due。完成和后续安排在同一事务内持久化。
- 周报可以对 attempts、grades、review_tasks 和 learning_events 读取事实。评分修订用增加 revision 的方式保留旧记录，周统计用 original_due，复习管理用 due。
- 运行 python -m pytest 验证权限、提交重试和回滚。设置 STUDYMATE_TEST_POSTGRES_URL 后同一命令也会验证并发重试及同知识点任务唯一性，测试使用独立临时 schema。
- 前端 ReviewQueue.vue 接受 courseId，挂载位置由前端外壳负责人确认。
