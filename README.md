# StudyMate

同济大学《系统分析与设计》G12 课程项目。StudyMate 把课程资料、练习、错题复习和每周计划放在同一个工作区。学生可以加入高等数学、数据结构或大学物理，也可以创建个人课程，上传 PDF 或 PPTX。

[功能预览](#功能预览) · [本地启动](#本地启动) · [PoC 实验](#poc-实验) · [需求与验收](#需求与验收) · [开发与测试](#开发与测试) · [汇报提纲与演示脚本](docs/project/presentation.md)

## 功能预览

第一次体验可以从「课程」加入数据结构，按年份或知识点选题。提交后查看解析，答错的题会进入复习队列。完成复习后，打开「本周记录」，用周报建议生成下周计划，检查可用时段后确认。

| 功能 | 使用说明 | 界面截图 |
| --- | --- | --- |
| 账号 | 用用户名注册，保存恢复码。邮箱验证可选 | [登录与个人中心](docs/screenshots/end-to-end/account/) |
| 课程与资料 | 选择预置课程，或在个人课程中上传资料并查看来源 | [课程与资料](docs/screenshots/end-to-end/courses/) |
| 练习 | 按年份、知识点和题型筛选，提交后查看答案与解析。[题源说明](backend/README.md#课程练习题库) | [选题与作答](docs/screenshots/end-to-end/practice/) |
| 错题复习 | 查看到期任务，重新作答或推迟复习 | [复习队列](docs/screenshots/end-to-end/review/) |
| 周报与计划 | 根据本周记录生成计划草案，手动调整任务和时间 | [周报与排程](docs/screenshots/end-to-end/planning/) |
| 学习圈 | [加入学习圈、分享资料与参考题](docs/guides/community.md) | [学习圈与审核](docs/screenshots/end-to-end/community/) |
| AI 辅导 | [基于个人课程资料提问、出题与管理题库](docs/guides/ai-study.md) | [辅导与出题](docs/screenshots/end-to-end/ai/) |

截图取自 [SM-08 联调记录](docs/testing/end-to-end/README.md)。[课程入口早期截图](docs/screenshots/course-entry/)和[前端专项验收截图](docs/screenshots/frontend/)按原验证批次单独存放。

## 本地启动

准备 Git、Python 3.12 或 3.13、Node.js 22.12+（22 系列）或 24。下面使用本地 SQLite 演示库。使用 PostgreSQL 时请按[后端说明](backend/README.md#postgresql-与演示数据)配置连接。

### 后端

在仓库根目录打开 PowerShell，执行以下命令。已有虚拟环境时可跳过创建步骤。

```powershell
cd backend
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements-dev.txt
$env:DATABASE_URL = "sqlite:///./studymate-demo.sqlite"
$env:STUDYMATE_LOCAL_MAIL = "1"
& $python -m alembic upgrade head
& $python -m app.seed
& $python -m app.demo_session demo-a
& $python -m uvicorn app.main:app --reload
```

在 macOS 或 Linux 上使用以下命令。

```sh
cd backend
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
export DATABASE_URL="sqlite:///./studymate-demo.sqlite"
export STUDYMATE_LOCAL_MAIL=1
python -m alembic upgrade head
python -m app.seed
python -m app.demo_session demo-a
python -m uvicorn app.main:app --reload
```

### 前端

在仓库根目录另开一个终端，保留后端进程。

```sh
cd frontend
npm ci
npm run dev
```

打开 [StudyMate](http://localhost:5173)，选择「使用演示会话码」，填入后端终端输出的临时码。会话码有效期为 8 小时，退出后失效，请勿分享。也可以选择「立即注册」，设置 15–256 个字符的密码并离线保存恢复码。

本地邮箱模式将验证邮件写入用户主目录下的 `.studymate-mail`。如需验证邮箱，请在 15 分钟内打开最新邮件中的链接。详见[邮箱注册](backend/README.md#邮箱注册)。

服务检查可访问[健康检查](http://127.0.0.1:8000/api/health)和[本地 API 文档](http://127.0.0.1:8000/docs)。

## PoC 实验

[交付目录](docs/delivery/)按实验编号归档。每个目录的 README 记录实验方法、结果和局限。跨实验报告只保留一份，涉及的实验共用同一份记录。

| 编号与主题 | 结果与证据 | 复现与说明 |
| --- | --- | --- |
| [P01 计划排程](docs/delivery/p01/README.md) | [24 组边界时间表](docs/delivery/p01/README.md#p0124-组边界时间表) · [排程与选题对照](docs/delivery/p02/README.md) | [排程矩阵脚本](backend/experiments/p01/matrix.py) |
| [P02 学习诊断与选题](docs/delivery/p02/README.md) | [对照图](docs/delivery/p02/comparison.svg) · [回归记录](docs/delivery/p02/regression.md) | [诊断与选题](backend/experiments/p02/) · [联合评测](backend/experiments/adaptive/) |
| [P03 知识点前置关系](docs/delivery/p03/README.md) | [40 条审核记录](docs/delivery/p03/review.csv) | [前置关系校验](backend/experiments/p03/) · [离线实验](backend/experiments/README.md) |
| [P04 数据一致性与恢复](docs/delivery/p04/README.md) | [结论 PDF](docs/delivery/p04/report.pdf) · [逐项记录](docs/delivery/p04/cases.csv) · [执行证据](docs/delivery/p04/evidence/) | [并发、重启与接口回放](backend/experiments/p04/) |
| [P05 AI 质量与性能](docs/delivery/p05/README.md) | [调用与检索记录](docs/delivery/p05/evidence/) · [待填评分表](docs/delivery/p05/reviews/) | [验证计划](docs/contracts/ai-validation-plan.json) · [评测工具](backend/experiments/p05/README.md) |
| [P06 社群试用](docs/delivery/p06/README.md) | [U04、U05 试用记录](docs/delivery/p06/trials.csv) | [试用方案与结论](docs/delivery/p06/README.md) · [P03 与 P06 交接记录](docs/project/poc-handover.md) |

P05 的性能测试未达到响应时间目标，内容质量待两人独立评分。P06 已归档两名参与者的记录，五人整体结论仍待补齐。

## 需求与验收

| 查找内容 | 资料入口 |
| --- | --- |
| 需求与设计 | [设计索引](docs/README.md) · [需求规格](docs/baseline/srs.md) · [系统设计报告](docs/baseline/design-report.md) · [界面设计](docs/baseline/ui-ux.md) |
| 接口与验证标准 | [接口交接](docs/contracts/interfaces.md) · [AI 接口](docs/contracts/ai-interfaces.json) · [AI 验证计划](docs/contracts/ai-validation-plan.json) |
| 综合验收 | [验证与演示总表](docs/testing/validation.md) · [基础功能](docs/testing/integration/foundations.md) · [五环回放数据](docs/testing/end-to-end/replay.json) · [问题汇总](docs/testing/end-to-end/issues.md) |
| 业务联调 | [账号与个人计划](docs/testing/integration/personal-plans.md) · [计划确认](docs/delivery/p01/README.md) · [课程与练习](docs/testing/integration/frontend-results.md) · [学习圈](docs/testing/integration/study-circles.md) |
| 功能回归 | [课程题库](docs/testing/features/course-bank-integration.md) · [计划分配](docs/testing/features/plan-balance.md) · [学习搭子](docs/testing/features/study-companion.md) · [计划与复习联动](docs/testing/pr33/README.md) |
| 专项回归 | [考前复习](docs/testing/features/exam-review.md) · [前端联调清单](docs/testing/integration/frontend-checklist.md) · [浏览器验收截图](docs/screenshots/) |

## 开发与测试

| 目录 | 内容 |
| --- | --- |
| [frontend/src/features/](frontend/src/features/) | Vue 3 与 TypeScript 功能页面。参见[前端说明](frontend/README.md)和[制作流程](docs/guides/frontend-workflow.md) |
| [backend/app/](backend/app/) | FastAPI 接口、业务逻辑和数据模型。[数据库迁移](backend/migrations/versions/)按版本排列 |
| [backend/tests/](backend/tests/) | 业务与集成测试。[运行环境测试](backend/tests/operations/)覆盖健康检查、Neon 连接配置和周报演示数据导入 |
| [backend/experiments/](backend/experiments/) | 按编号收录的 PoC 脚本，以及跨实验的学习算法对比和考前复习模拟 |
| [backend/scripts/](backend/scripts/) | 本地与线上周报演示数据脚本 |
| [scripts/](scripts/) | [浏览器走查](scripts/browser/)、部署检查和 GitHub 任务管理 |

在 `backend/` 目录使用虚拟环境中的 Python 安装实验依赖并执行测试。

```sh
python -m pip install -r experiments/requirements.txt
python -m pytest -q -rs
```

PowerShell 未激活虚拟环境时，将上面的 `python` 换成 `.\.venv\Scripts\python.exe`。PostgreSQL 并发测试需要配置专用测试库 `STUDYMATE_TEST_POSTGRES_URL`。在 `frontend/` 运行 `npm run build` 检查类型并构建前端。在仓库根目录运行 `python scripts/publish_issues.py --check` 校验任务清单。

- **协作**　[贡献指南](CONTRIBUTING.md) · [任务与分工](docs/project/tasks.md#按负责人查看) · [公共文件分工](docs/project/shared-files.md) · [团队评审记录](docs/project/pull-requests.md) · [变更日志](CHANGELOG.md)
- **部署**　[GitHub 初始化](docs/guides/github-setup.md) · [Render 部署与验收](docs/guides/render-deployment.md) · [部署配置](render.yaml)。公网测试请使用合成数据或获授权的资料。
