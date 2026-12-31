# 王婧雯 · 课程、练习与社群验收记录

2026-12-14，基于主分支 `98061c7`（#19）。本轮使用合成账号和自建资料。以下为自动化实测，团队复核和真人试用分开记录。

## 个人贡献与交接

| 工作 | 可演示的结果 | 还需谁参与 |
| --- | --- | --- |
| [SM-02](https://github.com/Eara-if/studymate/issues/2) | #13 和 #18 建立预置课、个人课与资料版本。上传前确认使用权，PDF 可定位页，PPTX 可定位张。部分失败仍能看可用内容。 | 和郑涵月核对 IF02，验证真实出题前后的来源权限与同意。 |
| [SM-07](https://github.com/Eara-if/studymate/issues/7) | #15 和 #18 接入逐题回执。#19 在王天宇的评分与复习实现上补充多空、独立答题和纠错联调。本轮增加筛题、个人核对、暂停争议题、自评及本周记录。 | 和王天宇、郑涵月复核下列 IF03 / IF04 增量，结合正式周报确定默认口径。 |
| [SM-11](https://github.com/Eara-if/studymate/issues/11) | #16 和 #18 完成独立授权、分享审核、评论、退出、撤回和贡献冲正。 | 基础学习流程验收后，与李佳桐、郑涵月确认试用范围，完成 P06 后再评审排名。 |
| 公共前端与 [SM-08](https://github.com/Eara-if/studymate/issues/8) | 登录首屏、课程工作区、窄屏和键盘适配。本周记录能打开同一课程的计划或复习。 | 李佳桐汇总验收。正式周报快照和建议仍依赖 SM-05，计划重启持久化由 SM-04 跟进。 |

## 复现结果

- 后端在 `backend` 运行 `python -m pytest -q`。配置指向一次性 PostgreSQL 的 `STUDYMATE_TEST_POSTGRES_URL` 后 **289 项通过**，有一条 Starlette 测试客户端弃用警告。常规测试使用隔离库，[并发测试](../../../backend/tests/study/test_study_postgres.py)使用 PostgreSQL。相同自评并发提交只写一个事件，共用的复习任务保留连续答对次数。
- [自评与纠错测试](../../../backend/tests/practice/test_practice_records.py)覆盖重试、旧版本冲突、跨账号访问、事务回滚、共享任务、历史统计还原、暂停与撤回、私有课程隔离。沿用现有学习事件表，本轮没有新增数据库迁移。
- 前端在 `frontend` 运行 `npm run build` 通过。安装依赖并激活后端虚拟环境后，在仓库根目录运行 `npm install --prefix scripts --no-save --no-package-lock playwright`，再运行 `node scripts/browser/course-smoke.mjs`。脚本用临时 SQLite、测试信箱和无头 Edge。可通过 `STUDY_SMOKE_EVIDENCE` 指定独立截图目录。
- 在 `backend` 运行 `python -m experiments.p04.replay --out ../../tmp/frontend-validation/replay.json`，28 步无非预期失败。脚本允许正式周报返回 404、重启后在用计划丢失。上传与自评通过[浏览器脚本](../../../scripts/browser/course-smoke.mjs)另验。任务清单 `python scripts/publish_issues.py --check` 验证 11 项。

### 关键路径和证据

| 操作 | 实测结果 |
| --- | --- |
| 创建个人课并上传两页 PDF | [第 1 页可用，第 2 页未提取](../../screenshots/frontend/courses/source.png)。无题可换课。[资料测试](../../../backend/tests/courses/test_documents.py)另验文件限额、版本、无文字、删除与越权。 |
| 进入预置高数课，组合筛选 | [桌面](../../screenshots/frontend/courses/course.png)和[手机](../../screenshots/frontend/practice/practice-setup-mobile.png)显示实际题量。题量填 0 禁止开始，仅选简答提示不足，可改为 1 题。三种核对标签由测试库注入，未调用外部 AI。 |
| 键盘作答和断线重试 | Tab 从知识点经过题型、题量到开始，Tab 到恢复默认，Shift+Tab 返回。Enter 开始，焦点落到题目标题。Tab 经过答题卡，方向键选项，Enter 保存退出。重进保留答案。提交后模拟服务端已保存但响应丢失，刷新后 Tab 到重试，Enter 提交，焦点回到结果标题。16 个请求仅保存 15 条作答。[答题卡](../../screenshots/frontend/practice/answer-mobile.png) · [多空部分得分](../../screenshots/frontend/practice/fill-mobile.png) |
| 复习与重做 | [独立答题](../../screenshots/frontend/review/review-question-mobile.png)丢失回执再提交，连续答对仅加 1，[后续安排](../../screenshots/frontend/review/review-completed-mobile.png)保留。主动重做的 15 条记录都指向原作答。 |
| 简答核对、保存和纠错 | 查看参考答案并对照来源，记录个人核对人和时间。[选择需要复习](../../screenshots/frontend/practice/assessment-mobile.png)后，用同一账号新开标签页读回自评。[提交纠错](../../screenshots/frontend/practice/correction-mobile.png)后可选题从 15 降为 14，撤回恢复为 15。 |
| 查看本周记录 | [桌面](../../screenshots/frontend/planning/week.png)与[手机](../../screenshots/frontend/planning/week-mobile.png)分列客观题、AI 参考分、自评和复习。示例 1.5/3 与 1/1 分开，重做 15 次单列。跳转计划保留课程，无自动确认。 |
| 退出社群 | [审核后分享](../../screenshots/frontend/community/community-mobile.png)可见，退出并撤回后另一账号不可见。[双账号测试](../../../backend/tests/community/test_community.py)核对授权与贡献冲正。 |

## 接口增量提案，待两端复核

已在 #7 记录影响范围。保留原有提交、回执和评分字段。正式契约见 [IF02–IF04](../../contracts/interfaces.md)，本节列出本分支供联调的增量。

- `GET /api/practice/preview?courseId=…` 按题目版本可选返回 `checkedBy`、`checkedAt`、`paused`、`reportAttemptId`。旧 `verified` 显示「已核对」。团队、本人和 AI 标签依据原题版本显示。个人核对另记，不改原评分。
- `PUT /api/practice/attempts/{attemptId}/question` 接收 `action` 为 `check`、`report` 或 `restore`。纠错需填写 1 到 500 字的问题说明。暂停只影响本人该版本新作答、复习选题和作答统计，旧回执仍可重放。有数据库权限的复核人可在后端目录运行 `python -m app.practice.flags` 只读查看未撤回的预置题反馈。个人课程不进入该清单。
- `GET /api/practice/assessments?courseId=…` 返回本人已回答的简答题和最新自评。向 `PUT /api/practice/attempts/{attemptId}/assessment` 提交 `value`（掌握、部分掌握、需要复习）和 `revision`（初始 0）。同值重试返回原记录，旧版本改值返回 409，可重新加载自评。需要复习时复用同知识点未完成任务，否则安排次日。改回掌握时仅撤销失去全部复习原因的未结束任务。
- `GET /api/practice/week?courseId=…` 按北京时间周一至周日读取 `if04-facts-v3`。基于作答时间，按最新有效评分汇总，带 `redoOf` 的记录单列。跳过与自评不进入客观分。复习按原定到期日计算，推迟或忽略仍计入分母。保留 `dataRevision`，供后续比对。此入口不生成正式周报快照，也不修改计划。
- IF02 联调需用自建多页文件。先核对获准版本及来源页，再验证拒绝同意、跨账号、撤销授权、删除旧版本和调用期间权限变化，检查拒绝发送或拒绝发布。当前上传确认仅涵盖本地解析。上述 AI 场景尚未执行。

## P06 试用安排

正式范围确认后使用[五人记录表](frontend-checklist.md#p06-五人试用记录)。目前 0/5。使用合成资料和匿名编号，取得参与者同意后再开始。先让每人完成选课、作答与复习，再自行判断默认可见范围，分别尝试昵称、分享、评论，寻找退出和撤回。观察员记录耗时、误解、求助点和是否独立完成。用第二账号复核撤回结果。汇总问题、修订和复测后，再记录排名是否推进。当前排名保持关闭。

## 四分钟个人演示

1. **约 45 秒**　从登录进入个人课，上传自建 PDF，解释为什么只有可用页能定位，切回高等数学展示预置题库。
2. **约 75 秒**　筛选知识点与题型，演示数量不足、部分填空与跳过。用回执说明断线重试和主动重做的差别。
3. **约 75 秒**　简答对照来源，选择需要复习，再开标签页查看已保存记录。演示纠错和撤回，打开本周记录，解释复习分母并进入同课程计划。
4. **约 45 秒**　展示社群默认关闭与撤回，说明双账号检查和五人试用的区别。最后交代正式 AI 出题、周报和计划持久化的进展。
