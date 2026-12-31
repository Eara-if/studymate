"""Run from backend as python -m experiments.adaptive.compare DATA_DIR baseline|candidate."""

from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from random import Random
from statistics import mean, pstdev
from time import perf_counter
import json
import sys
import subprocess
from hashlib import sha256

from app.planning import scheduler
from app.planning.models import ContentItem, PlanGoal, ReviewDemand, to_minutes, to_hhmm
from experiments.p02.diagnosis import Observation, predict, START, _loss

WEEK = date(2026, 12, 21)
GROUPS = [
    "normal",
    "budget",
    "windows",
    "many",
    "exam",
    "fragmented",
    "uneven",
    "reviews",
    "noReviews",
    "midweek",
]


def fixtures():
    rng = Random(271828)
    plans, students, pools = [], [], []
    for group in GROUPS:
        for j in range(10):
            windows = [120] * 4
            budget, exam, now = 330, 7, -1
            tasks = [30] * (4 + j % 4)
            reviews = []
            if group == "budget":
                budget = 60 + 15 * j
                tasks = [45] * 8
            if group == "windows":
                windows = [30, 30, 15 * j]
            if group == "many":
                tasks = [30] * (20 + 3 * j)
            if group == "exam":
                exam = j % 3
                tasks = [60] * 6
            if group == "fragmented":
                windows = [30 + 15 * (j % 3)] * 5
                tasks = [90, 60, 45, 30]
            if group == "uneven":
                windows = [30, 180, 60, 120]
                rng.shuffle(windows)
                tasks = [30] * 9
            if group == "reviews":
                reviews = [rng.randrange(4) for _ in range(6 + j)]
            if group == "noReviews":
                budget = sum(tasks)
            if group == "midweek":
                now = j % 3 + 1
            plans.append(
                dict(
                    group=group,
                    windows=windows,
                    budget=budget,
                    exam=exam,
                    now=now,
                    tasks=tasks,
                    reviews=reviews,
                )
            )
    for i in range(200):
        group = i // 30
        probs = [
            [0.9] * 14,
            [0.15] * 14,
            [0.2] * 7 + [0.85] * 7,
            [0.85] * 7 + [0.2] * 7,
            [0.25] * 14,
            [0.95 if k % 5 else 0.45 for k in range(14)],
            [0.5] * 3,
        ][group]
        students.append(
            dict(
                group=group,
                split="dev" if i % 3 == 0 else "test",
                answers=[int(rng.random() < p) for p in probs],
            )
        )
        pool = [
            dict(
                topic=str(k % 6),
                questionVersionId=str(k),
                type=rng.choice(["single", "multiple", "trueFalse", "short", "fill"]),
                due=k % 6 == i % 6,
                recent=rng.random() < 0.22,
                mastery=[0.18, 0.42, 0.62, 0.8, 0.92, None][k % 6],
            )
            for k in range(48)
        ]
        rng.shuffle(pool)
        pools.append(sorted(pool, key=lambda q: (not q["due"], q["recent"])))
    return dict(plans=plans, students=students, pools=pools)


def plan(case, mode):
    windows = case["windows"]
    items = [
        ContentItem(topic=str(i), kind="new", estimated_minutes=m) for i, m in enumerate(case["tasks"])
    ]
    goal = PlanGoal(
        scope=[i.topic for i in items],
        exam_date=WEEK + timedelta(days=case["exam"]),
        weekly_budget_minutes=case["budget"],
        availability=[
            dict(weekday=d, start="18:00", end=to_hhmm(1080 + m)) for d, m in enumerate(windows) if m
        ],
    )
    reviews = [
        ReviewDemand(
            topic="R" + str(i),
            task_id="r" + str(i),
            estimated_minutes=30,
            due_date=WEEK + timedelta(days=d),
        )
        for i, d in enumerate(case["reviews"])
    ]
    args = goal, WEEK, reviews, items, []
    now = case["now"] * 1440 + 1110
    start = perf_counter()
    if mode == "packed":
        out = scheduler._place(*args, False)
    elif mode == "baseline":
        out = scheduler.build_schedule(*args)
    else:
        from app.planning.adaptive import adaptive

        out = adaptive(*args, cutoff=now)
    ms = (perf_counter() - start) * 1000
    load, done, bad, past = Counter(), Counter(), 0, 0
    ends = Counter()
    for t in out.tasks:
        d = (t.task_date - WEEK).days
        a, b = to_minutes(t.start), to_minutes(t.end)
        bad += int(
            d < 0
            or d >= len(windows)
            or d > case["exam"]
            or a < 1080
            or b > 1080 + windows[d]
            or a < ends[d]
            or b - a != t.estimated_minutes
            or (t.kind == "review" and t.task_date > t.original_due_date)
        )
        ends[d] = b
        past += int(d * 1440 + a < now)
        load[d] += b - a
        done[t.topic] += b - a
    bad += int(sum(load.values()) > case["budget"])
    return dict(
        group=case["group"],
        coverage=mean(int(done[i.topic] == i.estimated_minutes) for i in items),
        utilization=sum(load.values()) / min(case["budget"], sum(windows[: case["exam"] + 1])),
        spread=pstdev([load[d] / m for d, m in enumerate(windows) if m and d <= case["exam"]]),
        reviews=sum(t.kind == "review" for t in out.tasks),
        violations=bad,
        past=past,
        ms=ms,
        tasks=[t.model_dump(mode="json") for t in out.tasks],
    )


def run(root, mode):
    root.mkdir(exist_ok=True, parents=True)
    data = root / "inputs.json"
    if not data.exists():
        assert mode == "baseline"
        data.write_text(json.dumps(fixtures()), encoding="utf8")
    f = json.loads(data.read_text(encoding="utf8"))
    assert (
        sha256(data.read_bytes()).hexdigest()
        == "61701bf56c9ecf1154814af614c7a40dfe184fd0ddf8917be166f14d16b28984"
    )
    assert f == fixtures(), "dataset changed"
    plans = {
        s: [plan(c, s) for c in f["plans"]]
        for s in (["packed", "baseline"] if mode == "baseline" else ["candidate"])
    }
    scores = []
    for i, row in enumerate(f["students"]):
        history = []
        for k, y in enumerate(row["answers"]):
            values = predict(history[-10:])
            if values:
                if mode == "candidate":
                    from app.learning import weighted

                    values["weighted"] = weighted(row["answers"][max(0, k - 10) : k])
                scores.append(
                    dict(
                        student=i,
                        split=row["split"],
                        step=k,
                        losses={s: _loss(p, y) for s, p in values.items()},
                    )
                )
            history.append(Observation(START + timedelta(days=k), str(k), bool(y)))
    selection = json.loads(
        subprocess.check_output(["node", "experiments/p02/select.mjs", str(data), mode], encoding="utf8")
    )
    (root / (mode + ".json")).write_text(
        json.dumps(dict(plans=plans, scores=scores, selection=selection), ensure_ascii=False),
        encoding="utf8",
    )
    for name, rows in plans.items():
        print(
            name, {k: round(mean(r[k] for r in rows), 4) for k in rows[0] if k not in ("group", "tasks")}
        )


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
