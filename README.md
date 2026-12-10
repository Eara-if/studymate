# StudyMate

同济大学《系统分析与设计》G12 课程项目。StudyMate 帮助大学生围绕一门课整理资料、制定计划、做题和复习。学生可以加入预置课程，也可以建立个人课程并上传教材或课件。

**当前进度**　Part I 需求与 Part II 设计资料已归档。仓库提供开发骨架和健康检查，Part III 业务功能和实验按任务实施。

## 加入后从这里开始

1. 在[按负责人列出的任务](docs/tasks.md#按负责人查看)打开自己的 Issue，认领任务并逐项勾选实施步骤。
2. 阅读本模块依赖的[接口交接](docs/interfaces.md)，按[本地启动](#本地启动)确认环境。
3. 从 `main` 切出任务分支，先按模块提交可独立运行的 PR，再接真实接口验收。详见[协作指南](CONTRIBUTING.md)。

- **李佳桐**负责目标、计划、需求追踪与交付整合。从 **SM-04** 开始。
- **王婧雯**负责课程、资料和练习界面。从 **SM-02** 开始。
- **王天宇**负责架构、数据、评分和错题复习。从 **SM-01** 开始。
- **郑涵月**负责 AI、周报与验证。从 **SM-05** 的固定数据样例开始。

## 本地启动

需要 Python 3.12 或 3.13、Node.js 22.12+ 或 24、Git。当前骨架只需启动前后端，页面会通过 Vite 代理请求后端健康检查。

在仓库根目录打开两个终端。后端使用下面的 PowerShell 命令。

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

macOS 或 Linux 将 `.\.venv\Scripts\python.exe` 换成 `./.venv/bin/python`。

第二个终端启动前端。

```sh
cd frontend
npm ci
npm run dev
```

打开 [http://localhost:5173](http://localhost:5173)。后端健康检查在 [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health)，API 文档在 [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)。

后端运行 `python -m pytest`，前端运行 `npm run build`。后端使用虚拟环境中的 Python。

## 实现与资料

- [开发任务清单](docs/tasks.md)记录负责人、评审人、依赖和合并条件。
- [前端制作流程](docs/frontend-workflow.md)包含页面归属、共用样式、设计技能和浏览器验收。
- [接口交接](docs/interfaces.md)记录 IF01–IF04 的字段、事务与异常约定。
- [验证和演示](docs/validation.md)给出闭环演示、风险实验与证据格式。
- [设计资料索引](docs/README.md)提供可直接浏览的需求规格、统一设计报告、界面模型、接口 JSON 和验证计划。
- [backend](backend/README.md)和 [frontend](frontend/README.md)记录各模块拟落地的位置。
- [GitHub 初始化](docs/github.md)用于发布仓库和创建首批 Issues。
