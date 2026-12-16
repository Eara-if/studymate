# SM-09 AI 质量、检索与性能验证

评测复用 SM-06 的资料检索、任务状态和 Worker。样例使用临时 SQLite 数据库及自编资料。用例编号与团队的 [AI 验证计划](../../../docs/contracts/ai-validation-plan.json) 对应。

## 单次有预算的真实验证

默认命令使用演示模型。仅在团队批准、重新确认 Flash 模型和价格、独立实验进程已安全配置后，在 backend 运行下列命令。不要将凭据写进命令或提交报告。实验不读取线上用户资料。线上试用账号限制要保留，在含该变量的进程里本命令会拒绝运行。

```powershell
$env:DATABASE_URL = 'sqlite://'
$env:STUDYMATE_AI_EMBEDDED_WORKER = '0'
$dir = Join-Path $env:TEMP ("sm09-paid-" + [guid]::NewGuid())
python -m experiments.sm09 bounded --confirm-paid --directory $dir
```

只运行固定的 50 个自编质量用例及 10 人 ASGI 测试。两段共用一个进程内额度，按每次最多 6,000 输入和 1,500 输出、每百万 2 和 8 元预留。最多尝试 60 次，预计上界 1.44 元。预留会超过 2 元时拒发。请求异常或实际用量超出预估时停止后续发送。目录须为新目录，保存 quality、两份空白评分表、load 和 budget 等 JSON。预算按本次启动计算，无法代替供应商账单，遇中断先核对账单，重复执行会另计。单独运行其他命令不共享此限制。

## 快速复现

在 `backend` 目录运行。示例把报告写入系统临时目录。

```powershell
$runDir = Join-Path $env:TEMP ("studymate-sm09-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $runDir | Out-Null
$py = ".\.venv\Scripts\python.exe"
& $py -m experiments.sm09 --out "$runDir\quality-demo.json" quality
& $py -m experiments.sm09 --out "$runDir\retrieval.json" retrieval
& $py -m experiments.sm09 --out "$runDir\load-demo.json" load
& $py -m experiments.sm09 --out "$runDir\boundary.json" boundary --offline --evidence "$runDir\retrieval.json" --evidence "$runDir\load-demo.json"
```

- `quality` 生成出题 20 例、解释 20 例、资料不足或冲突 10 例的候选证据，包括参考要点和页码。演示适配器只生成简答题，可验证任务和评分导出流程。
- `retrieval` 对 20 条中文查询计算 Recall@6，记录前 6 个片段、实际送入提示词的页码和 SM-06 的输入估算。指定 `--tokenizer-json` 后，使用评测环境的 `tokenizers` 和对应模型的本地 tokenizer 文件统计消息文本 token。模型计费使用实际调用记录里的 `promptTokens`。
- `load` 并行执行 10 个用户、1,000 条作答，测量周记录、练习预览和解释任务完成时间。另用新的 Worker 进程验证已保存响应能继续发布，以及只记录了发送意图的任务保留费用预留。默认走服务函数，`--transport asgi` 会经过 FastAPI 的会话鉴权和路由。
- `boundary` 对照 V01–V14 汇总现有测试和其他报告。默认包含 ASGI 测试，`--offline` 时保留对应待测项。供应商审核可用 `--evidence` 附上 `kind = "providerPolicyReview"` 的人工记录，包含 `provider`、`reviewedBy`、`checkedOn`、`serviceTermsUrl`、`retentionFinding`、`trainingUseFinding`、`approved` 和 `applicationLogsExcludePrivatePrompts`。

## 真实模型与人工复核

按 [SM-06 配置说明](../../app/ai/README.md) 核实并启用 DeepSeek，然后用同一份合成资料运行 `quality --provider deepseek` 和 `load --transport asgi --provider deepseek`。这两个命令会实际调用模型，并记录对应的用量和耗时。正式上线的性能结论需要注明环境与样本量。

```powershell
& $py -m experiments.sm09 --out "$runDir\quality.json" quality --provider deepseek
& $py -m experiments.sm09 --out "$runDir\review-a.json" review-template "$runDir\quality.json" --reviewer A
& $py -m experiments.sm09 --out "$runDir\review-b.json" review-template "$runDir\quality.json" --reviewer B
```

两人分别对照 `quality.json` 的候选、参考答案和来源，在各自的评分表填写 `true` 或 `false`。出题和解释分别打 `accurate`、`sourceSupported`，资料不足案例填 `reportsGap`。意见分歧可用独立 JSON 复核结果录入 `--resolution`，格式为同一个 `runId` 和 `decisions` 数组。每项写用例 ID `caseId`、最终评分以及 `notes`。

```powershell
& $py -m experiments.sm09 --out "$runDir\score.json" score "$runDir\quality.json" "$runDir\review-a.json" "$runDir\review-b.json"
```

质量门槛按四项分别计算。出题正确、出题来源支持、解释正确、解释来源支持各需至少 18 例。资料不足组至少 9 例正确说明缺口。最终用 `boundary --evidence` 加入评分、检索、性能和供应商审核报告，查看未通过和待完成的用例。

## 本地基线记录

2026-12-16，在 `3255296` 基线与本目录评测代码上，用 `sm09-synthetic-v1` 执行本地演示。50 例均生成了评测记录，等候人工评分的记录包含成功、校验失败和资料不足三种结果。

20 条检索查询的平均 Recall@6 为 **0.70**。SM-06 的输入估算为 1,963–2,139。本轮使用 UTF-8 字节数加固定开销估算，分词器计量待补。

10 名用户、1,000 条作答、SQLite 服务函数模式下，各 100 个普通调用的 P95 为周记录 **386.66 ms**、练习预览 **294.27 ms**。10 个演示解释任务的客户端完成时间 P95 为 **3,226.43 ms**，包括排队和轮询。独立 Worker 进程复现了两种恢复结果：已保存的响应继续发布，只记录发送意图的任务进入 `outcomeUnknown` 并保留预留额度。

14 个边界用例中，8 项通过本地检查，6 项为部分完成。真实模型的独立双人评分、正式 token 计量、ASGI 并发和接口回归、供应商核验仍待完成。
