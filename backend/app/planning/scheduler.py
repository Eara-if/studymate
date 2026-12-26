"""ADR-02 第三层：贪心装槽。

先排到期复习，再排学习范围内的知识点，最后用预留的 20% 时间安排
错题处理练习组（每天最多一组，15 题约 36 分钟）。装不下的条目保留原复习
截止日并标为「本周未覆盖」。
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta

from .models import (
    BUFFER_RATIO,
    PRACTICE_SET_MINUTES,
    SLOT_STEP_MINUTES,
    AvailabilityWindow,
    ContentItem,
    PlanGoal,
    PlanTask,
    ReviewDemand,
    ScheduleResult,
    UncoveredTask,
    to_hhmm,
    to_minutes,
)

_KIND_ORDER = {"prerequisite": 0, "weak": 1, "important": 2, "difficult": 2, "new": 3}
_KIND_REASON = {
    "prerequisite": "前置补充",
    "weak": "薄弱知识点",
    "new": "未学内容",
    "important": "重点",
    "difficult": "难点",
}


@dataclass
class _Day:
    """一天内仍可分配的时段，按开始时间升序。"""

    day: date
    free: list[list[int]] = field(default_factory=list)
    used: int = 0

    def allocate(self, minutes: int, earliest: int = 0) -> int | None:
        for index, interval in enumerate(self.free):
            start = max(interval[0], earliest)
            if interval[1] - start < minutes:
                continue
            end = start + minutes
            replacement: list[list[int]] = []
            if start > interval[0]:
                replacement.append([interval[0], start])
            if interval[1] > end:
                replacement.append([end, interval[1]])
            self.free[index : index + 1] = replacement
            self.used += minutes
            return start
        return None

    def latest_end(self) -> int:
        return self.free[-1][1] if self.free else 0


def _floor(minutes: int) -> int:
    return (minutes // SLOT_STEP_MINUTES) * SLOT_STEP_MINUTES


def subtract_tasks(windows: list[AvailabilityWindow], tasks: list[PlanTask]) -> list[AvailabilityWindow]:
    remaining = list(windows)
    for task in tasks:
        next_windows = []
        for window in remaining:
            if (window.weekday != task.task_date.weekday() or
                    task.end <= window.start or window.end <= task.start):
                next_windows.append(window)
                continue
            if window.start < task.start:
                next_windows.append(window.model_copy(update={"end": task.start}))
            if task.end < window.end:
                next_windows.append(window.model_copy(update={"start": task.end}))
        remaining = next_windows
    return remaining


def _build_days(goal: PlanGoal, week_start: date) -> list[_Day]:
    days: list[_Day] = []
    for offset in range(7):
        current = week_start + timedelta(days=offset)
        if current > goal.exam_date:
            break
        day = _Day(day=current)
        for window in goal.availability:
            if window.weekday != current.weekday():
                continue
            start = -_floor(-to_minutes(window.start))
            end = _floor(to_minutes(window.end))
            if end - start >= SLOT_STEP_MINUTES:
                day.free.append([start, end])
        day.free.sort()
        days.append(day)
    return days


def build_schedule(
    goal: PlanGoal,
    week_start: date,
    review_demands: list[ReviewDemand],
    content_items: list[ContentItem],
    warnings: list[str],
) -> ScheduleResult:
    result = _place(goal, week_start, review_demands, content_items, warnings.copy(), True)
    if result.uncovered:
        # Splitting short items across days can consume the only long window.
        packed = _place(goal, week_start, review_demands, content_items, warnings.copy(), False)
        def covered(plan):
            return Counter((t.task_id, t.estimated_minutes) for t in plan.tasks if t.kind != "practice")

        if not covered(packed) <= covered(result):
            result = packed
    warnings[:] = result.warnings
    return result


def _place(goal, week_start, review_demands, content_items, warnings, balance):
    capacity = goal.weekly_budget_minutes
    buffer_minutes = _floor(capacity * BUFFER_RATIO)
    learnable = capacity - buffer_minutes

    days = _build_days(goal, week_start)
    tasks: list[PlanTask] = []
    uncovered: list[UncoveredTask] = []
    scheduled = 0

    # 第二层：到期复习，按截止日紧迫程度排序。
    ordered_reviews = sorted(
        review_demands, key=lambda item: (item.due_date, -item.estimated_minutes, item.task_id)
    )
    review_days: set[date] = set()
    for demand in ordered_reviews:
        original_due = demand.original_due_date or demand.due_date
        if scheduled + demand.estimated_minutes > capacity:
            uncovered.append(
                UncoveredTask(
                    topic=demand.topic,
                    kind="review",
                    original_due_date=original_due,
                    reason="本周预算已满，本周未覆盖",
                )
            )
            continue
        deadline = max(demand.due_date, week_start)
        placed = False
        # 同等负荷优先靠近截止日。
        candidates = sorted(reversed(days), key=lambda d: d.used) if balance else reversed(days)
        for day in candidates:
            if day.day > deadline:
                continue
            start = day.allocate(demand.estimated_minutes)
            if start is None:
                continue
            scheduled += demand.estimated_minutes
            review_days.add(day.day)
            overdue = demand.due_date < week_start
            tasks.append(
                PlanTask(
                    task_id=demand.task_id,
                    task_date=day.day,
                    start=to_hhmm(start),
                    end=to_hhmm(start + demand.estimated_minutes),
                    kind="review",
                    topic=demand.topic,
                    estimated_minutes=demand.estimated_minutes,
                    reason=(
                        f"逾期复习，原定 {original_due.isoformat()}"
                        if overdue
                        else f"到期复习，原定 {original_due.isoformat()}"
                    ),
                    original_due_date=original_due,
                )
            )
            placed = True
            break
        if not placed:
            uncovered.append(
                UncoveredTask(
                    topic=demand.topic,
                    kind="review",
                    original_due_date=original_due,
                    reason=(
                        f"截止 {demand.due_date.isoformat()} 前没有足够连续时段，"
                        "已保留原复习截止日"
                    ),
                )
            )

    # 第三层前半：按知识点类型排序，只用可用预算的 80%。
    ordered_items = sorted(
        content_items,
        key=lambda item: (_KIND_ORDER[item.kind], -item.estimated_minutes, item.topic),
    )
    for item in ordered_items:
        if scheduled + item.estimated_minutes > learnable:
            uncovered.append(
                UncoveredTask(topic=item.topic, kind=item.kind, reason="扣除错题预留后，本周剩余预算不足")
            )
            continue
        placed = False
        for day in sorted(days, key=lambda d: d.used) if balance else days:
            start = day.allocate(item.estimated_minutes)
            if start is None:
                continue
            scheduled += item.estimated_minutes
            tasks.append(
                PlanTask(
                    task_id=f"content-{item.kind}-{item.topic}",
                    task_date=day.day,
                    start=to_hhmm(start),
                    end=to_hhmm(start + item.estimated_minutes),
                    kind=item.kind,
                    topic=item.topic,
                    estimated_minutes=item.estimated_minutes,
                    reason=_KIND_REASON[item.kind],
                )
            )
            placed = True
            break
        if not placed:
            uncovered.append(
                UncoveredTask(topic=item.topic, kind=item.kind, reason="考核日期内没有足够长的连续可用时段")
            )

    # 第三层后半：错题处理练习组，只用预留时间，每天最多一组。
    for day in days:
        if day.day not in review_days:
            continue
        if scheduled + PRACTICE_SET_MINUTES > capacity:
            continue
        start = day.allocate(PRACTICE_SET_MINUTES)
        if start is None:
            continue
        scheduled += PRACTICE_SET_MINUTES
        tasks.append(
            PlanTask(
                task_id=f"practice-{day.day.isoformat()}",
                task_date=day.day,
                start=to_hhmm(start),
                end=to_hhmm(start + PRACTICE_SET_MINUTES),
                kind="practice",
                topic="错题处理",
                estimated_minutes=PRACTICE_SET_MINUTES,
                reason="错题处理练习组：15 题初始估时约 36 分钟，每天最多一组",
            )
        )

    tasks.sort(key=lambda item: (item.task_date, to_minutes(item.start)))
    if uncovered:
        warnings.append(
            f"本周有 {len(uncovered)} 项任务未覆盖，相关条目保留了原复习截止日"
        )

    return ScheduleResult(
        tasks=tasks,
        uncovered=uncovered,
        warnings=warnings,
        capacity_minutes=capacity,
        buffer_minutes=buffer_minutes,
        scheduled_minutes=scheduled,
    )
