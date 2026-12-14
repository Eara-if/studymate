# 团队 PR 汇总与评审记录

汇总时间 2026-12-14，基线 `origin/main` `3eb30a0`。表内「合入」以 `main` 的历史为准，未合入项单独标注。

## 已合入

| PR | 标题 | 模块 | 作者 | 合入 |
| --- | --- | --- | --- | --- |
| [#12](https://github.com/Eara-if/studymate/pull/12) | SM-04 计划确认 + SM-08 闭环回放 | SM-04 | 李佳桐 | `0e7d741` |
| [#13](https://github.com/Eara-if/studymate/pull/13) | SM-02 支持预置课与个人课入口 | SM-02 | 王婧雯 | 已合入 |
| [#14](https://github.com/Eara-if/studymate/pull/14) | Implement StudyMate foundation, grading and review workflows | SM-01 / SM-03 | 王天宇 | 已合入 |
| [#15](https://github.com/Eara-if/studymate/pull/15) | Feat/sm 07 practice | SM-07 | 王婧雯 | 已合入 |
| [#16](https://github.com/Eara-if/studymate/pull/16) | feat(community): add optional community consent and exit prototype | SM-11 | 王婧雯 | 已合入 |

## 未合入

| 分支 / PR | 模块 | 现状 |
| --- | --- | --- |
| 无 | SM-05 周报 | `GET /api/reports` 404，回放中记录为「未接通」 |
| 无 | SM-06 受控 AI、SM-09 AI 验证 | 尚无代码，`docs/contracts/ai-validation-plan.json` 未被任何实现消费 |
| 无 | SM-10 诊断与复习调度 PoC | 尚无代码，`docs/tasks.md` 要求核心复习闭环验收后再评审 |
| [#17](https://github.com/Eara-if/studymate/pull/17) | SM-08 复盘场景扩展 + SM-04 计划鉴权 | 本 PR：28 步回放、复习页签挂载、计划接口 401/404 校验 |

## 作为评审人的核对（SM-01 / SM-05 / SM-10 / SM-11 方向）

以下核对基于 `docs/validation.md` 与本次回放的实际执行结果，没有问题的确认代码没有逐行阅读的部分，已在「待补」中列明。

| 方向 | 已核对 | 结论 / 待补 |
| --- | --- | --- |
| SM-01 基础数据与会话 | 会话 cookie、`sessions` 过期、`/api/courses` 401、私有课程隔离在回放中全部复现 | 通过；`docs/validation.md` 的 P02 仍待各模块接入后合并执行 |
| SM-03 作答、回执与复习 | 同 `submissionId` 重试同一回执、换内容 409、错答生成复习任务、完成生成后续任务 | 通过；Postgres 并发用例未在本机复跑 |
| SM-05 周报 | 无实现，接口 404 | **未接通**，需 SM-05 作者提交后再评审字段与版本口径 |
| SM-10 诊断 / 调度 PoC | 无实现 | **未评审**，等核心闭环验收后再按 `tasks.md` 评审是否接入 |
| SM-11 社群 | 入口「社群」默认可见，需要确认默认关闭与同意记录；回放未覆盖 | 需补一次浏览器走查并核对默认关闭、退出行为 |

## 给团队的提醒

1. 同一文件多人改仍是冲突主因（`frontend/src/App.vue` 已在 SM-02、SM-04 之间冲突过一次）。后续新增入口请走课程工作区页签或 `docs/shared-files.md` 里约定的位置，不要直接改外壳。
2. 公共课程与私有课程的边界按 `access.py` 的 `accessible_course` 统一处理；新增模块直接复用它，别自己写判断。
3. 计划接口已补鉴权。前端 `PlanningPage` 传的 `courseId` 目前是课程名，接真实课程列表时要换成后端 `courseId`。
