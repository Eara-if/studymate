# 前端

Vue 3、TypeScript 和 Vite 应用。在此目录运行 `npm ci` 和 `npm run dev`，打开 [本地页面](http://localhost:5173) 即可用固定样例选用高等数学或新建个人课程。课程列表在当前浏览器标签页刷新后保留。页面底部同时检查 `/api/health`，Vite 在本地将 `/api` 转发至端口 8000。生产部署时由同源入口转发 `/api`。

按业务 PR 创建 `src/features/courses/`、`materials/`、`practice/`、`planning/`、`review/`、`reports/`。模块页面由各自负责人实现，王婧雯协调共用 UI。分工、设计检索与验收步骤见[前端制作流程](../docs/frontend-workflow.md)。接口接入前可使用固定样例开发各页面状态，合并验收时覆盖真实联调。

参考 [UI/UX 设计](../docs/baseline/ui-ux.md)和[接口交接](../docs/interfaces.md)。

页眉和浏览器图标共用「折页 M」标志。移动端可使用正方形、满底色的 [1024 px App 图标](../docs/brand/studymate-app-icon.png)。
