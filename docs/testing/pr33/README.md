# PR #33 · 学习计划与复习联动测试日志

2026-12-19，原始版本 62b5ebd，修复版本 7bcd372。GitHub 可直接查看 [修复后逐项结果](retest.md) 和 [修复前 474 条明细](results.csv)。下载 [可筛选的测试日志](log.html) 后在浏览器打开，里面保留了四张原始复现截图。失败、重试和子步骤分别记录，不能相加计算通过率。

|原始记录|风险|修复后验证|
|---|---|---|
|003|显示内部键|P06–07 预置高数显示导数与微分|
|005–006|90 分钟预算自动排入 60 分钟|P02–04 按周报建议仅排入 15 分钟，仍支持手动追加|
|007|延期覆盖历史|P05 及后端延期用例分别核对实际截止日、排入与未覆盖时的历史日期|
|008–011|仍排入已完成及推迟任务|P08–12 刷新保留手填项，移除失效自动项|
|014|异步加载使草案缺项仍可确认|P15–17 刷新和生成互斥|
|016–022|周一失败|七天模拟通过，逾期任务仍遵守现行截止日约束|
|圈内审核超时|同步时点击被忽略|等父组件同步完成才允许点击，双账号流程通过|

## 证据与复跑

[专项原始结果](raw/probe.txt) · [日期模拟](raw/calendar.txt) · [排程矩阵](raw/matrix.txt) · [HTTP 回放](raw/replay.txt)。原始 HTML 中其他本机证据文件名仅作索引。未发布本机凭据、环境配置和整库文件。

在 backend 下执行 python -m pytest -q -rs、python -m experiments.p01.matrix 和 python -m experiments.p04.replay。前端安装锁定依赖后执行 npm run build。

浏览器走查在仓库根目录运行 node scripts/browser/planning-smoke.mjs 和 node scripts/browser/course-smoke.mjs。使用 Edge 与 Playwright，STUDY_TEST_PYTHON 指向后端虚拟环境的 Python，STUDY_SMOKE_EVIDENCE 指向仓库外的截图目录。脚本创建临时 SQLite 和合成账号，使用演示模型。

## 记录更正

原交付报告中的 SM-09 三个文件缺失错误在本次环境未复现。实验路径按 lab.py 所在位置解析，原机原因仍需原始异常路径。排程矩阵单跑 24 组，pytest 共 216 种组合，已计入后端总数。
