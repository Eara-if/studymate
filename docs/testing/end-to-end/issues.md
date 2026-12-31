# SM-08 系统测试问题汇总与分工（2026-12-18）

执行人：李佳桐。基线：`main` `8e1f63c`（PR #12–#32 均已合入）。本轮回归了 SM-04 计划测试、P01 矩阵、五环回放与浏览器端到端走查，未发现阻塞级缺陷；以下是需要跟进的规则、验证环境与体验问题，按文档要求分配给对应模块负责人。

| 编号 | 级别 | 现象与证据 | 影响 | 建议负责人 | 状态 |
| --- | --- | --- | --- | --- | --- |
| ISS-01 | 中 | 逾期复习任务（`due < 本周周一`）进入下周计划时，调度器按 `deadline = max(原截止日, 周一)` 且只在严格晚于 `deadline` 的可用时段排入，因此只能排在周一；若周一没有可用时段，即使周二以后有空也会进入 `uncovered`。见 `backend/app/planning/scheduler.py` 与 `backend/tests/planning/test_planning_sm04.py::test_overdue_review_scheduled_at_earliest_day` | 逾期复习可能被误判“本周未覆盖”，教师/用户会看到偏保守的提示 | 李佳桐（计划规则）＋王天宇（复习调度口径） | 待确认规则；未擅自放宽既有硬约束 |
| ISS-02 | 中 | 本机无 Docker/PostgreSQL，且 `psycopg` 原生模块被 Windows 应用程序控制策略拦截（`DLL load failed while importing pq`）；`test_study_postgres.py` 依赖 `STUDYMATE_TEST_POSTGRES_URL`，本轮继续跳过（全量测试 2 skipped 中的 1 条）。见 `docs/testing/end-to-end/README.md`「环境与限制」 | 计划持久化与复习数据的 Postgres 并发/事务用例未在本机复跑 | 王天宇（数据库/并发） | 待环境恢复或用纯 Python 驱动复跑 |
| ISS-03 | 低 | 全量 `pytest -q` 有 3 条失败，均为 `experiments/p05/test_scoring.py` 的 `FileNotFoundError`（实验数据路径依赖工作目录/文件缺失），与本轮改动无关；其余 347 passed | SM-09 实验回归不能在本地一键执行 | 郑涵月（SM-09 AI 评分实验） | 待修复数据路径 |
| ISS-04 | 低 | 在 DSH 本地 shell 中，Node 在 `%TEMP%` 创建的临时目录无法被 Python 子进程写入（`PermissionError`），导致 `scripts/browser/course-smoke.mjs` 默认临时目录初始化 sqlite 失败；把 `TEMP/TMP/TMPDIR` 指到工作区可写目录后走查全量通过。走查结束后脚本 `rmSync` 因 uvicorn/sqlite 文件占用报 `EPERM`，退出码 1，但测试本身已打印 `PASS browser` | 仅影响本机脚本的清理/退出码，不影响产品功能；其他机器未必复现 | 王婧雯（联调脚本维护） | 已记录，建议脚本清理时忽略锁文件或先关闭服务 |
| ISS-05 | 低 | `PlanningPage` 从 `/api/reviews?dueOnly=true` 载入到期复习仅在进入页面和点击「刷新到期复习」时触发，其他标签页完成复习后不会自动同步 | 多标签页同时操作时计划草案里的复习需求可能短暂过期 | 李佳桐（计划前端） | 已记录，低优先级 UX 改进 |

## 结论

- 阻断项：0。
- 功能回归：SM-04 新增测试 15 条全部通过，P01 24 组硬约束违规 0，五环回放 28 步 0 个非预期失败，浏览器端到端走查打印 PASS。
- 上述问题的测试证据与本轮基线见 [五环回放交付记录](README.md) 与 [验证和演示](../validation.md)。
