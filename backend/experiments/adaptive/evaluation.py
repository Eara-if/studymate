"""Build a Markdown report and SVG from the raw JSON runs. No network or paid calls."""

import csv
import json
from pathlib import Path
from statistics import mean
import sys


def summarize(root, out):
    def read(name):
        return json.loads((root / (name + ".json")).read_text(encoding="utf8"))

    base, new, inputs = read("baseline"), read("candidate"), read("inputs")
    plans = base["plans"] | new["plans"]
    pools = base["selection"] | new["selection"]
    assert len(inputs["plans"]) == 100 and len(inputs["students"]) == len(inputs["pools"]) == 200
    out.mkdir(parents=True, exist_ok=True)
    rows = [
        "# StudyMate 设计验证 · 学习计划与个性化练习",
        "",
        "基线为 v1.0-poc-baseline（0c98f3a）。所有数据均为固定种子 271828 生成的模拟输入。"
        "测试只验证算法在指定条件下的行为，不能据此推断真实学生的成绩或长期学习效果。",
        "",
        "![排程与选题对照](comparison.svg)",
        "",
        "## P01　回收预算和拆分长任务能否增加覆盖？",
        "",
        "十类场景各十组，等权汇总。普通任务必须完整排入才算覆盖。"
        "利用率为排入分钟数除以预算和考核日前窗口总容量中的较小值。"
        "负载离散度为可用日负载率的总体标准差，越低越均衡。"
        "周中场景的分母保留整周窗口便于同口径比较，旧算法可能使用已经过去的容量。",
        "",
        "|策略|完整覆盖|利用率|负载离散度|复习排入数|时间及预算违规|过去任务数|平均耗时 ms|",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key, items in plans.items():
        avg = {m: mean(r[m] for r in items) for m in ["coverage", "utilization", "spread", "ms"]}
        total = [sum(r[m] for r in items) for m in ["reviews", "violations", "past"]]
        rows.append(
            f"|{key}|{avg['coverage']:.2%}|{avg['utilization']:.2%}|{avg['spread']:.4f}|"
            f"{total[0]}|{total[1]}|{total[2]}|{avg['ms']:.4f}|"
        )
    rows += [
        "",
        "packed 在原算法中关闭均衡选日。baseline 是原有均衡加回退。candidate 按每日容量分配，"
        "先满足到期复习，再按需使用不超过 20% 的专项练习预算。分段无法排完时整项留待调整。"
        "时间及预算违规检查窗口、冲突、时长、考试日、复习截止日和总预算，过去任务另计。"
        "单次计时包含 Python 调用开销，不用来判断线上性能。",
        "",
        "|场景|基线覆盖|候选覆盖|",
        "|---|---:|---:|",
    ]
    labels = [
        "正常",
        "预算紧张",
        "窗口不足",
        "知识点密集",
        "考试临近",
        "碎片时间",
        "不均衡窗口",
        "复习密集",
        "零错题且预算刚好",
        "周中生成",
    ]
    for i, label in enumerate(labels):
        values = [
            mean(r["coverage"] for r in plans[k][10 * i : 10 * i + 10])
            for k in ("baseline", "candidate")
        ]
        rows.append(f"|{label}|{values[0]:.2%}|{values[1]:.2%}|")
    rows += [
        "",
        "采用候选算法生成新版网页草案。周中生成的名义覆盖率会下降，原因是已过时段不能再排任务。"
        "保留旧版 API 策略供回放。本轮未对动态估时的真实准确度做结论，需另收集实际耗时。",
        "",
        "## P02-A　近期表现能否更好地预测下一题？",
        "",
        "前六类各 30 人，依次为稳定高水平、持续薄弱、进步、退步、猜测和间歇失误。"
        "另有 20 名冷启动学生。按学生编号取模划分开发与留出组。每步只用此前最多十道独立题，"
        "不足三题不输出。普通正确率和按 0.8 衰减的加权值直接预测下一题，"
        "BKT 用原有固定参数。对数损失将预测裁至 0.000001 至 0.999999。",
        "",
        "|策略|留出预测数|覆盖率|Brier ↓|对数损失 ↓|分类正确率|",
        "|---|---:|---:|---:|---:|---:|",
    ]
    scores = [r for r in new["scores"] if r["split"] == "test"]
    count = sum(len(r["answers"]) for r in inputs["students"] if r["split"] == "test")
    for strategy in ["rule", "weighted", "bkt"]:
        losses = [r["losses"][strategy] for r in scores]
        a, b = map(mean, zip(*losses))
        correct = mean(
            int(l[0] < 0.25 or (l[0] == 0.25 and inputs["students"][r["student"]]["answers"][r["step"]]))
            for l, r in zip(losses, scores)
        )
        rows.append(f"|{strategy}|{len(scores)}|{len(scores)/count:.2%}|{a:.4f}|{b:.4f}|{correct:.2%}|")
    rows += [
        "",
        "分类阈值为 0.5，覆盖率分母包含所有留出作答，包括冷启动。"
        "加权法的平方误差更低，BKT 对数损失更低。采用加权值作为推荐和默认估时的辅助信号，"
        "周报继续展示可核算的分知识点实际正确率。参数未用真实用户序列校准。",
        "",
        "## P02-B　适度探索能否兼顾薄弱点与多样性？",
        "",
        "200 个固定候选池，每池 48 题，六个考点，抽 15 题。使用固定的知识点表现，隔离诊断变化。"
        "弱项为已知表现低于 0.6 的考点。到期按题目标记计算，同一到期考点可有多道题。",
        "",
        "|策略|弱项题占比|到期题命中率|到期考点覆盖率|24 小时重复率|平均考点数|",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, sets in pools.items():
        qs = sum(sets, [])
        weak = mean(q["mastery"] is not None and q["mastery"] < 0.6 for q in qs)
        due = sum(q["due"] for q in qs) / sum(q["due"] for p in inputs["pools"] for q in p)
        match = mean(any(q["due"] for q in p) for p in sets)
        diversity = mean(len({q["topic"] for q in p}) for p in sets)
        rows.append(
            f"|{name}|{weak:.2%}|{due:.2%}|{match:.2%}|{mean(q['recent'] for q in qs):.2%}|{diversity:.2f}|"
        )
    rows += [
        "",
        "quota 为原有题型配额，weak 仅看薄弱程度，adaptive 为综合推荐。"
        "每池只有一个到期考点。综合推荐减少重复并扩大考点覆盖，但会减少同一到期考点的题数。"
        "保留自主选题为默认，智能推荐供主动选择。专项复习入口不变。"
        "未验证推荐能否改善后续独立测验成绩，也未评估多人并发。",
        "",
        "## 复现",
        "",
        "使用 Python 3.12+、后端开发依赖和 Node 24，在 backend 目录运行以下命令。"
        "输出目录可另选，使用新目录可保留历史记录。原始输入、逐项安排、预测误差、选题明细和每例汇总均在输出目录。",
        "",
        "```shell",
        "python -m experiments.adaptive.compare ../poc-run baseline",
        "python -m experiments.adaptive.compare ../poc-run candidate",
        "python -m experiments.adaptive.evaluation ../poc-run ../poc-run",
        "```",
    ]
    (out / "evaluation.md").write_text("\n".join(rows) + "\n", encoding="utf8")
    with (root / "plans.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["strategy", "index", *[k for k in plans["baseline"][0] if k != "tasks"]])
        for k, items in plans.items():
            for i, r in enumerate(items):
                writer.writerow([k, i, *[v for key, v in r.items() if key != "tasks"]])
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="410" viewBox="0 0 900 410">',
        '<rect width="900" height="410" fill="#f3f6ff" rx="20"/>',
        '<g font-family="Microsoft YaHei, sans-serif" fill="#193650" font-size="19">',
        '<text x="40" y="48" font-size="24" font-weight="bold">StudyMate　模拟实验对照</text>',
        '<text x="610" y="48" fill="#637796">● 原版</text><text x="740" y="48" fill="#007e78">● 改进版</text>',
    ]
    for i, (label, metric) in enumerate(
        [
            ("完整覆盖率", "coverage"),
            ("时间利用率", "utilization"),
            ("近期重复题占比", "recent"),
            ("薄弱考点题占比", "weak"),
        ]
    ):
        y = 85 + i * 79
        svg.append(f'<text x="40" y="{y+25}">{label}</text>')
        for j, color in enumerate(["#637796", "#007e78"]):
            if i < 2:
                value = mean(r[metric] for r in plans[["baseline", "candidate"][j]])
            else:
                value = mean(
                    q["recent"] if i == 2 else q["mastery"] is not None and q["mastery"] < 0.6
                    for p in pools[["quota", "adaptive"][j]]
                    for q in p
                )
            w = max(value * 640, 1)
            svg.append(
                f'<rect x="220" y="{y+j*24}" width="{w}" height="17" rx="4" fill="{color}"/>'
                f'<text x="{230+w}" y="{y+j*24+16}">{value:.2%}</text>'
            )
    (out / "comparison.svg").write_text("\n".join(svg + ["</g></svg>"]), encoding="utf8")


if __name__ == "__main__":
    summarize(*map(Path, sys.argv[1:]))
