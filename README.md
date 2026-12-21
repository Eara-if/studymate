# StudyMate

同济大学《系统分析与设计》G12 课程项目。StudyMate 帮助大学生围绕一门课整理资料、制定计划、做题和复习。学生可以加入预置课程，也可以建立个人课程并上传教材或课件。

**课程练习**　在「课程」加入「数据结构」或「大学物理」，即可按年份、知识点和题型练习。题库含 72 道 408 数据结构考点改编题与 36 道高校物理考点改编题。原卷链接随题展示，提交后可查看答案和解析。详见[题源与导入](backend/README.md#课程练习题库)。

**当前进度**　Part I 需求与 Part II 设计资料已归档。Part III 已接入用户名注册、可选校园邮箱、课程资料、练习评分、错题复习、个人周报、持久化计划、[学习圈和参考题库](docs/community.md)、[AI 辅导和个人题库](docs/ai-study.md)。真实模型验证与五人试用尚未完成。见[账号及个人计划验收记录](docs/delivery/personal-plans.md)与[社群及 AI 实验记录](docs/delivery/study-circles.md)。

## 公网联调

[发布与验收说明](docs/deploy-render.md) · [Render 配置](render.yaml)。测试站使用独立数据库，支持用户名注册。请使用测试数据并自行保存恢复码，不要上传个人证件、保密信息或未获授权的文件。

## 加入后从这里开始

1. 在[按负责人列出的任务](docs/tasks.md#按负责人查看)打开自己的 Issue，认领任务并逐项勾选实施步骤。
2. 阅读本模块依赖的[接口交接](docs/interfaces.md)，按[本地启动](#本地启动)确认环境。
3. 从 `main` 切出任务分支，先按模块提交可独立运行的 PR，再接真实接口验收。详见[协作指南](CONTRIBUTING.md)。

- **李佳桐**负责目标、计划、需求追踪与交付整合。从 **SM-04** 开始。
- **王婧雯**负责课程、资料和练习界面。从 **SM-02** 开始。
- **王天宇**负责架构、数据、评分和错题复习。从 **SM-01** 开始。
- **郑涵月**负责 AI、周报与验证。从 **SM-05** 的固定数据样例开始。

## 本地启动

需要 Python 3.12 或 3.13、Node.js 22.12+ 或 24、Git。下面的命令使用本地 SQLite 演示库。已有 PostgreSQL 环境请跳过设置 DATABASE_URL 的一行，按[后端说明](backend/README.md)确认连接。已有环境更新代码后也要安装依赖、运行迁移并更新演示数据。

在仓库根目录打开两个终端。后端使用下面的 PowerShell 命令。

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:DATABASE_URL = "sqlite:///./studymate-demo.sqlite"
$env:STUDYMATE_LOCAL_MAIL = "1"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m app.demo_session demo-a
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

macOS 或 Linux 将 `.\.venv\Scripts\python.exe` 换成 `./.venv/bin/python`。

未登录时点「立即注册」，填写用户名、昵称和至少 15 个字符的密码，离线保存一次性恢复码。无需配置邮件服务。点右上角头像管理个人资料与会话。课程与个人数据需要有效会话。

要测试可选的邮箱流程，选择「使用邮箱注册」并输入邮箱。以上本地模式将邮件写到后端用户主目录的 `.studymate-mail`，不会向外发信。打开最新文本文件中的链接，在 15 分钟内设置 15 至 256 个字符的密码。默认前端地址为 http://localhost:5173，请保持访问地址一致。测试信箱仅供本机演示，勿将验证文件分享或提交。真实发信配置见[后端](backend/README.md#邮箱注册)。

仅在开发环境可点击「使用演示会话码」，将终端输出的临时会话码填入本机页面。会话码有效期 8 小时，退出登录时失效。切换用户可在相同数据库环境运行 `python -m app.demo_session demo-b`。会话码仅供本机演示，请勿上传。

第二个终端启动前端。

```sh
cd frontend
npm ci
npm run dev
```

打开 [http://localhost:5173](http://localhost:5173)。后端健康检查在 [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health)，API 文档在 [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)。

后端运行 `python -m pytest`，前端运行 `npm run build`。后端使用虚拟环境中的 Python。

## 实现与资料

- [开发任务清单](docs/tasks.md)记录负责人、评审人、依赖和合并条件。
- [前端制作流程](docs/frontend-workflow.md)包含页面归属、共用样式、设计技能和浏览器验收。
- [接口交接](docs/interfaces.md)记录 IF01–IF04 的字段、事务与异常约定。
- [验证和演示](docs/validation.md)给出闭环演示、风险实验与证据格式。
- [设计资料索引](docs/README.md)提供可直接浏览的需求规格、统一设计报告、界面模型、接口 JSON 和验证计划。
- [backend](backend/README.md)和 [frontend](frontend/README.md)记录各模块拟落地的位置。
- [GitHub 初始化](docs/github.md)用于发布仓库和创建首批 Issues。
