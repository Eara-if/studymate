# SM-01 与 SM-03 本地验收记录

2026-12-11，开发分支 feat/sm-foundation，基线 origin/main 5a08201。

| 验证 | 实测 |
| --- | --- |
| PostgreSQL 空库 | 临时原生实例 PostgreSQL 19，Alembic upgrade head、check、downgrade base 通过 |
| 共享样例 | 从迁移后的数据库连续执行两次 python -m app.seed，均成功 |
| 后端 | 为并发测试配置 PostgreSQL 后运行 python -m pytest -q，16 项通过 |
| 隔离与事务 | 双用户私有课程和文件互相不可读。失败注入后无作答、评分、错题、复习任务、回执或事件写入。PostgreSQL 同时提交验证了幂等和未结束任务唯一性 |
| 前端 | Node 22.14 执行 npm ci 和 npm run build 成功。前端首页、Vite 健康代理与后端直连均返回 HTTP 200 |

仓库 Compose 配置为 PostgreSQL 16，本次在原生临时实例验证。组员按 README 独立复现、复习入口挂载、练习恢复和周报联调、PR 评审均待执行。
