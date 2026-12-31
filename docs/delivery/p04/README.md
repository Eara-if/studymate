# P04 · 数据一致性与恢复

[一页实验结论（PDF）](report.pdf)

**2026-12-25（上海时间）**　负责人 王天宇 ｜ 自动化执行 Codex ｜ 人工复核 待复核

StudyMate `27b83ee`（PR #40）｜ Windows · Python 3.10.11 · SQLite 3.40.1 · PostgreSQL 16.16

**9 个场景均符合核查标准。** 在本次样本中未出现重复计分、重复发布、错误覆盖计划或跨周分母漂移。Worker 已发出调用却没有保存响应时，系统只保留未知状态和预算，需人工核账。这个场景按“安全停止”验收。

## 设计问题与决定

当客户端丢失回执、事件迟到或进程中断时，能否在保留历史记录的同时得到一致的作答、复习、周报和计划？假设同一提交只生效一次，周报按原始到期日归属，已确认计划只由合法的新版本替换。外部调用结果未知时，应防止自动重发。

- **可自动处理**　同一 ID 同一内容返回原回执。同考点错答合并待复习任务。保留原到期日、追加更正与周报版本。同库重启读取在用计划。Worker 未发送时可接管首发，已保存响应时可继续发布。
- **需要人做决定**　答案冲突时先核对原作答，另答再用新 ID。旧草案应刷新并重新确认。改分须先核定答案依据。调用结果未知时核查供应商账单，核账只能结算费用，无法补回未保存的响应。
- **需要受控复算**　保留原事件 ID 和关联事实。重复主键由数据库拒绝，实验脚本负责回滚该次插入并触发重建。出现统计偏差时应由负责人复验后再处理。

## 实测记录

[原表 9 行](cases.csv)沿用附件的编号、场景、核查标准和列顺序。R01、R02、R04、R08 在同一临时文件库按序执行，其余场景各用独立库或测试 schema。所有作答、会话和题目更正均为合成样本。

| 项目 | 方法和观察 | 原始证据 |
| --- | --- | --- |
| R01、R02 | 真实 HTTP 提交后丢弃成功响应体，原样重发返回相同回执。用同一 ID 改答案得到 409，仍为 1 次作答、1 条评分、1 条待复习。 | [对应编号](evidence/recovery.json) |
| R03 | 三个 PostgreSQL 会话同时放行，两次同考点错答加一次重试均返回 200。两条错答关联同一条待复习，评分事件只有 2 条。 | [并发事务](evidence/r03.json) |
| R04、R08 | 旧修订 412，过期基线 409，原确认重放返回 v1，现行仍为 v2。同库换进程后计划内容、作答与回执逐项一致。 | [确认序列与重启](evidence/recovery.json) |
| R05 | 12 月 19 日到期的任务推迟至 22 日。推迟前、推迟后、次周补做后三份原周周报均为 3/4。次周补做前分母只含 3 条后续任务。 | [跨周快照](evidence/recovery.json) |
| R06 | 已有快照后写入时间更早的正确作答，再更正原题。周报 v1 → v2 → v3，得分 0/1 → 1/2 → 2/2。无剩余错因的待复习被撤销。旧快照、原回执和原周事实均可回读。 | [版本链](evidence/recovery.json) |
| R07 | 8 条事件逆序写回，再重复 8 次。主动改错待复习日期和连续次数后重建，7 条复习记录、周报 v2 和在用计划 v1 相同，另生成草案的任务和未覆盖项也相同。 | [重建前后](evidence/recovery.json) |
| R09 | 分别在发送前、收到响应但未落库、已落库未发布时终止进程。模拟时钟前移 46 秒，越过 45 秒租约，三个场景分别发布 1、0、1 次。中间场景保留 outcomeUnknown，模拟对账前预留 7500 微元，对账后预留 0、结算 200 微元，重复对账被拒。 | [三处中断与对账](evidence/r09.json) |

**适用范围**　R05–R07 调用后端业务方法并控制业务时间。R06 模拟事件迟到，R07 保留作答、评分、错答关联和任务身份。没有验证外部消息队列、从零重建整库、数据库损毁、实际供应商账单或高负载。R03 是一次三请求并发核查。R09 使用本机 DemoProvider，外部调用与实际费用均为 0。未访问生产库。

## 历史证据与本次复跑

- [历史五环记录](https://github.com/Eara-if/studymate/blob/27b83ee/docs/delivery/sm08-five-rings.md)由李佳桐于 2026-12-18 在 `8e1f63c` 执行，HTTP 28 步无非预期失败。当时后端 347 通过、3 失败、2 跳过。更早的 `3eb30a0` 曾出现重启丢计划和周报 404，时间线见[验证记录](https://github.com/Eara-if/studymate/blob/27b83ee/docs/validation.md)。本次独立复跑 9 项，不沿用历史通过数。
- 分工指定 `b0c076e` 与实测 `27b83ee` 的 `backend` Git 树均为 `f1c7872d7e298beac246a2da8ba7f9ab36c0af82`。[基线 CI](https://github.com/Eara-if/studymate/actions/runs/51045579894) 和 [实测版本 CI](https://github.com/Eara-if/studymate/actions/runs/51486351023) 的 backend、frontend、tasks 均成功，见 [GitHub 运行摘要](evidence/ci.json)。新增实验脚本在本地执行。
- 本次[五环回放](evidence/five-rings.json) 28 步中有 21 个 2xx、7 个预期 4xx。库中作答、评分、回执、复习任务各 2 条，事件 4 条。重启后计划为 v2，周报返回 200。回放中的推迟只验证跨天，跨周分母单独看 R05。
- 本次[后端逐例记录](evidence/pytest.xml)共 375 项，374 通过、0 失败、1 项因没有设置独立 PostgreSQL URL 跳过。该项接入临时库后[单独通过](evidence/pg-test.txt)，两次均有 2 条依赖弃用警告。可按 test_study、test_study_postgres、test_review_integration、test_reports、test_planning_e2e、test_ai 检索。JUnit 已移除主机名，把本机绝对路径改为仓库相对路径，并重新缩进。

## 本地复跑

在对应 Git 工作树使用已安装 `backend/requirements-dev.txt` 和 `backend/experiments/requirements.txt` 的虚拟环境。完整测试包含 FSRS 对照用例。本次使用 fsrs 5.1.3、SQLAlchemy 2.0.59、psycopg 3.3.10、pytest 9.2.0。将压缩包内的三个 `p04_*.py` 放在仓库的 `backend/scripts/`。从仓库根目录启动新的 PowerShell，保持 Python 断言启用。下列命令写到新的临时目录，避免覆盖原始证据。

```powershell
Set-Location backend
$py = '.\.venv\Scripts\python.exe'
$ev = Join-Path $env:TEMP ("studymate-p04-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $ev | Out-Null
$env:PYTHONUTF8 = '1'
$env:DATABASE_URL = 'sqlite://'
$env:STUDYMATE_PUBLIC = '0'
$env:STUDYMATE_AI_PROVIDER = 'demo'
$env:STUDYMATE_AI_EMBEDDED_WORKER = '0'
$env:STUDYMATE_TEST_POSTGRES_URL = ''
& $py -m experiments.p04.replay --out "$ev/five-rings.json"
& $py -m pytest -q -rs --tb=line --junitxml="$ev/pytest.xml"
& $py -m experiments.p04.recovery --out "$ev/recovery.json"
& $py -m experiments.p04.worker --out "$ev/r09.json"
```

R03 另用本机可丢弃的 PostgreSQL 16 测试库。设置 `STUDYMATE_TEST_POSTGRES_URL` 为指向 `127.0.0.1`、显式端口、库名以 `p04_` 开头的 `postgresql+psycopg` 连接串，使用仅能操作测试库的账号。脚本会创建并清理随机 schema。连接串只保留在本地环境变量中。

```powershell
& $py -m experiments.p04.concurrency --out "$ev/r03.json"
if ($LASTEXITCODE -eq 0) { & $py -m pytest -q -rs tests/study/test_study_postgres.py }
```

复跑比较计数、状态、版本关系和比例。随机编号、时间和本机端口会变化。分享日志前去掉主机名、本机路径、连接信息与会话凭据。
