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

若已有 .env，保留本地配置并核对 DATABASE_URL。样例初始化可重复运行。另开终端，从 backend 目录执行 `$token = & .\.venv\Scripts\python.exe -m app.demo_session demo-a` 生成八小时演示会话，第二名用户为 demo-b。此命令仅供本地合成数据演示。使用 `curl.exe -b "session=$token" http://127.0.0.1:8000/api/courses` 验证身份与课程。团队正式登录入口可以复用 app.auth.access.current_user。前端启动命令见仓库首页。

## 课程练习题库

年份和题号用于定位原题。课程练习采用重新设计的题面和答案，部分综合题拆出一个可独立练习的步骤。考研 408 和高校自命题物理分别归入「数据结构」和「大学物理」。

| 课程 | 覆盖范围 | 考点参考 |
| --- | --- | --- |
| 数据结构 | 2009–2026 年，每年 4 题 | 2009–2017 年按 [BrushUP 分年卷](https://bu.cnies.org/posts/graduate-entrance/408/real/2009-408/) 核对，2018–2026 年按 [PGCode 分年卷](https://pgcode.cn/exams/408/years/2026/preview) 核对 |
| 大学物理 | 力学、振动和波、热学、电磁学、光学、近代物理各 6 题 | [江苏工业学院 2009](https://gs.cczu.edu.cn/_upload/article/files/05/24/128bc4b347a1b65c3995e6157e69/f418eea5-91d3-4e9f-adee-ceb96785ac19.pdf)、南京理工大学 [2018 A](https://gs.njust.edu.cn/_upload/article/files/d9/e2/9918b2a7477490e47e792883c166/0ce939f3-8fd6-448e-8096-8bb5ec94ec54.pdf)、[2021 A](https://gs.njust.edu.cn/_upload/article/files/5f/c5/7548303f436597689a6e7ed77163/30176e0f-b6d4-42c6-8687-090846381381.pdf)、[2021 B](https://gs.njust.edu.cn/_upload/article/files/5f/c5/7548303f436597689a6e7ed77163/4dca76af-d2ff-482a-a7b6-9e2fa66564a3.pdf)、[南昌航空大学 2023](https://cgxy.nchu.edu.cn/upload/cgxy/pdf/2023/08/04/881%E5%A4%A7%E5%AD%A6%E7%89%A9%E7%90%86%EF%BC%88%E5%85%89%E5%AD%A6%E5%92%8C%E7%94%B5%E7%A3%81%E5%AD%A6%E9%83%A8%E5%88%86%EF%BC%892023%281%29.pdf) |

本地执行迁移后运行 `python -m app.seed`。公网启动入口 `app.launch` 会在迁移后调用 `seed_catalog`，为已有用户补齐缺失的练习和题目关联。注册时复用同一分配流程。重复运行保留已有题目版本、作答和选课状态。新增题目需要独立版本 ID，修正旧答案请遵循下方评分修订流程。

## 作答和复习联调

- 升级已有数据库时，在 backend 目录运行 `python -m alembic upgrade head` 至 0010。原有版本的 `root_version_id` 为空，沿用其自身 ID。旧样例保留单空题 sample-v10，空库初始化的高等数学样例包含双空题 sample-v10-pair。
- 多空题和独立复习的预览、提交及重试字段见 [IF03](../docs/contracts/interfaces.md#if03-作答评分和错题复习)。复习页独立答题会同时提交本题和复习任务，原有回顾操作继续可用。
- POST /api/practice/submissions 接收 IF03 字段，跳过时发送 skipped，主动重做时以新 submissionId 和 redoOf 关联原作答。样例课程 sample-course，练习 demo-a-practice，题目 sample-v1 的正确答案为 A。
- 填空题的答案键可以是单个字符串，或按空位排列的数组。每个空位支持标准答案字符串或包含 `accepted` 等价答案列表的对象，可用 `value` 和 `tolerance` 指定数值容差。作答按空位传入字符串列表，单空也接受单个字符串。数据库保存答对空数与总空数，回执和周报事实按每题满分 1 分换算。
- GET /api/reviews?courseId=sample-course 返回当前用户的复习任务。可用 dueOnly=true 筛选已到期任务。
- POST /api/reviews/{task_id}/actions 接受 complete、ignore 或 postpone。complete 可带 task 建立后同知识点的独立作答 attemptId，完整答对已核对题才计入连续答对。完成结果含 reviewedOnly。postpone 可带北京时间日期 due，最多到今天之后第七天。省略日期时从当前到期日（逾期则从今天）顺延一天。客户端重试应沿用明确的 due。完成和后续安排在同一事务内持久化。
- 周报和计划可调用 `app.review.facts.weekly_facts` 读取北京时间周窗口的事实。传入旧 dataRevision 可重读当时的评分与复习状态。周统计用 originalDue，复习管理用 due。
- 已完成核对的答案键可在服务端事务中调用 `app.practice.revisions.revise_grade` 更正。创建修正版本时设置 `root_version_id=原版本.question_key`，调用时传入当前评分版本和原因。服务端核对题目身份、课程、知识点及题型，纠错后重算待复习进度。更正追加评分和事件，保留原作答、题目版本及提交回执。已完成的复习历史继续可查。
- 运行 python -m pytest 验证权限、提交重试和回滚。设置 STUDYMATE_TEST_POSTGRES_URL 后同一命令也会验证并发重试及同知识点任务唯一性，测试使用独立临时 schema。
- 前端 ReviewQueue.vue 接受 courseId，已挂在课程工作区的复习页签。

## 账号与个人计划

- 默认支持用户名、昵称和密码注册。恢复码只显示一次，使用后换新。服务端只存摘要。已有邮箱账号继续登录。个人资料仅本人可见，学校信息为自填。
- 在公网环境设置 `STUDYMATE_PUBLIC=1` 和 HTTPS 的 `STUDYMATE_WEB_URL`，关闭演示码登录与本机模拟邮件。没有配置 SMTP 时，隐藏邮箱注册、绑定和邮件重置。真实邮件模式的新注册和绑定只接受精确的 `@tongji.edu.cn` 域。真实发信尚未验收。
- 计划按会话用户和课程隔离，周报建议进入下周草案，须本人确认。见[接口和验收记录](../docs/testing/integration/personal-plans.md)。

## 邮箱注册

更新依赖后执行 `python -m alembic upgrade head` 和 `python -m app.seed`。迁移 0007 增加账号与一次性邮件链接表。原会话码登录继续可用。新账号验证成功后才会创建，拥有独立的学习记录。初始化课程题库后可直接练习。

- 本机演示设置 `STUDYMATE_LOCAL_MAIL=1`。模拟邮件仅写入后端用户的 `~/.studymate-mail`，可通过 STUDYMATE_MAIL_DIR 指定其他非公开路径。此模式不验证外部邮箱所有权，不能用于对外部署。
- 实际发信时关闭本机模式，配置 STUDYMATE_WEB_URL（HTTPS 前端根地址）、STUDYMATE_SMTP_HOST、STUDYMATE_SMTP_FROM、STUDYMATE_SMTP_USER、STUDYMATE_SMTP_PASSWORD。使用 SMTP over TLS 465。仅在服务器私有配置中保存凭据。未配置时注册和找回会给出错误，已有账户仍能登录。
- POST /api/accounts/links 接收 email、purpose（register 或 reset），POST /api/accounts/verify 接收 code、password，POST /api/accounts/login 接收 email、password。注册和找回链接单次有效，15 分钟过期。密码用 Argon2id 保存，重置撤销旧会话。频率限制适用于当前单进程演示环境，多进程部署前需在网关统一处理。个人中心可查看会话并退出其他会话。

验证可运行 `python -m pytest -q tests/account/test_accounts.py`。测试使用隔离的临时目录，不会触发外部邮件。
