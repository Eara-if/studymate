# 接口交接

以下是 Part II 字段与语义基线。业务 HTTP 路径、状态查询方式及可运行请求样例由各接口负责人和调用方在对应 Issue 确认后纳入 FastAPI OpenAPI。外部字段用 camelCase，内部映射用 snake_case。用户身份由服务端会话确定，每次资源读写校验用户、课程和来源权限。

## IF01 目标、计划建议与确认

李佳桐负责，王天宇评审事务，郑涵月对接报告建议，王婧雯对接界面。任务 **SM-04**。

- 草案记录考试日期、范围、每周预算、可用时段和安排理由，允许学生修改、接受或拒绝。
- 首次保存草案时锁定本人的该课程考期，按考前规则提前仍未完成的长期复习，保留原到期日。普通计划页按所选周加载复习，周报入口仍按建议预算带入。网页使用的 `adaptive-v1` 排程在学习内容排不下时，将已掌握的复习移到学习内容之后，用剩余时段补排。未排入的复习列入未覆盖清单，保留原任务。见[考前复习规则与对照实验](testing/adaptive/exam-review.md)。
- 确认请求含 `planVersionId`、`expectedVersion`（草案所依据的当前生效版本）和 `submissionId`。`If-Match` 校验草案 revision。
- 草案变更返回 412，生效计划版本变更返回 409。启用新版本、替换旧版本和写确认事件在一个事务内完成。失败时前端保留草案输入，重试沿用提交 ID。
- 已实现的 HTTP 端点（`backend/app/planning/router.py`，字段以 `/docs` 的 OpenAPI 为准）：
  - `POST /api/courses/{courseId}/plan-drafts` 按目标、可用时段与到期复习生成草案；
  - `GET /api/plan-drafts/{draftId}` 读取草案；
  - `PATCH /api/plan-drafts/{draftId}` 带 `If-Match` 编辑草案，只提高 `draftRevision`；
  - `POST /api/plan-drafts/{draftId}/confirm` 带 `If-Match` 确认草案，成功返回 201 与版本回执；
  - `POST /api/plan-drafts/{draftId}/reject` 带 `If-Match` 拒绝草案，返回 200 且草案 `status` 为 `rejected`，在用计划保持不变；
  - `GET /api/courses/{courseId}/active-plan` 读取在用版本及确认事件。
- 错误体统一为 `{"detail": {"code", "message"}}`；草案 revision 过期 `E_DRAFT_REVISION_STALE`（412），生效版本不符 `E_PLAN_VERSION_CONFLICT` 或请求的 `planVersionId` 与草案依据不符 `E_PLAN_VERSION_MISMATCH`（409），已处理草案再编辑、确认或拒绝为 `E_DRAFT_NOT_DRAFT`（409）。
- 鉴权：以上端点都要求会话（缺会话 401），并按课程归属校验——公共课程所有登录用户可用，私有课程只对所有者可见，越权访问统一 404，不暴露资源是否存在。草案跟随课程而不是跟随人：公共课程的草案同课成员都可见。

## IF02 课程资料、解析与出题

王婧雯负责课程与解析交接，郑涵月负责 AI，王天宇审查所有权。任务 **SM-02、SM-06**。

- 字段包括 `courseId`、`materialId`、`materialVersionId`、`processingStatus`、`consentId` 和 `submissionId`。沿用 20 MB、200 页或张的首版上限。
- 部分页面成功且有文字时返回 `completed`，同时给出 `warnings`、`failedPages`、`availableSources`。无可用文字时返回 `failed`。只有成功提取且仍有权访问的片段参与检索。
- 出题与解释的 AI 请求、状态与返回字段见 [AI 接口 JSON](contracts/ai-interfaces.json)。候选初始为 `aiUnverified`。发送前及候选发布前复查同意、删除状态和权限。调用结果不明时标记 `outcomeUnknown`，保留预算并跟踪原调用。

## IF03 作答、评分和错题复习

王天宇负责写入与评分，王婧雯负责练习界面。任务 **SM-03、SM-07**。

- 提交含 `courseId`、`practiceId`、`questionVersionId`、答案或 `skipped` 与 `submissionId`。后端从练习和题目版本映射练习项。重试沿用原 ID，同 ID 同请求返回原结果，变更同一提交的请求内容返回 409。主动重做采用新作答并关联原作答。
- 作答、评分、错题、复习更新、提交回执和相应事件同事务持久化。既有作答保留原题目版本，纠错追加评分修订。
- 题目预览返回 `blankCount`。多空按顺序提交等长字符串数组，部分留空用空串占位，整题空白按 `skipped` 提交。单空仍接受字符串。回执分数按满分 1 分换算。
- 预览中讲义来源 `source` 保留 `title`、`page`、`text`。考点改编题的 `source` 提供 `title`、`year`、`number` 和 `url`，分别标明试卷、年份、原题号与来源链接。预览不含参考答案和解析。已作答用户通过 `GET /api/practice/attempts/{attempt_id}/feedback` 获取 `reference` 和可选的 `explanation`，跳过题目只返回空的 `reference`。
- 独立答题使用 `GET /api/practice/preview?courseId=…&reviewTaskId=…` 选取同知识点、近 24 小时未作答的已核对客观题。没有合格题时返回空列表，允许仅标记回顾。提交在原有字段之外携带 `reviewTaskId`，事务内完成评分和复习安排，回执增加 `nextReview`，其中包含 `taskId`、`due` 和 `streak`。同一提交重试不会额外创建复习任务。
- 已有作答可继续通过复习操作传 `attemptId`。作答需晚于任务创建和最近一次有效错题合并，方可增加连续答对次数。阅读回顾不增加次数。
- `GET /api/reviews?courseId=…&weekStart=YYYY-MM-DD` 返回本人该课截至所选周日的未完成任务，含积压项。排除在未来考核日及之后到期的长期任务。周起点须为周一，与 `dueOnly=true` 互斥。可附 `examDate` 只读预览首次设定考期的效果，已锁定日期优先。省略周起点时原列表和仅查询今日到期的语义不变。
- 考前任务可附 `examDate` 和 `examCheck`。作答回执的 `nextReview.examCheck=true` 表示下次是考前检验，`nextReview.examPassed=true` 表示本轮检验已独立答对。推迟仍限未来 7 天，考前任务最迟可推至考前一天，越界返回 422。首次锁定考期或迁移时，提前的任务记录 `reviewExamAdjusted`，其余未完成任务通过 `reviewExamLimit` 保存当时的日期上限，供后续改判回放。原回执和周报归属保留。
- 纠错版本的 `root_version_id` 必须指向原题的首个版本。评分更正后按有效错题、完成及推迟事件更新未结束任务，保留历史回执与原定日期。
- 练习准备页展示实际题量、题型和核对状态，提交结果待确认时保留答案和原提交 ID。

## IF04 学习记录、周报和计划建议

郑涵月负责报告，王天宇提供作答及复习事实，李佳桐确认共享聚合及计划建议。任务 **SM-05、SM-08**。

- 传递 `courseId`、`weekStart`、`weekEnd`、`dataRevision`、`ruleVersion`。周窗口使用 Asia/Shanghai 周一至周日。
- 已核对客观题、AI 参考分、简答自评分列，复习按本周原定到期任务计算分母。报告与计划读同一带版本聚合，评分更正后新建快照，旧快照仍可追溯。
- 周报可提出建议，计划的变更仍由 IF01 中的学生确认流程生效。首次作答与重做如何进入默认周统计由 SM-05 评审并记录。
