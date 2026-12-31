# StudyMate 公网测试环境

## 首次部署

1. 在 [Neon](https://console.neon.tech/) 的 Free 方案创建独立的 PostgreSQL 16 项目，选择 AWS Singapore。打开 Connect，关闭 Connection pooling，选择数据库所有者，复制带 `sslmode=require` 的 PostgreSQL 直连 URL。保留原始加密参数。启动迁移使用会话锁，[不能使用带 -pooler 的地址](https://neon.com/docs/connect/connection-pooling)。
2. 在 Render 的 GitHub 集成中只选择本仓库，使用 [Blueprint](https://dashboard.render.com/blueprints) 从主分支读取 [render.yaml](../../render.yaml)。预览应只有新加坡区域的一个免费 Web Service。若出现 Render 数据库、付费项目或已有同名服务，先核对分支和现有资源。
3. 仅在 Render 的 `DATABASE_URL` 环境变量中填入直连 URL。不要把它写进仓库、聊天、前端或日志。[sync: false](https://render.com/docs/blueprint-spec) 只在首次创建时提示输入。已有服务需在 Environment 中单独设置。切换已有库前先备份并迁移数据，核对账号和记录数，切换后复测。不要直接删除旧库。

## 访问和数据

- 网站地址以 Web Service 顶部的 HTTPS 地址为准。用它打开首页，注册用户名、昵称和密码，离线保存恢复码。服务没有接入学校身份系统，测试账号不会获得校内认证。
- 仅使用合成或有权分享的测试资料。测试环境开放注册，资料原件和解析结果占用云数据库空间。小组本地账号、资料和数据库不会随代码同步。
- [Render 免费实例](https://render.com/docs/free) 空闲 15 分钟后休眠，演示前提前访问。频繁的探活请求使用不查询数据库的 `/api/health`。仅在验收或排障时调用 `/api/ready` 检查实际连通性，避免定时唤醒数据库。
- [Neon Free](https://neon.com/pricing) 有存储、计算和流量额度，请定期查看用量。演示前和重要迁移前，用直连信息设置 PGHOST、PGPORT、PGUSER、PGDATABASE、PGSSLMODE=require，在仓库外用匹配版本的 `pg_dump -W -Fc --no-owner --no-acl -f studymate.dump` 交互输入密码并备份。妥善保管备份，在独立测试库验证可恢复性。
- 公网模式禁用演示会话码、模拟邮箱及 API 文档。没有真实发信配置时，使用用户名注册和一次性恢复码。前端和 API 同源。

## 自动更新与检查

1. 在分支提交 PR。GitHub Actions 执行前后端、任务清单、公开镜像及临时 PostgreSQL 重启验证。
2. 合入 `main` 后，Render 在该提交的检查通过后启动[自动部署](https://render.com/docs/deploys)。应用在启动时使用数据库锁串行执行 Alembic 升级，仅补缺失的公共课程与题目。迁移需兼容上一版。不要在每次发布时清库或把示例账号写入云库。
3. 核对服务显示 Live，访问 `/api/ready`，`revision` 应与主分支提交前 12 位一致。首页刷新后加载新资源。验收登录、创建个人课、练习和本周记录。再次发布后用同一账号检查数据。
4. 若检查或部署失败，检查对应 GitHub Actions 和 Render Events。数据库已迁移时，回滚代码前先核对结构兼容性。需要回退时优先在分支回退有问题的代码并重新检查。

## 本地复现

在仓库根目录运行 `docker build -t studymate-g12:deploy-test .`，再执行 `python scripts/check_deployment.py`。脚本只使用一次性网络、随机密码和临时 PostgreSQL，Web 端口只绑定回环地址。脚本会移除自己创建的两个测试容器和网络。
