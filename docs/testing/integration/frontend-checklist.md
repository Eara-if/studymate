# 王婧雯的联调清单

更新见[个人计划与账号验收](personal-plans.md)。以下为 2026-12-14 的历史清单。

本轮基于 #19 合并后的 `98061c7`。见[最新测试、接口提案与演示脚本](frontend-results.md)。下方保留此前各轮结果，自动化验证与人工评审分开记录。

- [x] SM-02 课程选择、个人课程管理、会话、跨课程隔离
- [x] SM-02 文件上传、真实解析、版本、来源定位、异常处理
- [x] SM-07 真实取题与逐题回执、断网恢复、重做、错题复习
- [x] SM-07 题型与知识点多选、自定义题量、核对记录、纠错与恢复、简答自评持久化
- [x] 本周记录按课程展示分项得分、自评与复习进度，可跳转到同课程的计划和复习
- [x] 公共前端导航、键盘与窄屏验收、SM-08 证据
- [x] SM-11 独立授权、分享、评论、撤回、退出与贡献冲正
- [ ] SM-11 基础流程验收后的五人试用与排名评审
- [ ] 与郑涵月验证真实 AI 来源与周报入口，交由李佳桐汇总 SM-08

## 复现与核对

2026-12-14，合成账号 demo-a 与 demo-b。由自动化脚本执行，团队人工复核待安排。启动、升级和登录步骤见[项目首页](../../../README.md#本地启动)。

| 范围 | 实际结果 | 证据 |
| --- | --- | --- |
| 课程 | 选用预置课程，创建个人课程。数据库保存选择状态，另一账号不可读取或删除。个人课程采用软删除，保留历史关联。 | [课程列表](../../screenshots/frontend/courses/catalog.png) · [双用户测试](../../../backend/tests/courses/test_catalog.py) |
| 资料 | 两页 PDF 仅第 1 页含文字，第 2 页显示未提取。更换为 PPTX 后仍可读取旧版本。越权、加密、损坏、超限、无文字与删除后读取均有测试。 | [来源截图](../../screenshots/frontend/courses/source.png) · [版本与权限测试](../../../backend/tests/courses/test_documents.py) |
| 练习 | 高等数学内置 15 道自建题，数据库提供题目和评分。模拟第 2 题服务端已保存、响应丢失。刷新后仅重试未确认的题，16 次请求对应 15 条作答，主动重做逐题带 redoOf。 | [答题卡](../../screenshots/frontend/practice/answer-mobile.png) · [复习](../../screenshots/frontend/review/review-mobile.png) |
| 社群 | 独立授权，分享需许可，审核前仅本人可见，审核后可评论。退出并撤回后另一账号看不到内容，贡献为 +1 和 −1，不更新成绩。 | [审核后界面](../../screenshots/frontend/community/community-mobile.png) · [双账号测试](../../../backend/tests/community/test_community.py) |

### 历史自动化结果（#18）

- 后端运行 `python -m pytest -q`。临时 PostgreSQL 16 配置 STUDYMATE_TEST_POSTGRES_URL 后共 259 项通过，含并发提交。普通 SQLite 环境 258 项通过、1 项跳过。两种数据库都验证了 Alembic 升级、检查和回退。PostgreSQL 连续运行两次种子初始化。
- 前端 `npm run build` 通过。用 Edge 运行 [浏览器流程](../../../scripts/browser/course-smoke.mjs)，桌面宽 1280、窄屏宽 390，包含键盘登录、作答、刷新恢复、换账号和社群退出。使用临时 SQLite 库和本地服务。已装前端依赖并激活后端虚拟环境时，在仓库根目录运行 `npm install --prefix scripts --no-save --no-package-lock playwright`，然后 `node scripts/browser/course-smoke.mjs`。默认使用本机 Edge，可用 STUDY_BROWSER 指定 Chrome 通道。
- 原有 `python -m experiments.p04.replay` 28 步没有非预期失败。其历史说明对应 #17，当时尚无上传接口。新版上传验证见上表。周报 404 与计划重启丢失仍是脚本允许的已知限制。

## 接口交接与边界

- 会话使用 POST /api/session 交换演示码、GET 查询、DELETE 注销。GET /api/courses 额外返回 selected。个人课程 POST 创建，PATCH 重命名，DELETE 归档，预置课程 PUT /api/courses/{courseId}/selection?selected=true 选用。课程名只做展示。
- IF02 使用 GET 或 POST /api/courses/{courseId}/materials。POST 以文件二进制为请求体，查询参数 filename 指定文件名，选填 materialId 追加版本。响应提供 materialId、materialVersionId、processingStatus、failedPages 和 availableSources 等字段。成功位置可通过 /{materialId}/versions/{materialVersionId}/pages/{page} 读取，原件走 /file。PPTX 显示对应张的文本并下载原文件，PDF 可从指定页打开。删除资料会删除全部版本。解析同步完成，不对扫描件做 OCR。当前仅做本地学习演示，后续 AI 读取前还需验证发送同意与版本有效性。
- IF03 保持原逐题提交契约。GET /api/practice/preview?courseId=... 返回当前用户该课程的练习和题干，不返回答案。提交后 GET /api/practice/attempts/{attemptId}/feedback 读取参考。材料上传本身不生成题目。其他课程暂无题目会提示换课。简答自评现已按作答写入学习事件，可在新标签页继续查看。未提交答案和待确认的编号仍保存在原标签页。计划页沿用原模块的公共课程共享与内存存储规则。
- 社群按公共课程分享文件，支持多选、文件夹和指定的私人资料版本。授权后提交，审核员通过「社群 → 审核中心」处理。验收步骤与管理员配置见[共享笔记与审核](../../guides/community.md)。
- 已验证本周记录到同课程计划页的跳转。待郑涵月交付正式周报页面后，由王婧雯接入课程工作区，再与李佳桐验证版本化周报到计划建议的传递。真实题源、AI 待核对与周报统计需另做跨模块验收。

## P06 五人试用记录

基础学习流程验收后再组织。使用合成资料，先选课、作答、查看复习，再分别开启分享和评论，确认可见范围、退出与撤回。复核人用第二个账号检查撤回后可见性，记录操作和理解偏差。排名暂不启用，试用后与李佳桐、郑涵月共同决定。下表尚无真人测试数据。

| 参与编号 | 日期与设备 | 基础流程 | 分享范围与评论 | 找到退出及撤回 | 困难与改进 |
| --- | --- | --- | --- | --- | --- |
| P01 | 待执行 | — | — | — | — |
| P02 | 待执行 | — | — | — | — |
| P03 | 待执行 | — | — | — | — |
| P04 | 待执行 | — | — | — | — |
| P05 | 待执行 | — | — | — | — |

## 登录首屏与课程改版

未登录时显示邮箱登录，保留独立的注册、找回密码和演示会话码入口。有效会话直接进入课程。没有游客访问个人数据的入口。页面使用蓝色主操作、按学科区分的 SVG 图形、带文字的导航图标；表单提交时显示等待状态。已有课程与资料、练习回执、社群授权继续走原接口。

- [登录桌面](../../screenshots/frontend/account/login.png) · [登录手机](../../screenshots/frontend/account/login-mobile.png) · [注册手机](../../screenshots/frontend/account/register-mobile.png)
- [课程目录](../../screenshots/frontend/courses/catalog.png) · [手机目录](../../screenshots/frontend/courses/catalog-mobile.png) · [高等数学工作区](../../screenshots/frontend/courses/course.png)
- 在 #18 中新增账号测试，SQLite 环境 259 项通过、1 项 PostgreSQL 并发测试跳过。0007 已验证升级、检查及回退。此前 PostgreSQL 结果针对 0006，未覆盖新增账号迁移。邮件流程使用本地测试信箱，未发送外部邮件。
