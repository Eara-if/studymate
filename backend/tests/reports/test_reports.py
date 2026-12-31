from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import HTTPException, Response
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.auth.access import current_user
from app.db import Base
from app.main import app
from app.models import Event, Grade
from app.planning.models import ConfirmRequest, DraftCreateRequest
from app.planning.router import confirm_draft, read_active_plan
from app.planning.store import PlanStore
from app.practice.api import Submission, submit
from app.reports.aggregation import DAY, SHANGHAI, calculate, midnight
from app.reports.models import AttemptRecord, ReviewRecord
from app.reports.router import create_plan_draft, historical_report, suggested_plan, weekly_report
from app.review.api import ReviewAction, act
from app.seed import issue_session, seed

WEEK_START = date(2026, 11, 2)
START = midnight(WEEK_START)
END = START + timedelta(days=7)


def example_attempt(identifier, question, when, score=1, **changes):
    return AttemptRecord(
        attempt_id=str(identifier), question_version_id=question, topic="二叉树",
        submitted_at=when, revision=1, redo_of=changes.get("redo_of"),
        category=changes.get("category", "verified"), score=score,
        maximum=changes.get("maximum", 1), answer_seen=changes.get("answer_seen", False),
    )


def test_fixed_scoring_and_review_fixtures():
    attempts = [example_attempt(i, str(i), START, score) for i, score in enumerate([1, 1, 0.5, 0])]
    attempts.extend([
        example_attempt("ref-1", "x", START, category="reference"),
        example_attempt("ref-2", "y", START, 0, category="reference"),
        example_attempt("short-1", "s1", START, None, category="selfAssessment", maximum=None),
        example_attempt("short-2", "s2", START, None, category="selfAssessment", maximum=None),
        example_attempt("redo", "0", START, redo_of="0"),
        example_attempt("skip", "skip", START, None, category="skipped", maximum=None),
        example_attempt("at-end", "excluded", END),
    ])
    reviews = [
        ReviewRecord(task_id=str(i), topic="树", original_due=WEEK_START,
                     due=WEEK_START if i < 3 else END.date(),
                     status="completed" if i < 3 else "postponed", completed_by_week_end=i < 3)
        for i in range(4)
    ]
    metrics = calculate(WEEK_START, END, attempts, reviews, [])
    assert metrics.verified.percent == 70
    assert metrics.reference.percent == 50
    assert (metrics.self_assessments, metrics.redone, metrics.skipped) == (2, 1, 1)
    assert (metrics.review.completed, metrics.review.due, metrics.review.percent) == (3, 4, 75)
    ignored = reviews[-1].model_copy(update={"status": "ignored"})
    assert calculate(WEEK_START, END, attempts, [*reviews[:3], ignored], []).review.percent == 75
    assert calculate(WEEK_START, END, attempts, [], []).review.percent is None


def test_sample_thresholds_and_time_boundaries():
    prior = START - timedelta(days=7)
    attempts = [
        example_attempt(f"{week}-{i}", str(i % 3), week + timedelta(hours=12 * i), score=int(i % 2 == 0))
        for week in (prior, START) for i in range(10)
    ]
    attempts.extend([
        example_attempt("same-day", "0", START + timedelta(hours=23, minutes=59), 0),
        example_attempt("viewed", "other", START + DAY, answer_seen=True),
        example_attempt("old", "old", END - timedelta(days=30, seconds=1)),
        example_attempt("at-30-days", "30-days", END - timedelta(days=30)),
    ])
    metrics = calculate(WEEK_START, END, attempts, [], [])
    assert metrics.trend.current.count == metrics.trend.previous.count == 10
    assert metrics.trend.change_points == 0
    assert calculate(WEEK_START, END, [row for row in attempts if row.attempt_id != f"{START}-9"],
                     [], []).trend.change_points is None
    only_two = [row for row in attempts if row.question_version_id in {"0", "1"}]
    assert calculate(WEEK_START, END, only_two, [], []).recent_performance[0].sample.percent is None
    around_window = [row for row in attempts if row.question_version_id in {"old", "30-days"}]
    assert calculate(WEEK_START, END, around_window, [], []).recent_performance[0].sample.count == 1
    exact_day = [example_attempt("a", "q", START),
                 example_attempt("b", "q", START + DAY - timedelta(seconds=1)),
                 example_attempt("c", "q", START + DAY)]
    assert calculate(WEEK_START, END, exact_day, [], []).trend.current.count == 2


@pytest.fixture
def study(tmp_path, monkeypatch):
    from app.practice import api as practice_api
    from app.reports import router as report_router, service as report_service
    from app.review import api as review_api

    class Clock(datetime):
        now_value = datetime(2026, 11, 8, 15, tzinfo=timezone.utc)

        @classmethod
        def now(cls, tz):
            return cls.now_value.astimezone(tz)

    class ReportClock(datetime):
        @classmethod
        def now(cls, tz):
            return datetime(2026, 11, 23, 10, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(practice_api, "datetime", Clock)
    monkeypatch.setattr(review_api, "datetime", Clock)
    monkeypatch.setattr(report_router, "datetime", ReportClock)
    monkeypatch.setattr(report_service, "datetime", ReportClock)
    engine = create_engine(f"sqlite:///{tmp_path / 'reports.sqlite'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db, db.begin():
        seed(db)
        first = issue_session(db, "demo-a")
        second = issue_session(db, "demo-b")
    try:
        yield engine, Clock, first, second
    finally:
        engine.dispose()


def test_report_routes_registered():
    paths = app.openapi()["paths"]
    assert "get" in paths["/api/reports/weekly"]
    assert "get" in paths["/api/reports/weekly/{aggregate_id}"]
    assert "get" in paths["/api/reports/weekly/{aggregate_id}/plan-suggestion"]
    assert "post" in paths["/api/reports/weekly/{aggregate_id}/plan-draft"]


def read_week(db, user="demo-a", course="sample-course", week=WEEK_START):
    response = Response()
    report = weekly_report(course, db, user, response, week)
    assert response.headers["cache-control"] == "private, no-store"
    return report


def submit_wrong(db, course="sample-course", practice="demo-a-practice", question="sample-v1"):
    return submit(Submission(courseId=course, practiceId=practice, questionVersionId=question,
                             submissionId=practice, answer="wrong"), db, "demo-a")


def test_report_and_suggestion_use_real_events_and_keep_history(study):
    engine, clock, first, second = study
    with Session(engine) as db:
        user = current_user(db, first)
        receipt = submit_wrong(db)
        original = read_week(db)
        assert original.verified.percent == 0
        assert original == read_week(db)
        assert original.attempts[0].submitted_at.astimezone(SHANGHAI).day == 8

        advice = suggested_plan(original.aggregate_id, db, user, Response(), 90)
        assert (advice.aggregate_id, advice.data_revision, advice.rule_version) == (
            original.aggregate_id, original.data_revision, original.rule_version)
        assert advice.limit_minutes == 18
        assert sum(row.minutes for row in advice.adjustments) == 15

        clock.now_value += timedelta(hours=2)
        task_id = receipt["reviewTaskId"]
        act(task_id, ReviewAction(action="postpone", due=date(2026, 11, 16)), db, user)
        next_week = read_week(db, week=WEEK_START + timedelta(days=7))
        assert next_week.verified.count == 0
        assert next_week.review.model_dump() == {"completed": 0, "due": 1, "percent": 0.0}
        assert next_week.reviews[0].status == "postponed"
        clock.now_value += timedelta(days=7)
        act(task_id, ReviewAction(action="complete"), db, user)
        assert read_week(db, week=WEEK_START + timedelta(days=7)).review.completed == 0

    with Session(engine) as db, db.begin():
        db.add(Grade(attempt_id=receipt["attemptId"], revision=2, category="verified", score=1, maximum=1))
        db.add(Event(user_id="demo-a", course_id="sample-course", kind="gradeRevised",
                     occurred_at=clock.now_value, payload={"attemptId": receipt["attemptId"], "revision": 2}))
    with Session(engine) as db:
        updated = read_week(db)
        assert updated.supersedes_aggregate_id == original.aggregate_id
        assert updated.version > original.version
        assert updated.data_revision > original.data_revision
        assert updated.verified.percent == 100
        assert updated.attempts[0].revision == 2
        assert historical_report(original.aggregate_id, db, user, Response()) == original
        assert suggested_plan(original.aggregate_id, db, user, Response(), 90) == advice

        other = current_user(db, second)
        with pytest.raises(HTTPException, match="404"):
            historical_report(original.aggregate_id, db, other, Response())
        with pytest.raises(HTTPException, match="404"):
            suggested_plan(original.aggregate_id, db, other, Response(), 90)
        assert read_week(db, user=other).verified.count == 0
        with pytest.raises(HTTPException, match="404"):
            read_week(db, user=other, course="demo-a-course")
        with pytest.raises(HTTPException, match="422"):
            read_week(db, week=WEEK_START + DAY)
        with pytest.raises(HTTPException, match="401"):
            current_user(db, None)


def test_private_plan_draft_uses_shared_snapshot_and_requires_confirmation(study):
    from app.models import Practice, PracticeItem, QuestionVersion

    engine, _, _, _ = study
    with Session(engine) as db, db.begin():
        db.add(Practice(id="private", user_id="demo-a", course_id="demo-a-course"))
        db.add(QuestionVersion(id="q-private", course_id="demo-a-course", knowledge_point="树",
                               kind="single", verification="verified", answer="A"))
        db.flush()
        db.add(PracticeItem(practice_id="private", question_id="q-private"))
    with Session(engine) as db:
        submit_wrong(db, "demo-a-course", "private", "q-private")
        report = read_week(db, course="demo-a-course")
        goal = {"examDate": "2026-11-20", "scope": ["树"], "weeklyBudgetHours": 2,
                "availability": [{"weekday": 0, "start": "19:00", "end": "21:00"}]}
        baseline = DraftCreateRequest.model_validate({"weekStart": "2026-11-09", "goal": goal})
        store = PlanStore(db, "demo-a")
        draft = create_plan_draft(report.aggregate_id, baseline, db, "demo-a", store)
        assert draft.data_revision == f"{report.data_revision}:{report.aggregate_id}"
        assert any(task.topic == "树" and task.estimated_minutes == 15 for task in draft.tasks)
        assert read_active_plan("demo-a-course", db, "demo-a", store).has_active_plan is False
        confirmation = ConfirmRequest(expectedVersion=None, submissionId="report-confirm")
        confirm_draft(draft.draft_id, confirmation, db, "demo-a", draft.draft_revision, store)
        assert read_active_plan("demo-a-course", db, "demo-a", store).data_revision == draft.data_revision
        shared = read_week(db)
        public = create_plan_draft(shared.aggregate_id, baseline, db, "demo-a", store)
        assert public.course_id == "sample-course"
        assert not store.get_active(public.course_id).has_active_plan
        assert db.scalar(select(Grade.score)) == 0
