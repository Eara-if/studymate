# 前端

Vue 3、TypeScript 和 Vite 应用。在此目录运行 `npm ci` 和 `npm run dev`，打开 [本地页面](http://localhost:5173) ，按[项目启动步骤](../README.md#本地启动)配置后端后，可通过用户名注册、登录。可选邮箱和开发演示入口随服务配置显示。课程、文件版本、作答回执与社群授权由后端保存。未提交的答案及续做状态只保留在当前标签页，按用户、课程和练习隔离。页面底部同时检查 `/api/health`，Vite 在本地将 `/api` 转发至端口 8000。生产部署时由同源入口转发 `/api`。

按业务 PR 创建 `src/features/courses/`、`materials/`、`practice/`、`planning/`、`review/`、`reports/`。模块页面由各自负责人实现，王婧雯协调共用 UI。分工、设计检索与验收步骤见[前端制作流程](../docs/guides/frontend-workflow.md)。接口接入前可使用固定样例开发各页面状态，合并验收时覆盖真实联调。

参考 [UI/UX 设计](../docs/baseline/ui-ux.md)和[接口交接](../docs/contracts/interfaces.md)。

新版使用本地 SVG 书本标志、校园插画和学科图形。见[登录首屏](../docs/screenshots/frontend/account/login.png)、[手机注册](../docs/screenshots/frontend/account/register-mobile.png)与[课程列表](../docs/screenshots/frontend/courses/catalog.png)。
