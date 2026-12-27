"""BR-15 / IF01 的硬约束校验（ADR-02 第一层）。"""

from __future__ import annotations

from datetime import date, timedelta

from .models import (
    HORIZON_DAYS,
    SLOT_STEP_MINUTES,
    AvailabilityWindow,
    PlanGoal,
    PlanRuleViolation,
    to_minutes,
)


def validate_goal(goal: PlanGoal, week_start: date) -> list[str]:
    """校验目标与可用时段，返回不影响执行的提示。

    硬约束违规抛出 :class:`PlanRuleViolation`，由路由层转成 422。
    """

    warnings: list[str] = []
    horizon_end = week_start + timedelta(days=HORIZON_DAYS)

    if goal.exam_date <= week_start or any(week_start + timedelta(days=w.weekday) >= goal.exam_date for w in goal.availability):
        raise PlanRuleViolation("E_EXAM_DATE_PAST", "时间不足，请选择考核日之前的复习时间。")
    if goal.exam_date > horizon_end:
        raise PlanRuleViolation(
            "E_EXAM_DATE_RANGE", "考核日期须在计划周起始日起一年以内"
        )

    _validate_windows(goal.availability)

    budget = goal.capacity_minutes
    if budget > 112 * 60:
        warnings.append("每周超过 112 小时，请核对可用时段并预留休息时间。")
    elif budget > 70 * 60:
        warnings.append("每周超过 70 小时，建议减少任务并留出休息时间。")
    elif budget > 40 * 60:
        warnings.append("每周超过 40 小时，学习安排较集中，请核对可用时段。")
    if not goal.availability:
        warnings.append("尚未填写可用时段，本周无法装入任何任务")
        return warnings

    available = sum(
        to_minutes(item.end) - to_minutes(item.start) for item in goal.availability
    )
    if available < budget:
        warnings.append(
            f"可用时段合计 {available} 分钟，少于每周预算 {budget} 分钟；"
            "不足部分的任务会标为本周未覆盖"
        )
    short = [
        f"周{item.weekday + 1} {item.start}-{item.end}"
        for item in goal.availability
        if to_minutes(item.end) - to_minutes(item.start) < SLOT_STEP_MINUTES
    ]
    if short:
        warnings.append("以下时段短于 15 分钟，无法排入任务：" + "、".join(short))
    return warnings


def _validate_windows(windows: list[AvailabilityWindow]) -> None:
    by_weekday: dict[int, list[AvailabilityWindow]] = {}
    for item in windows:
        by_weekday.setdefault(item.weekday, []).append(item)

    for weekday, items in by_weekday.items():
        ordered = sorted(items, key=lambda w: to_minutes(w.start))
        for previous, current in zip(ordered, ordered[1:]):
            if to_minutes(current.start) < to_minutes(previous.end):
                raise PlanRuleViolation(
                    "E_AVAILABILITY_OVERLAP",
                    f"周{weekday + 1} 的可用时段 {previous.start}-{previous.end} 与 "
                    f"{current.start}-{current.end} 重叠",
                )


def free_minutes(windows: list[AvailabilityWindow]) -> int:
    """可用时段总分钟数。"""

    return sum(to_minutes(item.end) - to_minutes(item.start) for item in windows)


def is_usable_window(window: AvailabilityWindow) -> bool:
    return to_minutes(window.end) - to_minutes(window.start) >= SLOT_STEP_MINUTES
