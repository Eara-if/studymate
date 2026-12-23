# 李佳桐 · 剩余 PoC 分工交付包（P03、P06）

依据 `D:\系统分析\StudyMate-PoC-Assignments\00-分工与交付.txt`，仓库基线 `main b0c076e`（PR #39），整理日期 2026-12-23。

## 交付清单

| 文件 | 用途 | 当前状态 |
| --- | --- | --- |
| [`p03-review-table-lijiatong.csv`](p03-review-table-lijiatong.csv) | 李佳桐的 P03 独立审核表：预置课《数据结构》20 个知识点 + 个人课《Python 程序设计》20 个知识点，共 40 行 | 判断与依据已整理（助手按委托起草，待李佳桐本人复核并补录每行用时）；用时秒=待测 |
| [`p03-review-table-wangtianyu-blank.csv`](p03-review-table-wangtianyu-blank.csv) | 发给王天宇的同一份空白判断表（课程/知识点/候选前置/来源已填，判断/依据/用时留空） | 待发给王天宇独立填写 |
| [`p03-report.md`](p03-report.md) | P03 一页结论：设计问题、方法、初稿结果、决定规则、局限 | 第二评审、一致率、平均用时、分歧案例待测 |
| [`compare_p03.py`](compare_p03.py) | 两人表收齐后计算一致率、平均用时并列出分歧 | 可直接运行 |
| [`p06-record-lijiatong.csv`](p06-record-lijiatong.csv) | P06 李佳桐负责的 U04、U05 试用记录（各 6 环节） | 未测；表中全部保留未测/待测 |
| [`p06-report-and-protocol.md`](p06-report-and-protocol.md) | P06 试用方案、同意说明、记录口径与一页结论 | 真人试用待执行（0/2） |

## 诚实边界

- P03 初稿是助手按李佳桐委托整理的独立判断，不是两人都已完成的真人审核；第二评审王天宇、一致率、平均审核用时与分歧案例仍未完成，已在报告中标注待测。
- P06 的 U04、U05 需要两名真实非开发同学参与试用，不能用模拟或自动化测试替代；当前 0/2，已准备可直接执行的脚本与表格，实测数据待真人试用后补入。
- 预置《数据结构》课程在仓库中没有印刷教材页码，表中用题库题号作为可追溯来源；个人课《Python 程序设计》使用 Python 3.12 官方教程章节号代替页码，未编造教材版次/页码。

## 李佳桐完成剩余部分的操作顺序

1. 通读 `p03-review-table-lijiatong.csv` 确认 40 行判断，补填每行实际用时秒（如以分钟计请换算成秒）。
2. 把 `p03-review-table-wangtianyu-blank.csv` 发给王天宇；收回其填写版后，另存为 `p03-review-table-wangtianyu-filled.csv`，运行：
   `python docs/delivery/p03-p06/compare_p03.py docs/delivery/p03-p06/p03-review-table-lijiatong.csv docs/delivery/p03-p06/p03-review-table-wangtianyu-filled.csv`
   将一致率、平均用时、分歧清单与最终决定补进 `p03-report.md`。
3. 按 `p06-report-and-protocol.md` 邀请 U04、U05 两名同学，执行六环节试用并填写 `p06-record-lijiatong.csv`；把第二账号核对结果与脱敏截图放入本目录 `evidence/`，再将实测汇总补进 `p06-report-and-protocol.md`。
4. 提交前把本地 `D:\系统分析\StudyMate-PoC-Assignments\李佳桐-P03-P06\` 中的同名中文文件一并交付（内容与本目录一致）。
