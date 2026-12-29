"""Capacity-aware scheduling. All offsets are in Shanghai minutes from Monday."""

from math import ceil

from .models import (
    SLOT_STEP_MINUTES,
    PlanTask,
    ScheduleResult,
    UncoveredTask,
    to_hhmm,
)
from .scheduler import _build_days, _KIND_ORDER, _KIND_REASON

STEP = SLOT_STEP_MINUTES


def adaptive(goal, week_start, review_demands, content_items, warnings, *, cutoff, mastery=None,
             error_rates=None):
    mastery = mastery or {}
    error_rates = error_rates or {}
    days = _build_days(goal, week_start)
    sizes = {}
    tasks, missing = [], []
    left = goal.capacity_minutes
    for i, day in enumerate(days):
        first = ceil((cutoff - 1440 * i) / STEP) * STEP
        day.free = [[max(a, first), b] for a, b in day.free if b - max(a, first) >= STEP]
        sizes[day.day] = sum(b - a for a, b in day.free)
    if cutoff > 0:
        warnings.append("已排除北京时间当前时刻之前的时段。")
    if sum(sizes.values()) < left:
        warnings.append("考核日前本周剩余可用时间不足，建议调整时段或选择下一周。")

    def ordered(review=False):
        return sorted(
            days,
            key=lambda d: (d.used / max(1, sizes[d.day]), (-1 if review else 1) * d.day.toordinal()),
        )

    def add(day, key, kind, topic, minutes, reason, due=None, activity="learn"):
        nonlocal left
        start = day.allocate(minutes)
        assert start is not None and minutes <= left
        left -= minutes
        tasks.append(
            PlanTask(
                task_id=key, activity=activity,
                task_date=day.day,
                start=to_hhmm(start),
                end=to_hhmm(start + minutes),
                kind=kind,
                topic=topic,
                estimated_minutes=minutes,
                reason=reason,
                original_due_date=due,
            )
        )

    earliest = next((d.day for d in days if sizes[d.day]), week_start)

    def overdue(r):
        return (r.due_date - week_start).days < max(0, cutoff // 1440)

    def deadline(r):
        # Old deadlines may be made up on the first remaining study day.
        return max(r.due_date, earliest) if overdue(r) else r.due_date

    def review_priority(r):
        # Count complete opportunities, not gaps too short for this review.
        limit = deadline(r)
        fits = [sum((b - a) // r.estimated_minutes for a, b in d.free)
                for d in days if d.day <= limit]
        urgency = 1.0 if overdue(r) else 1 / max(1, sum(fits))
        score = (0.40 * urgency + 0.35 * (1 - mastery.get(r.topic, 0.5))
                 + 0.25 * error_rates.get(r.topic, 0.5))
        # Protect a review's only feasible day from more flexible requests.
        flexible = sum(n > 0 for n in fits) > 1
        return (not overdue(r), flexible, -score, r.due_date, -r.estimated_minutes, r.task_id)

    review_days = set()
    for r in sorted(review_demands, key=review_priority):
        due = r.original_due_date or r.due_date
        limit = deadline(r)
        for d in ordered(True):
            if (
                d.day <= limit
                and r.estimated_minutes <= left
                and any(b - a >= r.estimated_minutes for a, b in d.free)
            ):
                reason = "逾期补复习" if d.day > r.due_date else "到期复习"
                if r.due_date < due:
                    reason = f"提前复习，当前截止日 {r.due_date}"
                add(
                    d,
                    r.task_id,
                    "review",
                    r.topic,
                    r.estimated_minutes,
                    reason + f"，原定 {due}",
                    due,
                )
                review_days.add(d.day)
                break
        else:
            missing.append(
                UncoveredTask(
                    topic=r.topic,
                    kind="review",
                    original_due_date=due,
                    reason="剩余可用时间不足" if left < r.estimated_minutes else "截止前无连续复习时段",
                )
            )

    # Reserve only a complete practice set that can actually run.
    reserved = 0
    for d in ordered():
        if (
            goal.practice_minutes is not None
            and d.day in review_days
            and reserved + goal.practice_minutes <= goal.capacity_minutes // 5
            and left >= goal.practice_minutes
            and any(b - a >= goal.practice_minutes for a, b in d.free)
        ):
            add(
                d,
                "practice-" + str(d.day),
                "practice",
                "错题处理",
                goal.practice_minutes,
                "复习日专项练习",
            )
            reserved += goal.practice_minutes

    def duration(item):
        if item.auto_estimate and item.topic in mastery:
            return STEP * ceil(30 * (1.5 - mastery[item.topic]) / STEP)
        return item.estimated_minutes

    def priority(item):
        return (_KIND_ORDER[item.kind], mastery.get(item.topic, 0.6), -duration(item), item.topic)

    for index, item in enumerate(sorted(content_items, key=priority)):
        minutes = duration(item)
        if minutes > left:
            missing.append(UncoveredTask(topic=item.topic, kind=item.kind, reason="剩余可用时间不足"))
            continue
        pieces = []
        for day in ordered():
            if any(b - a >= minutes for a, b in day.free):
                pieces = [(day, minutes)]
                break
        if not pieces and item.allow_split and minutes % STEP == 0:
            # Simulate first, so a failed split cannot silently consume capacity.
            remaining = minutes
            for day in ordered():
                for a, b in day.free:
                    take = min(remaining, (b - a) // STEP * STEP)
                    if take:
                        pieces.append((day, take))
                        remaining -= take
            if remaining:
                pieces = []
        if not pieces:
            missing.append(
                UncoveredTask(topic=item.topic, kind=item.kind, reason="没有足够可用时间或连续时段")
            )
        reason = _KIND_REASON[item.kind]
        if item.auto_estimate and item.topic in mastery:
            reason += f" · 按近期表现估时 {minutes} 分钟"
        for j, (d, m) in enumerate(sorted(pieces, key=lambda p: p[0].day), 1):
            part = f" · 第 {j}/{len(pieces)} 段" if len(pieces) > 1 else ""
            add(d, f"learn-{index}-{j}", item.kind, item.topic, m, reason + part, activity=item.activity)
    if missing:
        warnings.append(f"本周有 {len(missing)} 项任务未覆盖，请调整计划。")
    return ScheduleResult(
        tasks=sorted(tasks, key=lambda t: (t.task_date, t.start)),
        uncovered=missing,
        warnings=warnings,
        capacity_minutes=goal.capacity_minutes,
        buffer_minutes=reserved,
        scheduled_minutes=goal.capacity_minutes - left,
    )
