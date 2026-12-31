# SM-08 五环回放交付记录（课程 → 资料 → 练习 → 复习 → 计划 → 周报）

2026-12-18，执行人 李佳桐，基线 `main` `8e1f63c`（PR #12–#32，含 SM-05 周报、计划落库持久化与资料上传）。本记录同时包含接口层真实 HTTP 回放与浏览器端到端走查的最终结果；证据文件为 `docs/testing/end-to-end/replay.json` 与 `docs/screenshots/end-to-end/`（29 张截图）。

## 环境与限制

| 项目 | 实际情况 |
| --- | --- |
| 数据库 | 本机无 Docker、无 PostgreSQL；`psycopg` 原生驱动被 Windows 应用程序控制策略拦截（`DLL load failed while importing pq`） |
| 本次方案 | 回放脚本在临时目录创建 sqlite 文件，建表、`app.seed`、发会话后通过真实 HTTP 接口访问 uvicorn 子进程；计划使用数据库持久化存储（`PlanStore` 落库），重启后仍在 |
| 与生产差异 | Postgres 的并发与事务用例未在本地复跑；`test_study_postgres.py` 依赖 `STUDYMATE_TEST_POSTGRES_URL`，本轮跳过（全量测试 2 skipped 之一） |
| 后端测试 | `python -m pytest -q`：**347 passed, 3 failed, 2 skipped**；3 条失败均为 `experiments/p05/test_scoring.py` 的 `FileNotFoundError`（实验数据路径依赖工作目录，与本轮改动无关，已记入问题汇总） |
| SM-04 新增测试 | `tests/planning/test_planning_sm04.py` **15 passed**；与既有 `test_planning.py`、`test_planning_e2e.py`、`test_planning_auth.py`、`test_reports.py` 合计 **257 passed** |
| P01 矩阵 | `python -m experiments.p01.matrix`：24 组，pytest 共 216 种组合，**硬约束违规 0 条** |
| 前端构建 | `vue-tsc --noEmit` 0 错误；`vite build` 成功（`index-*.js` 218.47 kB / gzip 77.50 kB，`index-*.css` 37.74 kB / gzip 8.31 kB） |
| 浏览器走查 | `node scripts/browser/course-smoke.mjs` 打印 `PASS browser: ...`（注册、找回、资料/画像、个人周报、预算档位、取消与确认、选课、PDF 上传与来源、键盘操作、断点续答、响应丢失、15 次唯一练习提交、多空作答、复习重试、重做、自定义筛选、自评、更正、周到计划、手动建计划与修改、审核分享、退出、第二账号）。本机在 DSH shell 下需把 `TEMP/TMP/TMPDIR` 设为工作区可写目录，走查结束后脚本 `rmSync` 因 sqlite/uvicorn 文件占用报 `EPERM`（退出码 1），产品功能测试本身已 PASS；已记入问题汇总 ISS-04 |

浏览器截图证据（`docs/screenshots/end-to-end/`）：`account/login.png`、`account/register-mobile.png`、`courses/course.png`、`planning/report-plan.png`、`planning/week.png`、`review/review-mobile.png`、`practice/practice-setup-mobile.png`、`courses/source.png`、`practice/assessment-mobile.png`、`community/circle-mobile.png`、`community/community-review.png` 等共 29 张。

## 接口回放结果（28 步，0 个非预期失败）

| 环 | 步骤 | 结果 |
| --- | --- | --- |
| 鉴权 | 匿名 `GET /api/courses/sample-course/active-plan` | **401**；会话只对本人有效 |
| 课程 | `GET /api/courses`、`GET /api/courses/sample-course` | 200；返回课程含 sample-course 与 demo-a 私有课程，`title` 为「高等数学」 |
| 资料 | `GET /api/courses/{course}/materials/{material}/file` | 本人资料 200 且内容一致；读他人资料 404（按设计隔离） |
| 练习 | `POST /api/practice/submissions` | 错答 200（score 0，生成复习任务）；原样重试返回**同一回执**；同 `submissionId` 换答案 409；正确作答 200（score 1） |
| 复习 | `POST /api/reviews/{id}/actions` | 延迟 +3 天 200 且 `due` 更新；+30 天 422（超出 7 天窗口）；完成 200→`completed` 并新增 1 条后续任务；`dueOnly=true` 返回到期列表 |
| 计划 | 生成草案 → 编辑 → 确认 → 冲突 → 换版 → 在用计划 | 201/200/201；旧 `If-Match` 412；`expectedVersion` 过期 409；已确认草案再确认 409 `E_DRAFT_NOT_DRAFT`；`planVersionId=1` 确认后 `planVersionId=2` 生效并取代 1；`active-plan` 返回最新版本 |
| 周报 | `GET /api/reports/weekly?courseId=sample-course` | **200**，本人周报读取成功（SM-05 已接通） |
| 重启 | 停止并重启 uvicorn（同一 sqlite 文件） | 重启前后复习任务均 2 条；计划 `planVersionId=2` 仍在（已持久化）；资料内容一致；匿名访问重启后仍 401 |

数据库事实核对（回放后直接查库）：`courses=5`、`attempts=2`、`grades=2`、`receipts=2`、`reviewTasks=2`、`events=4`。两次提交对应 2 条作答与 2 条回执，重试没有新增行，符合幂等投影预期。

## SM-04 计划测试覆盖（`backend/tests/planning/test_planning_sm04.py`，15 passed）

- 异常时间输入：`9:00`、`24:01`、`24:00–24:00`、结束不晚于开始、`weekday` 越界均 422；`23:59–24:00` 合法但产生「短于 15 分钟」提示。
- 时长与预算边界：`weeklyBudgetHours` 0.49 / 168.01 / 3.3333333 与 `weeklyBudgetMinutes` 29 / 20.5 / 10081 均 422；空范围、重复范围 422；空可用时段 201 且不产生任务并带提示。
- `weekStart` / `examDate` 边界：非周一 422、过去日期 422、超过 365 天 422、+365 天 201、`2026-02-30` 422。
- 多课程时间冲突与总时长：同一周同一时段 100 小时的在用计划触发「与《高等数学》的在用计划有任务时间重叠」与「超过一周总时长」告警；不同星期/不同周/已归档课程/其他用户均不误报。
- 编辑、拒绝与重新生成：过期 `If-Match` 412；拒绝后草案 `rejected`，不能再编辑或确认（409），在用计划不变；修改输入后重新生成并确认，旧版本被取代。
- 计划与复习、周报联动：`GET /api/reviews?courseId=...&dueOnly=true` → 计划草案按 30 分钟优先排入复习并保留 `originalDueDate`；周报 `plan-suggestion` 带出 `kind=review` 且 `taskId` 一致；调用 `POST /api/reports/weekly/{id}/plan-draft` 生成下一周计划会自动合并该复习任务并去重，**确认后成为下一周在用计划**（`planVersionId` 与任务日期均核对）。
- 跨月与逾期：跨月截止的复习可排在本周周一/周二；逾期复习排在周一，`reason` 以「逾期复习」开头。逾期复习仅能排周一的保守规则已记入问题汇总 ISS-01。

## 需求到实现、测试的追踪

| 需求 | 设计 | 实现 | 证据 |
| --- | --- | --- | --- |
| IF01 计划确认 | `docs/baseline/shared-design.md`、`docs/contracts/interfaces.md` | `backend/app/planning/`、`frontend/src/features/planning/` | 本记录「计划」「计划鉴权」环、`backend/tests/planning/test_planning_sm04.py`、`test_planning.py`、`test_planning_e2e.py`、`test_planning_auth.py`、[计划确认交付记录](../../delivery/p01/README.md) |
| IF02 资料入库 | `docs/contracts/interfaces.md` | `backend/app/materials/`、`frontend/src/features/materials/` | 回放「资料」环；浏览器走查覆盖 PDF 上传、来源跳转、失败页提示 |
| IF03 作答评分 | `docs/contracts/interfaces.md` | `backend/app/practice/api.py` | 回放「练习」环；浏览器走查覆盖错答、重试、多空、自评与更正 |
| IF04 复习调度 | `docs/contracts/interfaces.md` | `backend/app/review/api.py`、`frontend/src/features/review/ReviewQueue.vue` | 回放「复习」环；`test_planning_sm04.py` 联动用例；浏览器走查覆盖复习入口与复习重试 |
| IF05 周报 | `docs/contracts/interfaces.md` | `backend/app/reports/`、`frontend/src/features/reports/` | 回放「周报」环 200；周报到下一周计划完整流程（建议→草案→确认→在用计划）用例；浏览器走查 `planning/week.png`/`planning/report-plan.png` |
| NFR-STATE-01 一致性 | 幂等回执与版本冲突 | 练习 `Receipt`、计划 `If-Match`/`expectedVersion`、周报合并去重 | 同 ID 重试同一回执、412/409 分支、版本替换、重启后一致性、查库行数、重复提交去重 |
| P04 回放场景 | `docs/testing/validation.md` | 本脚本 + 浏览器走查脚本 | 本记录全部；更正与 Worker 重启场景由浏览器走查与后端测试覆盖，计划重启已持久化 |

## 复跑

在 `backend` 目录执行（Windows 下先设置 `PYTHONIOENCODING=utf-8` 避免控制台乱码）：

```powershell
python -m experiments.p04.replay --out ../docs/testing/end-to-end/replay.json
python -m experiments.p01.matrix
python -m pytest -q tests/planning/test_planning_sm04.py tests/planning/test_planning.py tests/planning/test_planning_e2e.py tests/planning/test_planning_auth.py tests/reports/test_reports.py
```

浏览器走查（仓库根目录，需要 Playwright 与后端 venv 的 Python）：

```powershell
node scripts/browser/course-smoke.mjs
```

退出码 0 表示没有非预期失败（本机清理阶段可能因文件占用打印 EPERM，此时以 `PASS browser` 行为准）。脚本使用临时目录里的 sqlite 文件，不会污染仓库或本地数据。

## 已发现但未在代码中处理的问题

见 [系统测试问题汇总与分工](issues.md)。摘要：逾期复习仅能排周一的规则偏保守（ISS-01，待确认）；Postgres 并发用例本机无法复跑（ISS-02）；SM-09 实验测试路径失败（ISS-03）；联调脚本临时目录与清理问题（ISS-04）；计划页到期复习需手动刷新（ISS-05）。阻断项为 0。
