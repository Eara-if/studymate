# StudyMate 前端制作流程

各模块负责人实现自己模块的页面。王婧雯维护共用布局、组件样式和交互约定，并参加会影响多个页面的评审。模块 PR 可以并行开发和独立评审。

## 页面归属

- **王婧雯**负责课程入口、资料导入和解析反馈、练习预览、作答与结果页，代码在 `frontend/src/features/courses/`、`materials/` 和 `practice/`。AI 状态与郑涵月核对，作答回执与王天宇核对。[SM-02](https://github.com/Eara-if/studymate/issues/2) · [SM-07](https://github.com/Eara-if/studymate/issues/7)
- **李佳桐**负责学习目标、可用时段、计划草案和确认页，代码在 `frontend/src/features/planning/`。[SM-04](https://github.com/Eara-if/studymate/issues/4)
- **王天宇**负责错题与复习工作区、任务到期及处理反馈，代码在 `frontend/src/features/review/`。评分和作答回执由他提供给练习页。[SM-03](https://github.com/Eara-if/studymate/issues/3)
- **郑涵月**负责学习周报、统计解释与计划建议入口，代码在 `frontend/src/features/reports/`。AI 候选及失败状态由她定义，对应的课程和练习交互与王婧雯一起验收。[SM-05](https://github.com/Eara-if/studymate/issues/5) · [SM-06](https://github.com/Eara-if/studymate/issues/6)

## 从页面需求到 PR

1. **定任务和状态。** 在 Issue 写清用户要完成的操作、页面入口和接口字段。按场景准备成功、空数据、失败和重试样例。参考[课程设计图](../baseline/ui-ux.md)与[接口交接](../contracts/interfaces.md)。
2. **定版式。** 先复用现有页面布局和共用样式。需要设计建议时，在 Codex 打开 StudyMate 并显式输入 `$ui-ux-pro-max`，附上页面目的和模块编号。使用本地检索挑选适合实际业务的建议。团队可以直接浏览已导入版本的[来源说明](../../.agents/skills/ui-ux-pro-max/UPSTREAM.md)。
3. **用样例实现。** 从 `main` 开功能分支，在各自的 `frontend/src/features/` 目录实现 Vue 页面，用固定数据或替身分别验证页面状态。页面底色、正文、主色、分隔线、焦点和按钮使用 [theme.css](../../frontend/src/styles/theme.css) 的共用样式。涉及全局布局或共用样式的修改请王婧雯参加评审。
4. **在浏览器验收。** 在 `frontend/` 运行 `npm ci` 和 `npm run dev`。桌面和约 390 px 窄屏都走一遍主要操作，用键盘检查表单、按钮、可见焦点和错误反馈，再运行 `npm run build`。
5. **提交可复现的证据。** 独立模块改动用 `Refs #编号`，在 PR 附验证步骤、结果和桌面／窄屏截图。接入真实接口时请两端负责人核对请求、响应及失败恢复，把综合联调结果记入 [SM-08](https://github.com/Eara-if/studymate/issues/8)。

## 界面约定

- 页面像课程目录和学习工作区。正文用高对比墨色，浅纸色铺底，深蓝用于操作与焦点。将课程、任务或学习记录放在主区，创建与辅助操作占较小区域。
- 目录和记录优先用标题、列表和细分隔线组织。标题说明当前页面，控件说明操作，状态反馈给出可采取的下一步。
- 优先使用现有字体与本地回退字体。表单有可见标签，错误与对应字段绑定，页面切换时将键盘焦点移到新页面标题。
