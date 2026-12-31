# 个人课程中的 AI 辅导与题库

## 从演示开始

1. 公网站点启动时自动迁移至最新版本。本地开发在 backend 执行 `python -m alembic upgrade head`。
2. 在 Railway 的目标环境选择网站服务，进入 Variables → New Variable。将 `STUDYMATE_AI_PROVIDER` 设为 `demo`，`STUDYMATE_AI_EMBEDDED_WORKER` 设为 `1`。核对待部署改动后点击 Deploy。演示不需要模型密钥，只摘录文字和生成固定示例。
3. 登录后进入个人课程，上传可提取文字的 PDF 或 PPTX。在「AI 辅导」中阅读告知、同意处理、选择版本、输入疑问或知识点。核对结果的来源页，体验反馈与入库。
4. 点「个人题库」尝试回答，再展开参考答案。关闭页面不会保留答题草稿。个人题卡和反馈仅本人可见，不写入正式成绩或周报。标记有误会移出题库。撤回授权、删除来源后，个人结果不可再查看。
5. 如另行在[学习圈](community.md)选择保存的简答题或问答卡投稿，提交的是题干和答案的独立副本。反馈、资料和来源链接不会自动带出。取消收藏、撤回 AI 授权不会撤下已投稿的副本，需要在社群单独撤回。

## 配置真实模型供指定账号验证

正式开放前按 [SM-09](../../backend/experiments/p05/README.md) 完成评测。先核实供应商条款、留存、训练用途和团队预算，只用可授权的测试文件。已在对话、代码或日志中暴露过的密钥应撤销并换新。

在 [DeepSeek 控制台](https://platform.deepseek.com/) 创建新的 API Key。直接在 Railway 服务的 Variables 中逐项录入。密钥只填入服务端变量，不提交至仓库、前端、工单或截图。建议在密钥右侧菜单选择 Seal。密封后仍可更新，无法再从界面读出。部署代码仍能访问密钥，只合并可信变更。参考 [Railway 变量说明](https://docs.railway.com/variables)。

| 变量名 | 值或填写说明 |
| --- | --- |
| `DEEPSEEK_API_KEY` | 仅填写新密钥本身，无引号或 Bearer 前缀 |
| `DEEPSEEK_MODEL` | `deepseek-flash` |
| `DEEPSEEK_INPUT_CNY_PER_MILLION` | `2` |
| `DEEPSEEK_OUTPUT_CNY_PER_MILLION` | `8` |
| `STUDYMATE_AI_EMBEDDED_WORKER` | `1`，适用于本项目的单进程网站部署 |
| `STUDYMATE_AI_TRIAL_USERNAME` | 填写已注册的本人用户名。省略此变量会允许所有符合条件的账号使用，空值则阻止所有真实请求 |
| `STUDYMATE_AI_PROVIDER` | `deepseek` |
| `STUDYMATE_DEEPSEEK_APPROVED` | 团队确认允许测试后才设为 `1`，设为 `0` 并部署可停用新调用 |

上表费率取 2026-12-16 官方 Flash 高峰未缓存输入和输出单价，按每百万 token 人民币保守估计，低峰和缓存可能使预估偏高。启用前请复核[价格页](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)，以供应商账单为准。试用限制在任务创建和发送前分别检查。独立 Worker 部署时，API 和 Worker 的供应商、费率及试用限制需一致，关闭内嵌 Worker。

### 上线检查

- 部署后打开本站 `/api/ai/consents/disclosure`，`provider` 为 `DeepSeek` 表示服务读到了所需配置。此检查不会验证余额、密钥有效性或外部网络。返回 `unavailable` 时检查各项配置及重新部署是否成功。
- 切换模型后需重新同意。用指定账号对一份自编文档提交一次测试问题，核对原文与供应商用量。真实请求可能产生费用。其他账号应无法提交。结果未知时先核对账单，避免重复提交。
- 版本 2 的告知明确包含用户问题。旧授权失效，依赖原授权的结果不再可见。来源或授权失效后，系统隐藏相应题卡，这一步不等于物理清除历史任务。

## 接口

- `POST /api/ai/jobs` 可为 explanation 和 questionGeneration 指定 question（1 至 800 字）。需提供本人可访问的资料版本。请求重试沿用 submissionId。
- `GET /api/ai/study?courseId=…` 获取个人题卡及最近任务 ID。查询任务成功后，用 `GET /api/ai/jobs/{jobId}/study` 读取候选和当前反馈。
- `PUT /api/ai/jobs/{jobId}/items/{itemId}` 可独立更新 feedback（helpful、unhelpful、incorrect）或 saved（布尔值）。保存的是候选引用，客户端不能指定标准答案或修改核对状态。重复保存只保留一条。
