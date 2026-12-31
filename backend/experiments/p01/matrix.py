r"""P01 / SM-04：打印 24 组边界时间表的规则基线、可用窗口与硬约束违规数。

用途：验收时把输出粘进交付记录，替代手工翻测试报告。

    cd backend
    .\.venv\Scripts\python.exe experiments\p01\matrix.py
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.planning import scheduler
from app.planning.models import (
    AvailabilityWindow,
    ContentItem,
    PlanGoal,
    ReviewDemand,
    to_minutes,
)
from app.planning.rules import validate_goal

WEEK_START = date(2026, 1, 5)  # 周一
EXAM_DATE = WEEK_START + timedelta(days=60)

AVAILABILITY_CASES: list[tuple[str, list[AvailabilityWindow]]] = [
    (
        "整周晚间 19:00-22:00",
        [AvailabilityWindow(weekday=d, start="19:00", end="22:00") for d in range(7)],
    ),
    (
        "周一 20:00-21:30",
        [AvailabilityWindow(weekday=0, start="20:00", end="21:30")],
    ),
    (
        "整周 07:30-08:30 与 21:00-22:00 两段",
        [
            AvailabilityWindow(weekday=d, start="07:30", end="08:30")
            for d in range(7)
        ]
        + [
            AvailabilityWindow(weekday=d, start="21:00", end="22:00")
            for d in range(7)
        ],
    ),
    (
        "仅周末 09:00-18:00",
        [AvailabilityWindow(weekday=d, start="09:00", end="18:00") for d in (5, 6)],
    ),
    (
        "整周 12:00-12:10（短于粒度）",
        [AvailabilityWindow(weekday=d, start="12:00", end="12:10") for d in range(7)],
    ),
    ("没有可用时段", []),
]

BUDGET_CASES = [0.5, 1.0, 2.0, 5.0]

REVIEW_DEMANDS = [
    ReviewDemand(
        task_id="t1",
        topic="函数极限",
        due_date=WEEK_START - timedelta(days=2),
        estimated_minutes=15,
    ),
    ReviewDemand(
        task_id="t2",
        topic="导数",
        due_date=WEEK_START + timedelta(days=2),
        estimated_minutes=45,
    ),
    ReviewDemand(
        task_id="t3",
        topic="积分",
        due_date=WEEK_START + timedelta(days=6),
        estimated_minutes=30,
    ),
]

CONTENT_ITEMS = [
    ContentItem(topic="前置：三角恒等变换", kind="prerequisite", estimated_minutes=30),
    ContentItem(topic="薄弱：夹逼定理", kind="weak", estimated_minutes=45),
    ContentItem(topic="未学：洛必达法则", kind="new", estimated_minutes=30),
]


def count_violations(goal: PlanGoal, result) -> list[str]:
    """与 tests/planning/test_planning.py::_assert_hard_constraints 同一套不变式，改为计数。"""

    problems: list[str] = []
    windows: dict[int, list[tuple[int, int]]] = {}
    for window in goal.availability:
        windows.setdefault(window.weekday, []).append(
            (to_minutes(window.start), to_minutes(window.end))
        )

    per_day: dict[date, list[tuple[int, int]]] = {}
    practice: dict[date, int] = {}
    total = 0

    for task in result.tasks:
        start, end = to_minutes(task.start), to_minutes(task.end)
        if task.task_date > goal.exam_date:
            problems.append(f"{task.task_id} 晚于考核日期")
        if end - start != task.estimated_minutes:
            problems.append(f"{task.task_id} 时长与预计分钟不一致")
        day_windows = windows.get(task.task_date.weekday(), [])
        if not any(ws <= start and end <= we for ws, we in day_windows):
            problems.append(f"{task.task_id} 落在可用时段之外")
        per_day.setdefault(task.task_date, []).append((start, end))
        total += task.estimated_minutes
        if task.kind == "practice":
            if task.estimated_minutes != goal.practice_minutes:
                problems.append(f"{task.task_id} 练习组与设定时长不一致")
            practice[task.task_date] = practice.get(task.task_date, 0) + 1
        if task.kind == "review":
            if task.original_due_date is None:
                problems.append(f"{task.task_id} 缺原复习截止日")
            elif task.task_date > max(task.original_due_date, WEEK_START):
                problems.append(f"{task.task_id} 晚于原复习截止日")

    if total != result.scheduled_minutes:
        problems.append("已排入分钟数与任务之和不一致")
    if total > result.capacity_minutes:
        problems.append("超出每周预算")
    if result.buffer_minutes != int(result.capacity_minutes * 0.2) // 15 * 15:
        problems.append("错题预留不是预算的 20%")
    for intervals in per_day.values():
        intervals.sort()
        for previous, current in zip(intervals, intervals[1:]):
            if previous[1] > current[0]:
                problems.append("同一天任务重叠")
    if any(count > 1 for count in practice.values()):
        problems.append("同一天超过一组练习")
    content_minutes = sum(
        task.estimated_minutes
        for task in result.tasks
        if task.kind in {"prerequisite", "weak", "new"}
    )
    if content_minutes > result.capacity_minutes - result.buffer_minutes:
        problems.append("待补内容占用了错题预留")
    return problems


def main() -> int:
    print("| 编号 | 可用时段 | 每周预算 | 容量 | 预留 | 可用分钟 | 已排入 | 未覆盖 | 违规 |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    worst = 0
    index = 0
    for label, windows in AVAILABILITY_CASES:
        for hours in BUDGET_CASES:
            index += 1
            goal = PlanGoal(
                practice_minutes=25,
                exam_date=EXAM_DATE,
                scope=["函数", "极限"],
                weekly_budget_hours=hours,
                availability=windows,
            )
            warnings = validate_goal(goal, WEEK_START)
            result = scheduler.build_schedule(
                goal, WEEK_START, REVIEW_DEMANDS, CONTENT_ITEMS, warnings
            )
            problems = count_violations(goal, result)
            worst = max(worst, len(problems))
            feasible = sum(max(0, to_minutes(window.end) - to_minutes(window.start)) for window in windows)
            print(
                f"| {index} | {label} | {hours:g} 小时 | {result.capacity_minutes} | "
                f"{result.buffer_minutes} | {feasible} | {result.scheduled_minutes} | "
                f"{len(result.uncovered)} | {len(problems)} |"
            )
    print()
    print(f"合计 {index} 组，硬约束违规 {worst} 条。")
    return 0 if worst == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
