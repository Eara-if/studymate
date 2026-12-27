from datetime import date, timedelta

from app.learning import weighted
from app.planning.adaptive import adaptive
from app.planning.models import ContentItem, PlanGoal, ReviewDemand
from app.reports.aggregation import calculate, midnight
from app.reports.models import AttemptRecord

MON = date(2026, 12, 21)


def schedule(items, slots=4, budget=120, exam=5, reviews=(), cutoff=0, practice=None, **kw):
    goal = PlanGoal(
        practice_minutes=practice, scope=["A"],
        exam_date=MON + timedelta(days=exam),
        weekly_budget_minutes=budget,
        availability=[dict(weekday=d, start="19:00", end="20:00") for d in range(slots)],
    )
    return adaptive(goal, MON, list(reviews), items, [], cutoff=cutoff, **kw)


def item(topic="A", minutes=30, **kw):
    return ContentItem(topic=topic, kind="new", estimated_minutes=minutes, **kw)


def test_reclaimed_buffer_and_balance():
    plan = schedule([item(t) for t in "ABCD"])
    assert plan.scheduled_minutes == 120 and plan.buffer_minutes == 0
    assert len({t.task_date for t in plan.tasks}) == 4


def test_today_and_exam():
    plan = schedule([item(t) for t in "AB"], cutoff=1440 + 19 * 60 + 1, exam=2)
    assert [(t.task_date, t.start) for t in plan.tasks] == [(MON + timedelta(days=1), "19:15")]
    assert len(plan.uncovered) == 1
    assert not schedule([item()], cutoff=1440 * 7).tasks


def test_split_atomic_and_opt_out():
    parts = schedule([item(minutes=120)], slots=2).tasks
    assert [p.estimated_minutes for p in parts] == [60, 60]
    assert parts[0].task_id != parts[1].task_id
    assert not schedule([item(minutes=90, allow_split=False)]).tasks
    plan = schedule([item(minutes=120), item("B")], slots=1)
    assert [t.topic for t in plan.tasks] == ["B"]


def test_review_deadline_and_real_reserve():
    review = ReviewDemand(task_id="R", topic="T", estimated_minutes=15, due_date=MON)
    plan = schedule([item()], reviews=[review], budget=180, practice=29)
    assert plan.tasks[0].kind == "review" and plan.tasks[0].task_date == MON
    assert plan.buffer_minutes == 29
    assert schedule([], reviews=[review], budget=120).buffer_minutes == 0


def test_trend_and_manual_override():
    assert weighted([0] * 5 + [1] * 5) > 0.75 > weighted([1] * 5 + [0] * 5)
    result = schedule(
        [item("A", auto_estimate=True), item("B"), item("C", auto_estimate=True)],
        mastery={"A": 0.1, "B": 0.1, "C": 1},
    )
    assert {t.topic: t.estimated_minutes for t in result.tasks} == {"A": 45, "B": 30, "C": 15}


def test_weak_topic_even_with_high_overall_score():
    rows = [
        AttemptRecord(
            attempt_id=str(i),
            question_version_id=str(i),
            topic="A" if i < 3 else "B",
            submitted_at=midnight(MON),
            revision=1,
            redo_of=None,
            category="verified",
            score=int(i >= 3),
            maximum=1,
        )
        for i in range(12)
    ]
    metrics = calculate(MON, midnight(MON) + timedelta(days=1), rows, [], [])
    assert metrics.verified.percent == 75
    assert [(a.topic, a.reason) for a in metrics.adjustments] == [("A", "topic_below_60")]
    sparse = calculate(MON, midnight(MON) + timedelta(days=1), rows[:2], [], [])
    assert sparse.recent_performance[0].sample.percent is None
    assert [a.reason for a in sparse.adjustments] == ["recent_miss"]
