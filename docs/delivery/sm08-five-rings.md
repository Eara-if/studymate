# SM-08 五环回放交付记录（课程 → 资料 → 练习 → 复习 → 计划）

2026-12-14，执行人 李佳桐，基线 `origin/main` `3eb30a0`（含 PR #12–#16），回放脚本在 PR #17 分支上扩展。

本记录只覆盖**接口层**的真实 HTTP 回放，不替代浏览器走查，也不覆盖尚未合入的周报（SM-05）与 AI（SM-06）。所有结果由脚本 `backend/scripts/sm08_replay.py` 生成，证据文件 `docs/delivery/sm08-five-rings.json`，可重复执行。

## 环境与限制

| 项目 | 实际情况 |
| --- | --- |
| 数据库 | 本机无 Docker、无 PostgreSQL；`psycopg` 原生驱动被 Windows 应用程序控制策略拦截（`DLL load failed while importing pq`），`app/db.py` 默认的 `postgresql+psycopg` 连接串一导入即失败 |
| 本次方案 | `DATABASE_URL=sqlite:///<临时文件>` 启动 uvicorn，建表、`app.seed`、发会话后逐一调用真实 HTTP 接口 |
| 与生产差异 | Postgres 的并发与事务用例未在本地复跑；`test_study_postgres.py` 依赖 `STUDYMATE_TEST_POSTGRES_URL`，本轮跳过 |
| 后端测试 | `python -m pytest -q`：**250 passed, 1 skipped**（跳过的是上面的 Postgres 并发用例） |
| 前端构建 | `vue-tsc --noEmit` 0 错误；`vite build` 成功 |

## 回放结果（28 步，0 个非预期失败）

| 环 | 步骤 | 结果 |
| --- | --- | --- |
| 鉴权 | 匿名 `GET /api/courses/{course}/active-plan` | **401**；会话只对本人有效 |
| 课程 | `GET /api/courses`、`GET /api/courses/sample-course` | 200；返回 sample-course 与 demo-a 私有课程，`title` 一致 |
| 资料 | `GET /api/courses/{course}/materials/{material}/file` | 本人资料 200 且内容一致；读他人资料 404（按设计隔离） |
| 练习 | `POST /api/practice/submissions` | 错答 200（score 0，生成复习任务）；原样重试返回**同一回执**；同 `submissionId` 换答案 409；正确作答 200（score 1） |
| 复习 | `POST /api/reviews/{id}/actions` | 当日完成 200→`completed` 并新增 1 条后续任务；`postpone` 到 +3 天 200 且 `due` 更新；+30 天 422（超出 7 天窗口） |
| 计划 | 生成草案 → 编辑 → 确认 → 冲突 → 拒绝 / 换版 → 在用计划 | 201/200/201；旧 `If-Match` 412；`expectedVersion` 过期 409；已确认草案再确认 409 `E_DRAFT_NOT_DRAFT`；拒绝 200 且草案 `rejected`；`planVersionId=1` 确认后 `planVersionId=2` 生效并取代 1；`active-plan` 返回最新版本 |
| 计划鉴权 | 无会话访问草案 | **401** |
| 重启 | 停止并重启 uvicorn（同一 sqlite 文件） | 复习任务一致、资料内容一致；计划 `hasActivePlan=false`（`PlanStore` 为内存实现，预期内丢失） |
| 周报 | `GET /api/reports` | 404 —— **未接通**，SM-05 尚未合入，不做伪造 |

数据库事实核对（回放后直接查库）：`courses=3`、`attempts=2`、`grades=2`、`receipts=2`、`reviewTasks=2`、`events=4`。两次提交对应 2 条作答与 2 条回执，重试没有新增行，符合幂等投影预期。

## 需求到实现、测试的追踪

| 需求 | 设计 | 实现 | 证据 |
| --- | --- | --- | --- |
| IF01 计划确认 | `docs/baseline/shared-design.md`、`docs/interfaces.md` | `backend/app/planning/`、`frontend/src/features/planning/` | 本记录「计划」「计划鉴权」环、`backend/tests/test_planning.py`、`test_planning_e2e.py`、`test_planning_auth.py`、[计划确认交付记录](plan-confirmation.md) |
| IF02 资料入库 | `docs/interfaces.md` | `backend/app/materials/parse.py`、`frontend/src/features/materials/` | 本记录「资料」环（读取与隔离）；上传接口仍待补 |
| IF03 作答评分 | `docs/interfaces.md` | `backend/app/practice/api.py` | 本记录「练习」环、`backend/tests/test_study.py` |
| IF04 复习调度 | `docs/interfaces.md` | `backend/app/review/api.py`、`frontend/src/features/review/ReviewQueue.vue` | 本记录「复习」环；前端已挂到课程工作区「错题复习」页签 |
| IF05 周报 | `docs/interfaces.md` | 未合入 | **未接通** |
| NFR-STATE-01 一致性 | 幂等回执与版本冲突 | 练习 `Receipt`、计划 `If-Match`/`expectedVersion` | 同 ID 重试同一回执、412/409 分支、版本替换、重启后一致性与查库行数 |
| P04 回放场景 | `docs/validation.md` | 本脚本 | 本记录全部；更正与 Worker 重启场景依赖 SM-03/SM-05，计划重启一致性受内存存储限制 |

## 复跑

在 `backend` 目录执行（Windows 下先设置 `PYTHONIOENCODING=utf-8` 避免控制台乱码）：

```powershell
python -m scripts.sm08_replay --out ../docs/delivery/sm08-five-rings.json
```

退出码 0 表示没有非预期失败；脚本使用临时目录里的 sqlite 文件，不会污染仓库或本地数据。

## 已发现但本轮未处理的问题

1. **周报未接通**：`GET /api/reports` 404，等 SM-05 合入后补跑第 6 环并更新本记录。
2. **资料上传接口缺失**：`app/materials/` 目前只有 `parse.py`，`MaterialImporter.vue` 没有对应后端接口，闭环演示第 1 步的「上传合成资料」暂不可执行。
3. **计划为内存实现**：`PlanStore` 不落库，重启后草案与在用计划丢失；回放已把该行为记录为预期内限制，迁移到数据库时复用同一批断言。
4. **本地无法跑 Postgres**：`psycopg` DLL 被应用程序控制策略拦截，需换纯 Python 驱动（如 `pg8000`）或放开策略后才能复跑并发用例。
5. **`PlanningPage` 的 `courseId` 来自课程名**：接真实课程列表后需要换成后端 `courseId`，回放中仍用课程名直接命中课程。

## 下一步

- SM-05 合入后补跑周报环，并把 `docs/validation.md` 的「部分执行」改为「已执行」。
- 计划表落库，把「重启后计划消失」从已知限制变为已修复项。
- 浏览器走查补齐 `docs/validation.md` 第 1–3 步的界面证据。
