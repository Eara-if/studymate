# StudyMate 设计资料

开发以 Part I SRS 与 Part II 统一设计报告中的范围和变更为基准。第二阶段分册用于查看原接口、图和风险细节。统一报告中的新增方案沿用 CH-01–CH-09，分册编号按各自文档解释。遇到冲突时在对应任务中记录新旧约定，由两端负责人确认后更新仓库契约。

- [Part I 软件需求规格](baseline/srs.md)
- [Part II 统一系统设计报告](baseline/design-report.md)
- [共享设计前提](baseline/shared-design.md)
- [团队设计模型集](baseline/design-models.md)和 [UI/UX 图及交互稿](baseline/ui-ux.md)
- [Part II 原始分工表（Excel）](baseline/part-ii-roles.xlsx)
- [AI 接口 JSON](contracts/ai-interfaces.json)和 [AI 验证计划](contracts/ai-validation-plan.json)

图表随 Markdown 文档一起浏览，点击图片可打开原图。四人的开发入口见[任务清单](project/tasks.md)。

## 运行结构

```mermaid
flowchart LR
  Browser["Vue 3 浏览器端"] --> API["FastAPI 模块化后端"]
  API --> DB[("PostgreSQL · 事务、任务与 Outbox")]
  API --> Files["受控私有资料目录"]
  Worker["解析 / AI Worker"] --> DB
  Worker --> Files
  Worker --> Adapter["服务端 AI 适配器"]
  Adapter --> DeepSeek["DeepSeek API"]
```

仓库第一批实现聚焦课程资料、练习、错题、复习、计划、周报。BKT、前置关系、选题策略及 FSRS 先做独立实验，社群在基础验收以后再评审。API、Worker 和数据库部署细节见统一报告第 2 章。
