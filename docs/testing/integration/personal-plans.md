# 个人周报、学习计划与账号联调

2026-12-15 · 集成主分支 #20 和郑涵月的 [#21](https://github.com/Eara-if/studymate/pull/21)（`3cc76e7`）。本记录说明本轮对 Part II 需求基线的变更，保留原提交稿便于追溯。

## 合并与升级

集成分支已包含 #21 的原始提交。直接评审集成分支即可，无需先合并旧版 #21。原周报迁移与课程迁移都叫 0003，测试建库曾绕过这一冲突。保留课程迁移 0003，将周报表移至 0009，并以 0010 增加账号字段、个人草案和确认版本。

1. 备份已有数据库。在后端目录确认目标库，运行 `python -m alembic current`。已正常运行主分支的 0008 数据库可用 `python -m alembic upgrade head` 升级，再用 `python -m alembic check` 核对。
2. 若曾单独跑过旧周报分支的同名 0003，先检查是否存在 `weekly_report_snapshots` 及课程相关字段。历史分叉库应先对照备份和结构，勿直接改版本号。全新库按首页初始化。
3. 老版仅在内存里的计划无法从数据库补回。升级后新建和确认的计划跨重启保留。已有用户名账号时禁止直接降级到仅邮箱的 0009，以免丢失登录方式。

## 交互与验收

| 使用场景 | 操作与预期 |
| --- | --- |
| UC-01 / FR-ACC-01 | [注册](../../screenshots/frontend/account/register-mobile.png)填写 3–32 位字母、数字或下划线组成的用户名、昵称和至少 15 个字符的密码。用户名忽略大小写。保存一次性恢复码。忘记密码时使用用户名和恢复码，重设后旧会话、旧恢复码失效。若同时丢失密码和恢复码且未绑定邮箱，无法自助找回。 |
| UC-12 | 点右上角头像进入[个人中心](../../screenshots/frontend/account/profile-mobile.png)。可改昵称、学校、专业、年级、练习题量和密码，换恢复码，查看并退出其他会话。校园邮箱只代表邮箱验证，个人资料不进入社群。 |
| BR-15 / IF01 | 每周每门课 30–10080 整分钟。超过 40 小时提醒集中学习，超过 70 小时建议休息，超过 112 小时在页面确认时再次询问。时段可用 24:00 表示当日末。跨日拆成两段。当周跨课任务重叠或预算合计超过 168 小时会提示。 |
| BR-16 / BR-17 / IF04 | 高数[本周记录](../../screenshots/frontend/planning/week-mobile.png) → 用周报规划下周 → 填写目标和时段 → [生成草案](../../screenshots/frontend/planning/report-plan.png) → 确认。建议最多占预算的 20%。取消二次确认不启用计划。预置课与个人课遵循相同权限。 |

### 接口说明

- 服务端从会话获取用户。草案、确认单、重试编号、当前计划均按用户和课程限定。不同账号在同一预置课可使用相同提交编号，跨账号读写草案和历史周报返回 404。同一账号的确认在一个事务内完成，最新确认版本生效。提交时仍检查草案版本及当前版本。
- `GET /api/reports/weekly?courseId=…` 生成或复用个人周报快照。用 `aggregateId` 读取 `plan-suggestion` 并提交 `plan-draft`。建议参数 `weeklyBudgetMinutes` 与计划 `goal.weeklyBudgetMinutes` 同为整数分钟。兼容旧 `goal.weeklyBudgetHours`，同时提供两项时必须一致。快照保留自评并排除暂停作答与已撤销复习。重做单列，跳过只统计首次。
- 真实邮件发送需经授权的发件服务。未配置时可直接使用用户名。公网设置见[后端说明](../../../backend/README.md#账号与个人计划)。测试截图来自临时库，含模拟邮件入口。未发送真实邮件。
- 学生认证暂缓，不采集学号或学生证。预留课程邀请码需求，后续仅用于加入指定课程，需考虑有效期、撤销、重复加入和课程成员权限，不能授予查看他人学习数据的权限。

## 测试证据

- 后端 `python -m pytest -q` 配合单独的 `STUDYMATE_TEST_POSTGRES_URL` 运行 300 项通过。含 [双账号与预算边界](../../../backend/tests/planning/test_planning_auth.py)、[账号恢复](../../../backend/tests/account/test_accounts.py)、[周报](../../../backend/tests/reports/test_reports.py)与[数据库并发](../../../backend/tests/study/test_study_postgres.py)。
- 临时 SQLite、PostgreSQL 分别从 0008 升到 0010，检查、回退、再升级。PostgreSQL 另验已存在的邮箱账号升级后仍可登录。
- `python -m experiments.p04.replay` 回放周报 200，独立进程重启后读取原在用版本。前端 `npm run build` 和仓库根目录 `node scripts/browser/course-smoke.mjs` 走查注册、恢复、个人中心、练习、复习、周报和计划确认，使用合成账号。
