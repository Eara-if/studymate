# SM-06 受控 AI 任务

本模块从当前学生可访问的资料版本提取片段，按 IF02 异步生成出题、解释、笔记或点评候选。个人课程支持资料问答、生成简答题和主动收藏为私人参考练习，初始核对状态为 `aiUnverified`。见[接入说明](../../../docs/guides/ai-study.md)。

## 本地联调

在两个 PowerShell 窗口中进入 `backend`，设置同一个 `DATABASE_URL` 和 `STUDYMATE_AI_PROVIDER=demo`。演示适配器使用当前课程的资料片段构造固定形式的结果。使用已登录的测试账号和至少一份已成功提取文字的个人课程资料。

```powershell
# API 窗口
$env:STUDYMATE_AI_PROVIDER = "demo"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app
```

```powershell
# Worker 窗口
$env:STUDYMATE_AI_PROVIDER = "demo"
.\.venv\Scripts\python.exe -m app.ai.worker
```

1. 查询 `GET /api/ai/consents/disclosure`。确认告知内容后，用 `POST /api/ai/consents` 提交 `{"accepted":true,"disclosureVersion":2}`，取得 `consentId` 和 `version`。告知版本变更后需要重新同意。
2. 在 Swagger 调用 `POST /api/ai/jobs`。示例中的 ID 用当前课程、资料列表和同意接口的真实值替换。

```json
{
  "courseId": "个人课程ID",
  "purpose": "questionGeneration",
  "materialVersionIds": ["已解析的资料版本ID"],
  "knowledgePointIds": [],
  "consentId": "同意记录ID",
  "expectedConsentVersion": 1,
  "submissionId": "sm06-local-01",
  "questionCount": 1,
  "typeCounts": { "short": 1 }
}
```

3. 通过 `GET /api/ai/jobs/{jobId}` 轮询。成功后调用 `GET /api/ai/jobs/{jobId}/candidates`，检查候选和资料页码。同一请求复用原 `submissionId`；改了请求内容就用新的 ID。
4. 用 `DELETE /api/ai/consents` 撤回同意。撤回或删除资料后，任务详情会隐藏相应候选。

验证用例在 `backend/tests/ai/test_ai.py`。Worker 支持 `--once` 执行一个任务。账单确认后可使用 `--reconcile JOB_ID --charged-micros AMOUNT` 录入实际费用，金额单位为百万分之一元。

## 外部模型

经团队核实供应商当期条款、保留设置和训练使用说明后，才启用真实资料发送。API 和 Worker 都须设置 `STUDYMATE_AI_PROVIDER=deepseek`、`STUDYMATE_DEEPSEEK_APPROVED=1`、`DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL`、`DEEPSEEK_INPUT_CNY_PER_MILLION` 和 `DEEPSEEK_OUTPUT_CNY_PER_MILLION`。费率以元/百万 token 填写，输入使用未缓存费率估算。适配器调用结构化 Chat Completions。应用再核对题型、答案和来源引用。[DeepSeek Chat Completions](https://api-docs.deepseek.com/api/create-chat-completion/) · [JSON Output](https://api-docs.deepseek.com/guides/json_mode/)

任务创建时按上限预留额度，发送检查采用北京时间的自然月和自然日。调用超时或发送后崩溃时保留费用预留，标记 `outcomeUnknown`。已有经过校验的响应可在 Worker 重启后继续发布，发布前仍校验同意、源资料和租约。正式内容质量评估由 SM-09 执行。
