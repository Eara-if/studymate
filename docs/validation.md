# 验证和演示

[PR #33 测试日志与修复后复测](testing/pr33/README.md)

当前 P01 与 P04 已按最新 `main` 复跑并有执行记录（见下方「已有执行记录」），P04 覆盖接口回放与浏览器端到端走查。其余业务用例初始状态为待执行。当前的 CI 用于运行后端健康检查、前端构建和仓库任务检查。

## 基础闭环演示

1. 从一门预置课进入课程，再建立一门个人课程。上传包含可用文本与失败页的合成资料，核对来源跳转和失败提示。
2. 从实际可用的题目开始练习，故意答错一题。模拟提交响应丢失，以原提交 ID 重试。检查只有一份作答、回执和对应复习更新。
3. 查看错题与到期复习。把一项任务顺延到下一周，再生成周报，检查原定日期归属和分项得分。
4. 根据报告打开计划草案。编辑并确认计划，使用第二个页面验证旧草案与旧生效版本的冲突处理。

## 实验和记录

- **P01 / SM-04**：用 24 组案例对照规则基线与分层贪心，检查禁用时段、预算、临近考试和手动覆盖。硬约束违规数为零。
- **P02、P03 / SM-10**：按学生及时间隔离数据，对比诊断预测、未见题表现和重复率。两门课程各取 20 个知识点复核前置边。拦截有环或跨课的边，回溯最多两层。
- **P04 / SM-08**：重复、乱序、更正、跨周推迟和 Worker 重启后，核对投影、计划与周报的版本及统计口径。
- **P05 / SM-06、SM-09**：按 [AI 验证计划](contracts/ai-validation-plan.json)补齐并评估 50 个样例和 14 个边界场景。出题、解释两组的内容正确和来源支持均分别达到 18/20，资料不足组至少 9/10 正确说明缺口。越权发送和发布均为零。
- **P06 / SM-11**：五名使用者先走基础流程，再测试分享范围、退出和可访问性。社群默认关闭。

在对应 Issue 或 PR 填写用例 ID、Commit、数据/模型版本、步骤、预期、实测、状态及证据链接。记录执行人与复核人，和实测日期。

## 已有执行记录

| 用例 | 状态 | 实测 | 证据 |
| --- | --- | --- | --- |
| P04 数据一致性与恢复 / SM-08 | 9/9 符合标准 | 2026-12-25，`27b83ee`。独立 SQLite 与 PostgreSQL 测试库，五环 28 步无非预期失败。重试与并发无重复计分，跨周补做后原周仍为 3/4，结果未知的 Worker 调用须人工对账。 | [结论与复跑说明](delivery/wty-poc/README.md)、[逐项证据表](delivery/wty-poc/p04-record.csv) |
| P01 / SM-04 | 已执行，硬约束违规 0 | 2026-12-09，规则基线与分层贪心的 24 组边界时间表，pytest 共 216 种组合，逐组容量、预留、已排入与未覆盖见交付记录 | [`backend/tests/test_planning.py`](../backend/tests/test_planning.py)、[`backend/scripts/p01_matrix.py`](../backend/scripts/p01_matrix.py)、[交付记录](delivery/plan-confirmation.md) |
| P04 / SM-08 | 部分执行 | 2026-12-09，重复提交、乱序重试、拒绝草案、冲突（412/409）、版本替换、保存回滚与投影一致性通过；更正、跨周推迟与 Worker 重启未通过（依赖 SM-03/SM-05，且计划为内存存储） | [`backend/tests/test_planning_e2e.py`](../backend/tests/test_planning_e2e.py)、[交付记录](delivery/plan-confirmation.md) |
| 前端构建 / SM-04 | 已执行 | 2026-12-09，`vue-tsc --noEmit` 0 错误、`vite build` 成功（产物 JS 87.57 kB / gzip 33.79 kB）；浏览器交互未走查 | `frontend/`、[交付记录](delivery/plan-confirmation.md) |
| 五环回放 / SM-08 | 部分执行（接口层） | 2026-12-14，基线 `3eb30a0`，sqlite 本地库、真实 HTTP 回放 28 步 0 非预期失败：鉴权 401、课程、资料（读取与隔离）、练习（错答/重试同回执/409/正确）、复习（推迟到 +3 天、超出 7 天 422、完成并生成后续任务）、计划（201/200/412/409、已确认草案再确认 409、版本替换 `planVersionId=2` 取代 1、在用计划）、重启（复习与资料一致，计划内存存储丢失）；查库 2 次作答 = 2 条回执；周报 404 未接通。Postgres 并发用例因驱动被本机应用程序控制策略拦截而跳过，后端测试 250 passed / 1 skipped | [`backend/scripts/sm08_replay.py`](../backend/scripts/sm08_replay.py)、[证据 JSON](delivery/sm08-five-rings.json)、[交付记录](delivery/sm08-five-rings.md) |
| 计划接口鉴权 / SM-04 | 已执行 | 2026-12-14，计划端点无会话 401；私有课程跨用户访问草案、在用计划与新建草案均 404；`test_planning_auth.py` 4 条用例通过 | [`backend/tests/test_planning_auth.py`](../backend/tests/test_planning_auth.py)、[交付记录](delivery/plan-confirmation.md) |
| SM-04 计划回归 / P01 | 已执行 | 2026-12-18，基线 `8e1f63c`：P01 矩阵 24 组，pytest 共 216 种组合硬约束违规 0；新增 `test_planning_sm04.py` 15 条（异常时间/预算、跨课程冲突、拒绝后重新生成、计划与到期复习及周报联动、跨月与逾期复习）；计划/周报相关测试合计 257 passed | [`backend/tests/test_planning_sm04.py`](../backend/tests/test_planning_sm04.py)、[`backend/scripts/p01_matrix.py`](../backend/scripts/p01_matrix.py)、[交付记录](delivery/sm08-five-rings.md) |
| SM-08 端到端联调 / P04 | 已执行（接口 + 浏览器） | 2026-12-18，基线 `8e1f63c`：五环回放 28 步 0 非预期失败（鉴权 401、资料隔离、幂等与 409、7 天推迟与 422、412/409、版本替换、周报 200、重启后计划版本 2 保留与匿名 401 仍生效）；浏览器 `course_smoke.mjs` 全流程 PASS（注册/选课/PDF 上传/练习/复习/周报/计划等，29 张截图）；前端构建成功（JS 218.47 kB / gzip 77.50 kB）；全量后端测试 347 passed、3 failed（`experiments/sm09/test_scoring.py` FileNotFoundError，见问题汇总）、2 skipped（含 Postgres 并发） | [`backend/scripts/sm08_replay.py`](../backend/scripts/sm08_replay.py)、[证据 JSON](delivery/sm08-five-rings.json)、[交付记录](delivery/sm08-five-rings.md)、[问题汇总](delivery/issues-summary.md)、[证据截图](evidence/sm08-final/) |
| P03 前置关系 / SM-10 | 已执行（单人评审定稿） | 2026-12-25，基线 `27b83ee`：预置《数据结构》与个人课《Python 程序设计》各 20 个知识点，共 40 行判断与依据，支持 30、否定 7、不确定 3；按调整后分工由李佳桐一人负责审核，第二评审已取消，一致率不适用；逐条用时未记录；最终保留全部 30 条支持关系，3 条不确定暂不纳入 | [`p03-review-table-lijiatong.csv`](delivery/p03-p06/p03-review-table-lijiatong.csv)、[P03 记录](delivery/p03-p06/p03-report.md) |
| P06 社群试用 / SM-11 | 已执行（U04、U05，2/2） | 2026-12-25：李佳桐完成 U04、U05 各 6 环节共 12 行记录；独立完成 12/12（100%），平均用时 950 秒（15 分 50 秒），平均求助 0 次，误解 0，撤回后仍可见 0，越权可见 0；反馈为整体可用、无特别改进建议；五人整体结论待其余 3 名参与者由王婧雯汇总 | [`p06-record-lijiatong.csv`](delivery/p03-p06/p06-record-lijiatong.csv)、[P06 方案与结论](delivery/p03-p06/p06-report-and-protocol.md) |

上述五环回放保留当时的基线和结果。#18 合入资料上传，#19 扩展多空作答和独立复习。基于 #19 的[后续走查](delivery/wjw-followup.md)覆盖 PDF 上传与来源、键盘操作、两账号隔离、简答自评及本周记录到计划的跳转，并复跑 PostgreSQL 并发用例。[后续集成验证](delivery/personal-plans.md)已覆盖正式周报、计划重启持久化与无邮箱注册。P03 已由李佳桐完成单人审核定稿（40 行，第二评审取消，一致率不适用）；P06 U04/U05 试用记录已补齐（2/2，独立完成率 100%，撤回后仍可见 0、越权 0），五人整体结论待其余 3 名参与者汇总。未处理问题与负责人分工见[系统测试问题汇总](delivery/issues-summary.md)。
