# 后端

当前入口为 `app/main.py`。启动和测试命令见[仓库首页](../README.md)。

按功能 PR 逐步落地模块。王天宇负责初始工程结构、迁移和会话边界，相关模块权限由各自负责人接入。

- `app/courses/`、`app/materials/` 由王婧雯负责课程资料。
- `app/planning/` 由李佳桐负责目标、计划与确认。
- `app/practice/`、`app/review/` 由王天宇负责作答、评分与复习。
- `app/ai/`、`app/reports/` 由郑涵月负责受控 AI 和周报。
- 由 SM-01 确定 PostgreSQL/Alembic 启动方式，由 SM-06 接入 Worker。同一个模块的迁移和测试随功能 PR 提交。
