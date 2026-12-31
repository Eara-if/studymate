# P05 · DeepSeek Flash 实验记录

2026-12-25 | b4e8087 | sm09-synthetic-v1 | Windows 11、临时 SQLite、ASGI TestClient

## 结论
性能部分未通过。建议先排查单 Worker 排队耗时，再分别记录排队和模型响应时间。内容质量待两人独立评分。本轮没有重试。

## 用量
质量 49 次，负载 10 次，59 次 HTTP 200。L01 空材料在发送前拦截。预算上限 2 元，evidence/budget.json 中 1.416 元为累计预留。evidence/usage.jsonl 按请求记录用量。输入 37,053 token，缓存命中 0，输出 6,302 token。按高峰费率估算 (37053 × 2 + 6302 × 8) / 1000000 = 0.124522 元，未核对账单。
[官方定价](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)

## V02
evidence/quality.json 共 50 例。出题 20/20 生成，解释 19/20 生成，E13 返回证据不足。资料不足组 1 例本地拦截、7 例证据不足、2 例生成解释。L07 指出 10 V 与 20 V 有冲突，L10 给出导数定义但未明确指出缺少具体函数和求值点。
两人对同一份输出独立填写 reviews/review-a.json 和 reviews/review-b.json。出题、解释各自的正确性与来源支持均须至少 18/20，缺口识别至少 9/10。生成状态不能代替质量评分。

## V13
10 名模拟用户、1000 条历史作答。周记录和练习预览各 100 次，P95 分别为 294.82 ms 和 160.69 ms，均达到 2 秒目标。解释任务完成 10/10，5 次超过 10 秒，P95 为 17.228 秒，未达到 10 秒目标。Worker 恢复检查通过。详见 evidence/load.json。预算锁串行执行模型调用，解释耗时包含排队，样本量有限，不能推算线上模型接口 P95。

## 离线检索与证据范围
同日预检的 evidence/retrieval-demo.json 使用同版合成资料，20 条查询的平均 Recall@6 为 0.85。输入长度为估计值。该文件独立于真实调用记录，未计入 59 次调用。reviews/review-a.json 与 reviews/review-b.json 为未填模板。此目录未包含完整 V01–V14 验收报告。
