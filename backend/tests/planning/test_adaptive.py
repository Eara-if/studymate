from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app.learning import diagnostics, review_signals, weighted
from app.planning.adaptive import adaptive
from app.planning.models import ContentItem, PlanGoal, ReviewDemand
from app.reports.aggregation import SHANGHAI, calculate, midnight
from app.reports.models import AttemptRecord
from tests.study.test_study import study, submission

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


def review(topic, day=0, minutes=30):
    return ReviewDemand(task_id=topic, topic=topic, estimated_minutes=minutes, due_date=MON + timedelta(days=day))


def test_review_priority_uses_both_signals_and_neutral_defaults():
    reviews = [review(t) for t in "ABC"]
    rates = {"A": 0.4, "B": 0.6}
    mastery = {"A": 0.4, "B": 0.5}
    # Equal urgency. Non-urgency contributions are .31, .325 and .30 (unknown).
    for order in (reviews, reversed(reviews)):
        plan = schedule([], budget=30, reviews=order, mastery=mastery, error_rates=rates)
        assert [t.topic for t in plan.tasks] == ["B"]
    # Reducing recent mistakes on B leaves the weaker A first.
    plan = schedule([], budget=30, reviews=reviews, mastery=mastery, error_rates={"A": 0.4, "B": 0.4})
    assert [t.topic for t in plan.tasks] == ["A"]
    neutral = schedule([], budget=30, reviews=reviews, mastery={"A": 0.8, "B": 0.6})
    assert [t.topic for t in neutral.tasks] == ["C"]


def test_urgency_uses_time_left_before_deadline_and_exam():
    options = dict(reviews=[review("A", 1), review("B", 2)], mastery={"A": 0.6, "B": 0.5}, budget=30)
    assert schedule([], **options).tasks[0].topic == "B"
    # With only half of Monday left, A has three full opportunities against B's five.
    cutoff = 19 * 60 + 30
    assert schedule([], cutoff=cutoff, **options).tasks[0].topic == "A"
    # An exam on Wednesday removes B's extra day.
    exam_plan = schedule([], cutoff=cutoff, exam=2, **options)
    assert exam_plan.tasks[0].topic == "B" and exam_plan.tasks[0].task_date < MON + timedelta(days=2)


def test_protect_overdue_and_only_feasible_day():
    signals = dict(mastery={"A": 0, "B": 0, "C": 1}, error_rates={"A": 1, "B": 1, "C": 0})
    late = schedule([], reviews=[review("A"), review("C", -1)], budget=30, **signals)
    assert [t.topic for t in late.tasks] == ["C"]
    competing = [review("A", 1, 30), review("B", 1, 30), review("C", 0, 60)]
    plan = schedule([], reviews=competing, slots=2, **signals)
    assert not plan.uncovered and plan.scheduled_minutes == 120
    assert [(t.task_date, t.topic) for t in plan.tasks] == [
        (MON, "C"), (MON + timedelta(days=1), "A"), (MON + timedelta(days=1), "B"),
    ]


def test_mastery_and_miss_rate_share_eligible_answers(study):
    client, engine, tokens = study
    client.cookies.set("session", tokens[0])
    # First derivative answer is wrong; the same-question retry within 24h is excluded.
    answers = [(1, "C"), (1, "A"), (2, "A"), (6, ["A"]), (9, "12"), (12, "A"), (3, "B")]
    for i, (question, answer) in enumerate(answers):
        body = submission(submissionId=str(i), questionVersionId=f"sample-v{question}", answer=answer)
        assert client.post("/api/practice/submissions", json=body).status_code == 200
    now = datetime.now(SHANGHAI) + timedelta(seconds=1)
    with Session(engine) as db:
        mastery, misses = review_signals(db, "demo-a", "sample-course", now)
        assert mastery == diagnostics(db, "demo-a", "sample-course", now)
        assert mastery == {"导数与微分": weighted([0, 0, 0, 1, 1])}
        assert misses == {"导数与微分": 3 / 5}
        assert review_signals(db, "demo-b", "sample-course", now) == ({}, {})

    # Despite slightly above-neutral mastery, three misses give this topic higher priority.
    week = now.date() + timedelta(days=7 - now.weekday())
    topics = ["函数与极限", "导数与微分"]
    draft = client.post("/api/courses/sample-course/plan-drafts", json={
        "weekStart": week.isoformat(), "policyVersion": "adaptive-v1",
        "goal": {"scope": topics, "examDate": (week + timedelta(days=5)).isoformat(),
                 "availability": [{"weekday": 0, "start": "19:00", "end": "19:30"}]},
        "reviewDemands": [{"taskId": str(i), "topic": t, "dueDate": week.isoformat(), "estimatedMinutes": 30}
                          for i, t in enumerate(topics)],
    })
    assert draft.status_code == 201, draft.text
    assert [task["topic"] for task in draft.json()["tasks"]] == ["导数与微分"]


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


def test_mastered_review_yields_to_learning_when_time_runs_out():
    for kind in ("weak", "new"):
        content = ContentItem(topic="B", kind=kind, estimated_minutes=30)
        options = dict(reviews=[review("A")], mastery={"A": 1}, error_rates={"A": 0})
        plan = schedule([content], budget=30, **options)
        assert [t.topic for t in plan.tasks] == ["B"]
        assert [t.topic for t in plan.uncovered] == ["A"]
        assert "已掌握" in plan.uncovered[0].reason
        full = schedule([content], budget=60, **options)
        assert not full.uncovered and full.scheduled_minutes == 60
        assert schedule([content], budget=30, reviews=[review("A")]).tasks[0].topic == "A"


def test_fresh_mistake_beats_overdue_stable_review_despite_old_scores():
    plan = schedule([item("C")], budget=30, reviews=[review("A", -1), review("B")],
                    mastery={"B": 0.95}, error_rates={"B": 0.1}, streaks={"A": 4, "B": 0})
    assert [t.topic for t in plan.tasks] == ["B"]


def test_multiple_checks_use_only_leftover_time():
    plan = schedule([item("C"), ContentItem(topic="D", kind="weak")], budget=90,
                    reviews=[review("A", 2), review("B", 2)], streaks={"A": 4, "B": 4})
    assert {t.topic for t in plan.tasks} == {"C", "D", "A"}
    assert [t.topic for t in plan.uncovered] == ["B"]
    assert plan.scheduled_minutes == 90
