# SM-04 / SM-08 交付记录：计划确认与闭环回放

记录人：李佳桐。评审：王天宇（事务）、郑涵月（报告建议）、王婧雯（界面）。
分支：`feat/sm-04-plan-confirmation`。执行日期：2026-12-09，本机 Windows + Python 3.14.7 + pytest 9.2.0。

## 范围

- **SM-04**：目标、可用时段与计划确认。后端 `backend/app/planning/`，前端 `frontend/src/features/planning/`。
- **SM-08**：计划闭环的端到端回放与交付记录。本文档与 [验证和演示](../validation.md) 的 P01 / P04 条目。

## 已执行结果

| 实验 | 位置 | 结果 |
| --- | --- | --- |
| 后端全部测试 | `backend/tests/` | `228 passed`，无失败 |
| P01 / SM-04 | `backend/tests/test_planning.py::test_hard_constraints_zero_violations` | 6 组可用时段 × 4 组预算 = **24 组边界时间表**，再与 3 组到期复习、3 组待补内容组合，共 216 组；**硬约束违规 0** |
| P04 / SM-08 | `backend/tests/test_planning_e2e.py` | 闭环、幂等重试、412、409、版本替换、投影一致性全部通过；重启场景记录为当前实现的已知限制 |

P01 每组案例断言的不变式：

1. 任务落在当日的可用时段内，且开始、结束按 15 分钟粒度对齐；
2. 同一天的任务不重叠，总分钟数不超过每周预算；
3. 预留的错题时间为预算的 20%（向下对齐 15 分钟），待补内容不占用预留；
4. 错题练习组固定 36 分钟、每个有复习的日期最多一组，且只使用预留时间；
5. 到期复习不晚于原复习截止日；逾期复习安排在本周第一天；
6. 任务不晚于考核日期；装不下的条目进入「本周未覆盖」并保留原复习截止日。

P04 覆盖的回放场景：

| 场景 | 断言 |
| --- | --- |
| 草案生成 | `draftRevision = 1`、`baseActivePlanVersionId = null`、草案不改变在用计划 |
| 编辑草案 | 只提高 `draftRevision`，未提供的字段沿用上次输入，重新生成任务 |
| 草案过期确认 | `If-Match` 与当前 revision 不一致返回 **412**（`E_DRAFT_REVISION_STALE`） |
| 生效版本过期确认 | `expectedVersion` 与当前在用版本不一致返回 **409**（`E_PLAN_VERSION_CONFLICT`） |
| 请求里的 planVersionId 与会话不符 | 返回 **409**（`E_PLAN_VERSION_MISMATCH`） |
| 同 submissionId 重试 | 返回既有确认，`replay = true`，不新建版本 |
| 确认新计划 | 旧版本 `superseded`，新版本 `active`，`supersededPlanVersionId` 指向旧版本 |
| 查询投影 | 在用计划的任务清单与确认回执逐项一致 |
| 进程重启 | 当前内存实现丢失计划与确认事件，`/active-plan` 返回无在用计划、旧草案 404 —— 需持久化存储后才满足 P04 的重启要求 |

## 追踪矩阵

| 需求 / 设计 | 实现 | 测试 |
| --- | --- | --- |
| IF01 草案字段与确认请求 | `backend/app/planning/models.py` | `test_planning_e2e.py::test_openapi_documents_camel_case_fields` |
| BR-15 目标与时段约束 | `backend/app/planning/rules.py` | `test_planning.py::test_goal_hard_rules` |
| ADR-02 三层贪心装槽 | `backend/app/planning/scheduler.py` | `test_planning.py::test_hard_constraints_zero_violations` |
| 版本、冲突与幂等（412 / 409） | `backend/app/planning/store.py`、`router.py` | `test_planning.py::test_draft_lifecycle_and_conflicts`、`test_planning_e2e.py` |
| 界面：时段编辑、任务理由、未覆盖、文字状态 | `frontend/src/features/planning/` | 未执行（本机无 Node.js） |

## 未执行与阻塞

- 基础闭环演示的第 1–3 步依赖 SM-02（资料上传与解析）、SM-03（作答评分回执）、SM-05（周报），这些模块尚未合入本分支，跨模块联调待对应 PR 合并后补跑。
- 前端未经构建验证：本机没有 Node.js，无法运行 `npm ci` / `npm run build`（含 `vue-tsc --noEmit`）。组件按 Vue 3 + TS 编写，需在 CI 或装有 Node 24 的环境确认。
- 计划存储为进程内存实现；重启回放要求持久化事务存储，属于后续 SM-05 共享聚合与数据库接线的工作。

## 复跑方式

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

单独重跑 P01 与 P04：

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_planning.py -k hard_constraints
.\.venv\Scripts\python.exe -m pytest -q tests/test_planning_e2e.py
```

接口文档：启动后端后查看 `/docs`，本轮新增 5 个 IF01 端点（草案生成、读取、编辑、确认、在用计划）。
