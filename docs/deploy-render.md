# StudyMate 公网测试环境

在 Render 的 GitHub 集成中只选择本仓库，使用 [Blueprint](https://dashboard.render.com/blueprints) 读取主分支的 [render.yaml](../render.yaml)。新建一项 Web Service 和一个独立 PostgreSQL 16，均设为 Free、新加坡区域。若已经有同名资源或免费额度不足，先检查现有部署，不重复创建或升级付费。

## 访问和数据

- 网站地址以 Web Service 顶部的 HTTPS 地址为准。用它打开首页，注册用户名、昵称和密码，离线保存恢复码。服务没有接入学校身份系统，测试账号不会获得校内认证。
- 仅使用合成或有权分享的测试资料。测试环境开放注册，资料原件和解析结果占用云数据库空间。小组本地账号、资料和数据库不会随代码同步。
- [Render 免费实例限制](https://render.com/docs/free)包括空闲 15 分钟后休眠、重新启动需等待、1 GB 免费 PostgreSQL 自创建起 30 天到期，免费库无自动备份。演示前提前访问。到期前导出需要保留的数据，或迁移到长效数据库。切换前先备份，核对账号和记录数，切换后复测。
- 备份时按 [Render 数据导入与导出](https://render.com/docs/postgresql-creating-connecting#connecting-from-outside-render) 取得外部连接信息。数据库默认禁用外部访问，需维护者临时仅允许备份机器的出口 IP。安全设置 PGHOST、PGPORT、PGUSER、PGDATABASE、PGSSLMODE 并交互输入密码，使用匹配版本的 `pg_dump -W -Fc --no-owner --no-acl -f studymate.dump`。完成后立即恢复空白访问列表。备份和凭据均不得提交到仓库。
- 公网模式禁用演示会话码、模拟邮箱及 API 文档。没有真实发信配置时，使用用户名注册和一次性恢复码。前端和 API 同源。数据库连接由 Render 内网引用注入，严禁复制到前端或提交日志。

## 自动更新与检查

1. 在分支提交 PR。GitHub Actions 执行前后端、任务清单、公开镜像及临时 PostgreSQL 重启验证。
2. 合入 `main` 后，Render 在该提交的检查通过后启动[自动部署](https://render.com/docs/deploys)。应用在启动时使用数据库锁串行执行 Alembic 升级，仅补缺失的公共课程与题目。迁移需兼容上一版。不要在每次发布时清库或把示例账号写入云库。
3. 核对服务显示 Live，访问 `/api/ready`，`revision` 应与主分支提交前 12 位一致。首页刷新后加载新资源。验收登录、创建个人课、练习和本周记录。再次发布后用同一账号检查数据。
4. 若检查或部署失败，检查对应 GitHub Actions 和 Render Events。数据库已迁移时，回滚代码前先核对结构兼容性。需要回退时优先在分支回退有问题的代码并重新检查。

## 本地复现

在仓库根目录运行 `docker build -t studymate-g12:deploy-test .`，再执行 `python scripts/check_deployment.py`。脚本只使用一次性网络、随机密码和临时 PostgreSQL，Web 端口只绑定回环地址。脚本会移除自己创建的两个测试容器和网络。
