# SM-04 / SM-08 交付记录：计划确认与闭环回放

记录人：李佳桐。评审：王天宇（事务）、郑涵月（报告建议）、王婧雯（界面）。
分支：`feat/sm-04-plan-confirmation`。执行日期：2026-12-09，本机 Windows + Python 3.14.7 + pytest 9.2.0。

## 范围

- **SM-04**：目标、可用时段与计划确认。后端 `backend/app/planning/`，前端 `frontend/src/features/planning/`。
- **SM-08**：计划闭环的端到端回放与交付记录。本文档与 [验证和演示](../../testing/validation.md) 的 P01 / P04 条目。

## 已执行结果

| 实验 | 位置 | 结果 |
| --- | --- | --- |
| 后端全部测试 | `backend/tests/` | `231 passed`，无失败 |
| P01 / SM-04 | `backend/tests/planning/test_planning.py::test_hard_constraints_zero_violations` | 6 组可用时段 × 4 组预算 = **24 组边界时间表**，再与 3 组到期复习、3 组待补内容组合，共 216 组；**硬约束违规 0** |
| P01 表格 | `backend/experiments/p01/matrix.py` | 24 组的容量、预留、可用分钟、已排入、未覆盖与违规数，见下方表格 |
| P04 / SM-08 | `backend/tests/planning/test_planning_e2e.py` | 闭环、幂等重试、412、409、版本替换、投影一致性全部通过；重启场景记录为当前实现的已知限制 |
| 拒绝流程 | `backend/tests/planning/test_planning.py::test_reject_keeps_active_plan`、`test_reject_after_confirm_blocked` | 草案置为 `rejected`、在用计划不受影响、已处理草案不能再编辑或确认 |
| 保存回滚 | `backend/tests/planning/test_planning.py::test_failed_commit_rolls_back_previous_plan` | 提交中途抛错后，在用版本、活动指针与草案状态全部复原，重试仍可用同一 submissionId |
| 前端类型检查 | `frontend/`（Node 24.24.0 + vue-tsc 3.x） | `vue-tsc --noEmit` 0 错误 |
| 前端生产构建 | `frontend/`（Vite 7.3.8） | `vite build` 成功：`dist/index.html` 0.40 kB、CSS 5.25 kB、JS 87.57 kB（gzip 33.79 kB） |

## P01：24 组边界时间表

固定条件：计划周 2026-01-05（周一），考核日期 2026-03-06，学习范围「函数、极限」，到期复习 3 项（15 + 45 + 30 分钟，含一项逾期），待补内容 3 项（前置 30、薄弱 45、未学 30 分钟）。

| 编号 | 可用时段 | 每周预算 | 容量 | 预留 | 可用分钟 | 已排入 | 未覆盖 | 违规 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 整周晚间 19:00-22:00 | 0.5 小时 | 30 | 0 | 1260 | 15 | 5 | 0 |
| 2 | 整周晚间 19:00-22:00 | 1 小时 | 60 | 0 | 1260 | 60 | 4 | 0 |
| 3 | 整周晚间 19:00-22:00 | 2 小时 | 120 | 15 | 1260 | 90 | 3 | 0 |
| 4 | 整周晚间 19:00-22:00 | 5 小时 | 300 | 60 | 1260 | 267 | 0 | 0 |
| 5 | 周一 20:00-21:30 | 0.5 小时 | 30 | 0 | 90 | 15 | 5 | 0 |
| 6 | 周一 20:00-21:30 | 1 小时 | 60 | 0 | 90 | 60 | 4 | 0 |
| 7 | 周一 20:00-21:30 | 2 小时 | 120 | 15 | 90 | 90 | 3 | 0 |
| 8 | 周一 20:00-21:30 | 5 小时 | 300 | 60 | 90 | 90 | 3 | 0 |
| 9 | 整周 07:30-08:30 与 21:00-22:00 两段 | 0.5 小时 | 30 | 0 | 840 | 15 | 5 | 0 |
| 10 | 整周 07:30-08:30 与 21:00-22:00 两段 | 1 小时 | 60 | 0 | 840 | 60 | 4 | 0 |
| 11 | 整周 07:30-08:30 与 21:00-22:00 两段 | 2 小时 | 120 | 15 | 840 | 90 | 3 | 0 |
| 12 | 整周 07:30-08:30 与 21:00-22:00 两段 | 5 小时 | 300 | 60 | 840 | 267 | 0 | 0 |
| 13 | 仅周末 09:00-18:00 | 0.5 小时 | 30 | 0 | 1080 | 30 | 5 | 0 |
| 14 | 仅周末 09:00-18:00 | 1 小时 | 60 | 0 | 1080 | 60 | 4 | 0 |
| 15 | 仅周末 09:00-18:00 | 2 小时 | 120 | 15 | 1080 | 105 | 3 | 0 |
| 16 | 仅周末 09:00-18:00 | 5 小时 | 300 | 60 | 1080 | 171 | 2 | 0 |
| 17 | 整周 12:00-12:10（短于粒度） | 0.5 小时 | 30 | 0 | 70 | 0 | 6 | 0 |
| 18 | 整周 12:00-12:10（短于粒度） | 1 小时 | 60 | 0 | 70 | 0 | 6 | 0 |
| 19 | 整周 12:00-12:10（短于粒度） | 2 小时 | 120 | 15 | 70 | 0 | 6 | 0 |
| 20 | 整周 12:00-12:10（短于粒度） | 5 小时 | 300 | 60 | 70 | 0 | 6 | 0 |
| 21 | 没有可用时段 | 0.5 小时 | 30 | 0 | 0 | 0 | 6 | 0 |
| 22 | 没有可用时段 | 1 小时 | 60 | 0 | 0 | 0 | 6 | 0 |
| 23 | 没有可用时段 | 2 小时 | 120 | 15 | 0 | 0 | 6 | 0 |
| 24 | 没有可用时段 | 5 小时 | 300 | 60 | 0 | 0 | 6 | 0 |

合计 24 组，硬约束违规 0 条。「可用分钟」是原始窗口长度之和；17–20 组的每个窗口只有 10 分钟，低于 15 分钟粒度，因此全部丢弃、已排入为 0，这与规则一致。表格由 `backend/experiments/p01/matrix.py` 生成，可复跑核对。

每组案例断言的不变式：

1. 任务落在当日的可用时段内，且开始、结束按 15 分钟粒度对齐；
2. 同一天的任务不重叠，总分钟数不超过每周预算；
3. 预留的错题时间为预算的 20%（向下对齐 15 分钟），待补内容不占用预留；
4. 错题练习组固定 36 分钟、每个有复习的日期最多一组，且只使用预留时间；
5. 到期复习不晚于原复习截止日；逾期复习安排在本周第一天；
6. 任务不晚于考核日期；装不下的条目进入「本周未覆盖」并保留原复习截止日。

## P04 覆盖的回放场景

| 场景 | 断言 |
| --- | --- |
| 草案生成 | `draftRevision = 1`、`baseActivePlanVersionId = null`、草案不改变在用计划 |
| 编辑草案 | 只提高 `draftRevision`，未提供的字段沿用上次输入，重新生成任务 |
| 拒绝草案 | 带 `If-Match` 拒绝后 `status = rejected`，在用计划不变；revision 过期返回 **412**，已处理草案再拒绝、编辑或确认返回 **409** |
| 草案过期确认 | `If-Match` 与当前 revision 不一致返回 **412**（`E_DRAFT_REVISION_STALE`） |
| 生效版本过期确认 | `expectedVersion` 与当前在用版本不一致返回 **409**（`E_PLAN_VERSION_CONFLICT`） |
| 请求里的 planVersionId 与会话不符 | 返回 **409**（`E_PLAN_VERSION_MISMATCH`） |
| 同 submissionId 重试 | 返回既有确认，`replay = true`，不新建版本 |
| 确认新计划 | 旧版本 `superseded`，新版本 `active`，`supersededPlanVersionId` 指向旧版本 |
| 保存回滚 | 提交中途抛错后旧版本仍 `active`、活动指针不变、草案仍 `draft`；重试成功并作废旧版本 |
| 查询投影 | 在用计划的任务清单与确认回执逐项一致 |
| 进程重启 | 当前内存实现丢失计划与确认事件，`/active-plan` 返回无在用计划、旧草案 404 —— 需持久化存储后才满足 P04 的重启要求 |

## 追踪矩阵

| 需求 / 设计 | 实现 | 测试 |
| --- | --- | --- |
| IF01 草案字段与确认请求 | `backend/app/planning/models.py` | `test_planning_e2e.py::test_openapi_documents_camel_case_fields` |
| BR-15 目标与时段约束 | `backend/app/planning/rules.py` | `test_planning.py::test_goal_hard_rules` |
| ADR-02 三层贪心装槽 | `backend/app/planning/scheduler.py` | `test_planning.py::test_hard_constraints_zero_violations` |
| 版本、冲突与幂等（412 / 409） | `backend/app/planning/store.py`、`router.py` | `test_planning.py::test_draft_lifecycle_and_conflicts`、`test_planning_e2e.py` |
| 草案拒绝与在用计划保持 | `backend/app/planning/store.py::reject`、`router.py` | `test_planning.py::test_reject_keeps_active_plan`、`test_reject_after_confirm_blocked` |
| 保存回滚 | `backend/app/planning/store.py::_snapshot` / `_restore` | `test_planning.py::test_failed_commit_rolls_back_previous_plan` |
| 界面：时段编辑、任务理由、未覆盖、拒绝与文字状态 | `frontend/src/features/planning/` | `vue-tsc --noEmit` 与 `vite build` 通过；浏览器内交互未手工走查 |
| 统一外壳与主题：从课程工作区进入计划页、颜色改用 `theme.css` 变量 | `frontend/src/features/courses/CourseHub.vue`（`workspace-nav`）、`features/planning/` | 计划页作为课程工作区的一个分页，不再依赖 `?course=` 地址参数；规划组件内无硬编码颜色 |

## 未执行与阻塞

- 基础闭环演示的第 1–3 步依赖 SM-03（作答评分回执）、SM-05（周报），这些模块尚未合入本分支，跨模块联调待对应 PR 合并后补跑；SM-02（课程入口与资料导入）已合入 `main`，本分支已 rebase 到包含它的版本。
- P04 的「更正」「跨周推迟」依赖 SM-03 的作答更正与 SM-05 的周报快照，暂无法在本分支复跑。
- 前端只验证到构建层：`vue-tsc --noEmit` 与 `vite build` 均通过，但浏览器内的点击流程（切换课程分页、编辑时段、生成、确认、拒绝）尚未手工走查，需要连后端做一次人工验收。
- 本机（Windows）的 Application Control 策略曾拦截 rollup 的原生模块 `rollup.win32-x64-msvc.node`（`ERR_DLOPEN_FAILED`）；rebase 到含 SM-02 的 `main` 后，按当前锁文件 `vite build` 可直接通过。若再次被拦截，可临时用 `overrides: {"rollup": "npm:@rollup/wasm-node@4.70.1"}` 验证，验证后还原 `package.json` / `package-lock.json`，仓库依赖与 CI 仍使用标准 rollup。
- 计划存储为进程内存实现；重启回放要求持久化事务存储，属于后续 SM-05 共享聚合与数据库接线的工作。
- 团队 PR 汇总与讲解材料待各人 PR 建好后补充。

## 复跑方式

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

单独重跑 P01 与 P04：

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/planning/test_planning.py -k hard_constraints
.\.venv\Scripts\python.exe -m pytest -q tests/planning/test_planning_e2e.py
.\.venv\Scripts\python.exe experiments/p01/matrix.py
```

接口文档：启动后端后查看 `/docs`，本轮新增 6 个 IF01 端点（草案生成、读取、编辑、确认、拒绝、在用计划）。

前端构建：

```powershell
cd frontend
npm ci
npm run build   # vue-tsc --noEmit && vite build
```

本机若被 Application Control 拦截 rollup 原生模块，按上文的 wasm 覆盖方式临时验证，或直接在 CI（Node 24）里确认。

## 2026-12-18 收尾回归（最新 main）

以上「未执行与阻塞」部分为 2026-12-09 基线状态；最新 `main` `8e1f63c` 上相关依赖已全部合入，收尾回归结果如下：

- 计划生成、编辑、确认、拒绝及重新生成：`backend/tests/planning/test_planning_sm04.py` 15 条全部通过（含拒绝后阻塞再编辑/确认、重新生成并替换在用版本）；计划/周报相关测试合计 257 passed。
- 多课程冲突、学习时长限制、异常时间/预算/日期输入：同一测试文件覆盖并通过；P01 矩阵 24 组硬约束违规 0。
- 计划与错题复习、周报联动：计划页进入时自动读取到期复习（`GET /api/reviews?dueOnly=true`）并可手动刷新；测试覆盖周报建议 → 计划草案（自动合并复习并去重）→ 确认 → 下一周在用计划的完整流程。
- 端到端联调与异常一致性：五环回放 28 步 0 个非预期失败，重启后计划版本保留、周报接口 200；浏览器走查 `course-smoke.mjs` 全流程 PASS，29 张截图见 `docs/screenshots/end-to-end/`。
- 未处理问题及负责人分工见 [系统测试问题汇总](../../testing/end-to-end/issues.md)；计划页到期复习加载时点见 ISS-05，逾期复习排程保守规则见 ISS-01。
