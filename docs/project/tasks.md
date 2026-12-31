# Part III 开发任务

四人从同一版 `main` 同时开工。每人负责自己的模块和测试，按下方「可独立提交」交第一批 PR。相邻模块用[共享字段](../contracts/interfaces.md)准备支持成功、失败和重试的固定样例，分别实现接口的提供端与调用端。哪个接口先确认，相关两端就可以先验证。端到端演示统一记在 [SM-08](https://github.com/Eara-if/studymate/issues/8)，由李佳桐协调，四人负责各自的接入与验证。

## 四人同时开的第一批 PR

- **王天宇**提交 PostgreSQL、迁移、会话和样例数据。评分与复习规则可以用固定作答测试并另开 PR。
- **王婧雯**提交双课程入口、资料上传状态和解析规则。练习预览及提交恢复可单独用固定题和回执开发。
- **李佳桐**提交学习目标表单、排程函数和计划草案，用固定时段与复习样例验证。
- **郑涵月**提交周报统计与展示，用固定作答和复习数据验算。AI 流程可用模型替身单独开发。

每个 PR 都能按自己的样例运行和评审。做到完整验收的 PR 用 `Closes #编号`，阶段性提交用 `Refs #编号`。联调清单中只勾选实际用真实接口通过的项目。

## 按负责人查看

- **李佳桐**　[SM-04 学习目标、可用时段和计划确认](https://github.com/Eara-if/studymate/issues/4)、[SM-08 端到端联调、统计回放及课程交付](https://github.com/Eara-if/studymate/issues/8)。 [筛选未完成的 Issue](https://github.com/Eara-if/studymate/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22%E8%B4%9F%E8%B4%A3%E4%BA%BA%EF%BC%9A%E6%9D%8E%E4%BD%B3%E6%A1%90%22)
- **王婧雯**　[SM-02 课程入口、资料上传与解析状态](https://github.com/Eara-if/studymate/issues/2)、[SM-07 练习预览、作答恢复与结果展示](https://github.com/Eara-if/studymate/issues/7)、[SM-11 可选社群的同意、退出与体验验证](https://github.com/Eara-if/studymate/issues/11)。 [筛选未完成的 Issue](https://github.com/Eara-if/studymate/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22%E8%B4%9F%E8%B4%A3%E4%BA%BA%EF%BC%9A%E7%8E%8B%E5%A9%A7%E9%9B%AF%22)
- **王天宇**　[SM-01 基础数据、会话与项目启动](https://github.com/Eara-if/studymate/issues/1)、[SM-03 作答评分、事务回执与复习任务](https://github.com/Eara-if/studymate/issues/3)、[SM-10 诊断、前置关系与复习调度 PoC](https://github.com/Eara-if/studymate/issues/10)。 [筛选未完成的 Issue](https://github.com/Eara-if/studymate/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22%E8%B4%9F%E8%B4%A3%E4%BA%BA%EF%BC%9A%E7%8E%8B%E5%A4%A9%E5%AE%87%22)
- **郑涵月**　[SM-05 带版本的周报与共享计划汇总](https://github.com/Eara-if/studymate/issues/5)、[SM-06 受控 AI 候选生成和异常恢复](https://github.com/Eara-if/studymate/issues/6)、[SM-09 AI 质量、检索与性能验证](https://github.com/Eara-if/studymate/issues/9)。 [筛选未完成的 Issue](https://github.com/Eara-if/studymate/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22%E8%B4%9F%E8%B4%A3%E4%BA%BA%EF%BC%9A%E9%83%91%E6%B6%B5%E6%9C%88%22)

## SM-01 基础数据、会话与项目启动

基础闭环 · 负责人 王天宇 · 评审 李佳桐

- 可独立提交 提交数据库启动、迁移、种子数据与会话模块，并提供可单独运行的启动和权限测试。
- 联调检查 在 SM-08 验证一套数据库和会话能支持各模块的真实请求。
- 工作位置 backend/app/、数据库迁移目录。
- 设计依据 NFR-SEC-01、NFR-REL-01；架构、部署和数据关系。

### 验收

- 提供 PostgreSQL 的本地配置、迁移、合成用户与课程样例，写明首次启动步骤。
- 会话提供用户身份和资源归属判断，验证两个用户的私人课程与文件相互隔离。
- 四位成员可独立启动并复用同一份示例数据。

## SM-02 课程入口、资料上传与解析状态

基础闭环 · 负责人 王婧雯 · 评审 郑涵月、王天宇

- 可独立提交 提交双课程入口、资料状态界面、文件限制和解析样例测试。页面使用固定响应，解析逻辑用自建文件单独验证。
- 联调检查 正式接入会话与私有文件权限，并用真实资料版本核对 IF02 字段。 相关任务 [SM-01](https://github.com/Eara-if/studymate/issues/1)、[SM-06](https://github.com/Eara-if/studymate/issues/6)。
- 工作位置 frontend/src/features/courses/、materials/；backend/app/courses/、materials/。
- 设计依据 IF02、FR-CRS、FR-UPL-01/02、BR-01/02、CH-01。

### 验收

- 先用固定数据完成预置课/个人课入口及上传、解析、部分成功、失败状态。
- 联调后可上传限额内自建文档，展示失败页与可用来源。无文字文件进入 failed，超限输入提示原因。
- 授权用户可回到正确页/张，跨用户或跨课程读取被拒绝。

## SM-03 作答评分、事务回执与复习任务

基础闭环 · 负责人 王天宇 · 评审 王婧雯、李佳桐

- 可独立提交 提交评分规则、回执判断和固定间隔复习逻辑。使用固定题目、事件与仓储替身验证规则，并单独评审本模块数据模型。
- 联调检查 接入共用会话和数据库，验证事务与并发，再与练习页面核对 IF03 回执。 相关任务 [SM-01](https://github.com/Eara-if/studymate/issues/1)、[SM-07](https://github.com/Eara-if/studymate/issues/7)。
- 工作位置 backend/app/practice/、review/；frontend/src/features/review/。
- 设计依据 IF03、FR-PRC-02、FR-GRD-01、FR-REV、BR-12–16、P04。

### 验收

- 同 ID 同请求返回原回执，异请求返回 409，主动重做产生新作答。
- 事务失败时回滚成绩、错题、复习任务与回执。并发不会重复生成仍有效的同知识点复习任务。
- 固定间隔走通从错题到到期、完成、推迟及忽略，保留原定到期日和题目版本。

## SM-04 学习目标、可用时段和计划确认

基础闭环 · 负责人 李佳桐 · 评审 王天宇、郑涵月

- 可独立提交 提交目标表单、规则排程、草案页面和 24 组固定数据测试。用固定的复习输入与版本冲突响应覆盖确认交互。
- 联调检查 接入会话、计划事务与周聚合，验证真实换版、回滚和周报建议。 相关任务 [SM-01](https://github.com/Eara-if/studymate/issues/1)、[SM-05](https://github.com/Eara-if/studymate/issues/5)。
- 工作位置 backend/app/planning/；frontend/src/features/planning/。
- 设计依据 IF01、FR-PLN-01/02、FR-TIME-01、CH-02、P01。

### 验收

- 先用固定时段和复习数据验收草案生成、接受、编辑、拒绝。
- 覆盖草案 412、现行计划 409 和保存回滚。旧计划继续生效，草案输入可恢复，同次重试返回已有确认。
- 跑 P01 的 24 组案例，记录规则基线、可行窗口和硬约束违规数。

## SM-05 带版本的周报与共享计划汇总

基础闭环 · 负责人 郑涵月 · 评审 王天宇、李佳桐

- 可独立提交 提交周报统计函数、固定样例和展示页面。用自建作答、评分修订、复习事件计算并核对预期。
- 联调检查 用真实作答与复习记录生成快照，核对计划与周报读取同一版聚合。 相关任务 [SM-03](https://github.com/Eara-if/studymate/issues/3)、[SM-04](https://github.com/Eara-if/studymate/issues/4)。
- 工作位置 backend/app/reports/；frontend/src/features/reports/。
- 设计依据 IF04、FR-RPT-01、BR-08/16/17、CH-08、V08–V10。

### 验收

- 先以固定样例验证已核对客观题 62.5%、参考分 50%、简答自评单列及跨周复习完成率 3/4。
- 按北京时间周窗口处理推迟、忽略、无到期任务和样本不足。明确重做记录的统计口径。
- 与计划共用带规则和数据版本的聚合，评分修订生成可追溯的新快照。

## SM-06 受控 AI 候选生成和异常恢复

验证 · 负责人 郑涵月 · 评审 王婧雯、王天宇

- 可独立提交 用固定资料片段和模型替身提交出题状态、候选校验和预算规则的可重复测试。
- 联调检查 通过真实资料版本、权限与数据库任务验证发送、发布和 Worker 恢复。 相关任务 [SM-01](https://github.com/Eara-if/studymate/issues/1)、[SM-02](https://github.com/Eara-if/studymate/issues/2)。
- 工作位置 backend/app/ai/、后台 Worker 入口。
- 设计依据 IF02、FR-AI/GEN、CH-05/09、P05、V01/V03–V07/V12。

### 验收

- 先以替身适配器验证资料版本、同意、权限、来源、候选结构和 AI 待核对状态。
- 覆盖发送前撤回、删除后旧响应、同批并发预算、旧租约和未知结果恢复。
- 可在资料不足、超时或预算耗尽时继续用既有合法内容完成学习。

## SM-07 练习预览、作答恢复与结果展示

基础闭环 · 负责人 王婧雯 · 评审 王天宇、郑涵月

- 可独立提交 提交练习预览、跳过、续做、重做、结果页和重试状态，用固定题目与提交回执验收。
- 联调检查 接入真实题目和作答 API，验证实际题量、来源和同一 submissionId 的重试。 相关任务 [SM-02](https://github.com/Eara-if/studymate/issues/2)、[SM-03](https://github.com/Eara-if/studymate/issues/3)。
- 工作位置 frontend/src/features/practice/。
- 设计依据 IF02、IF03、FR-PRC-01–05、FR-GRD-01、NFR-USE-02。

### 验收

- 先用固定样例覆盖不足题、零题、跳过、续做、重做和三类核对状态。
- 联调验证实际题量、来源页码、分项结果；待确认时保留答案和提交 ID。
- 关键流程能通过键盘完成，错误状态有明确下一步。

## SM-08 端到端联调、统计回放及课程交付

验证 · 负责人 李佳桐 · 评审 王婧雯、王天宇、郑涵月

- 可独立提交 先提交演示样例、需求到 PR 的追踪记录及端到端验收脚本。
- 联调检查 四人按各自接口参与一次主流程联调。可先验证已接通的模块，最后复跑完整流程并记录证据。 相关任务 [SM-01](https://github.com/Eara-if/studymate/issues/1)、[SM-02](https://github.com/Eara-if/studymate/issues/2)、[SM-03](https://github.com/Eara-if/studymate/issues/3)、[SM-04](https://github.com/Eara-if/studymate/issues/4)、[SM-05](https://github.com/Eara-if/studymate/issues/5)、[SM-07](https://github.com/Eara-if/studymate/issues/7)。
- 工作位置 docs/testing/validation.md、交付记录。
- 设计依据 IF01–IF04、NFR-STATE-01、P04。

### 验收

- 按闭环演示复现课程、资料、练习、复习、周报和计划，记录版本与验收证据。
- 用重复事件、乱序、更正、跨周推迟、重启和回滚场景复跑，核对投影和快照一致性。
- 更新需求到设计、实现和测试的追踪记录，汇总团队 PR 与讲解材料。

## SM-09 AI 质量、检索与性能验证

验证 · 负责人 郑涵月 · 评审 王天宇、王婧雯

- 可独立提交 先准备可共享的质量与检索样例、参考答案、评分记录和负载数据。
- 联调检查 候选和 Worker 可运行后执行质量、边界与性能测量。 相关任务 [SM-06](https://github.com/Eara-if/studymate/issues/6)。
- 工作位置 docs/contracts/ai-validation-plan.json、验证记录。
- 设计依据 P05、NFR-AI-01、V02/V13/V14。

### 验收

- 补齐 50 例可共享样例的资料版本、输入和参考要点；由两人独立评估准确性与来源。
- 运行 14 项边界验证，并记录 20 条中文检索查询的 Recall@6 与 token 数。
- 记录 10 用户和 1,000 作答下的 P95 和 Worker 恢复；据结果更新风险和启用决定。

## SM-10 诊断、前置关系与复习调度 PoC

扩展 · 负责人 王天宇 · 评审 李佳桐、郑涵月

- 可独立提交 用合成作答观察离线评估知识诊断、前置关系与复习策略。
- 联调检查 在核心复习闭环验收后评审是否接入真实观测或启用候选策略。 相关任务 [SM-03](https://github.com/Eara-if/studymate/issues/3)、[SM-08](https://github.com/Eara-if/studymate/issues/8)。
- 工作位置 独立实验代码与验证记录。
- 设计依据 CH-03/04、FR-KST-01、FR-GRAPH-01、FR-SEL-01、P02/P03。

### 验收

- 在固定基线旁路运行 BKT 和不确定性选题，记录数据资格、模型版本和对照结果。
- 复核前置边，拦截有环和跨课程关系；按最多两层回溯。
- FSRS 在独立实验中与固定间隔比较，基础复习继续可用。

## SM-11 可选社群的同意、退出与体验验证

扩展 · 负责人 王婧雯 · 评审 李佳桐、郑涵月

- 可独立提交 可用教育场景样例独立探索授权与退出的交互原型。
- 联调检查 核心学习闭环验收后再评审社群范围，并验证真实权限和退出操作。 相关任务 [SM-08](https://github.com/Eara-if/studymate/issues/8)。
- 工作位置 frontend/src/features/community/、独立验证记录。
- 设计依据 CH-06、FR-COM-01/02、P06。

### 验收

- 基础学习验收后评审范围，先测试分享、评论与退出流程，再评估排名。
- 默认关闭，各项授权分开；退出有效，贡献事件可冲正，学习成绩不受社群影响。
- 五人完成体验验证并记录实际行为，长期留存留作后续研究。
