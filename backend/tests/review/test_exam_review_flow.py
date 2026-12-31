"""Exams affect scheduling, never the identity of a receipt or the original reporting week."""
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Event, PlanDraftRow, PlanExam, QuestionVersion, ReviewTask
from app.planning import store
from app.practice import api as practice, preview, revisions
from app.reports import service
from app.review import api as reviews
from app.review.progress import rebuild_open_task
from app.review.schedule import SHANGHAI, next_review
from tests.study.test_study import study, submission

DAY = timedelta(days=1)
TODAY = date(2026, 12, 29)
EXAM = date(2027, 1, 8)
COURSE = "sample-course"
USER = "demo-a"
LIST = "/api/reviews?courseId=" + COURSE
SUBMIT = "/api/practice/submissions"


class Clock(datetime):
    day = TODAY

    @classmethod
    def now(cls, tz=None):
        return datetime.combine(cls.day, datetime.min.time(), SHANGHAI).astimezone(tz)


@pytest.fixture
def student(study, monkeypatch):
    client, engine, tokens = study
    client.cookies.set("session", tokens[0])
    monkeypatch.setattr(Clock, "day", TODAY)
    for module in (practice, preview, revisions, reviews, service):
        monkeypatch.setattr(module, "datetime", Clock)
    monkeypatch.setattr(store, "utc_now", lambda: Clock.now(timezone.utc))
    return client, engine


def answer(client, key, *, task=None, correct=False):
    body = submission(submissionId=key, questionVersionId="sample-v2" if task else "sample-v1",
                      answer="B" if correct else "C", reviewTaskId=task)
    response = client.post(SUBMIT, json=body)
    assert response.status_code == 200, response.text
    return response.json()


def current(client):
    return next(row for row in client.get(LIST).json() if row["status"] == "open")


def set_exam(client, exam=EXAM, demands=None):
    week = TODAY - DAY
    payload = dict(weekStart=week.isoformat(), reviewDemands=demands or [],
                   goal=dict(examDate=exam.isoformat(), scope=["sample-topic"],
                             availability=[dict(weekday=1, start="18:00", end="20:00")]))
    resp = client.post(f"/api/courses/{COURSE}/plan-drafts", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def fourth_answer(client, *, pin_before_last=False):
    Clock.day = TODAY - 25 * DAY
    task_id = answer(client, "wrong")["reviewTaskId"]
    for streak, gap in enumerate((1, 3, 7, 14), 1):
        Clock.day += gap * DAY
        if streak == 4 and pin_before_last:
            # Establish the exam before answering the due 14-day task. If it was
            # already known on day -14, that task itself would be the exam check.
            set_exam(client)
        result = answer(client, f"independent-{streak}", task=task_id, correct=True)
        assert result["nextReview"]["streak"] == streak
        task_id = result["nextReview"]["taskId"]
    return result["nextReview"]


@pytest.mark.parametrize("exam", [None, TODAY - DAY, TODAY, TODAY + 60 * DAY])
def test_original_intervals_without_time_pressure(exam):
    for streak, interval in enumerate((1, 3, 7, 14, 30)):
        result = next_review(TODAY, streak, exam)
        assert result.due == TODAY + interval * DAY and not result.exam_check


@pytest.mark.parametrize("correct", [True, False])
def test_exam_check_receipt_and_followup(student, correct):
    client, engine = student
    next_task = fourth_answer(client, pin_before_last=True)
    assert next_task["examCheck"] and next_task["due"] == "2027-01-03"
    assert current(client)["originalDue"] == next_task["due"]
    assert not client.get(LIST + "&dueOnly=true").json()
    Clock.day = TODAY + 5 * DAY
    assert client.get(LIST + "&dueOnly=true").json() == [current(client)]
    result = answer(client, "exam", task=next_task["taskId"], correct=correct)
    assert answer(client, "exam", task=next_task["taskId"], correct=correct) == result
    following = result["nextReview"]
    assert following["due"] == ("2027-02-02" if correct else "2027-01-04")
    assert following.get("examPassed", False) == correct
    assert following["streak"] == (4 if correct else 0)
    with Session(engine) as db, db.begin():
        task = db.get(ReviewTask, following["taskId"])
        task.due, task.exam_state = TODAY, None
        rebuild_open_task(db, USER, COURSE, "sample-topic")
        assert task.due.isoformat() == following["due"]
        assert task.exam_state == ("passed" if correct else None)
    if correct:
        assert not client.get(LIST + "&weekStart=2027-01-04").json()
        Clock.day += DAY
        answer(client, "relapse")
        assert current(client)["due"] == "2027-01-05" and current(client)["streak"] == 0


def test_preview_then_lock_retimes_existing_only_once(student):
    client, engine = student
    old = fourth_answer(client)
    assert old["due"] == "2027-01-28"
    query = LIST + "&weekStart=2026-12-28"
    assert not client.get(query).json()
    row, = client.get(query + "&examDate=2027-01-08").json()
    assert row["examCheck"] and row["due"] == "2027-01-03" and row["originalDue"] == old["due"]
    assert current(client)["due"] == old["due"]
    assert client.get(LIST + "&weekStart=2026-12-29").status_code == 422
    assert client.get(query + "&dueOnly=true").status_code == 422
    demand = dict(taskId=row["taskId"], topic=row["knowledgePoint"], dueDate=row["due"],
                  originalDueDate=row["originalDue"])
    draft = set_exam(client, demands=[demand])
    assert draft["tasks"][0]["originalDueDate"] == old["due"]
    assert current(client) == row
    Clock.day += 5 * DAY
    set_exam(client)
    assert current(client) == row
    with Session(engine) as db:
        changes = list(db.scalars(select(Event).where(Event.kind == "reviewExamAdjusted")))
        assert len(changes) == 1
        report = service.capture_week(db, USER, COURSE, TODAY - DAY)
        assert row["taskId"] not in {r.task_id for r in report.reviews}
        assert row["taskId"] in {a.task_id for a in report.adjustments}
        rebuild_open_task(db, USER, COURSE, "sample-topic")
        assert db.get(ReviewTask, row["taskId"]).exam_state == "check"
    # The report counts by original week, but a suggested draft uses the actual deadline.
    url = f"/api/reports/weekly/{report.aggregate_id}/plan-draft"
    body = dict(weekStart="2027-01-04", goal=dict(examDate=EXAM.isoformat(), scope=["sample-topic"],
                                                availability=[dict(weekday=0, start="18:00", end="20:00")]))
    suggested = client.post(url, json=body)
    assert suggested.status_code == 201, suggested.text
    with Session(engine) as db:
        saved = db.get(PlanDraftRow, suggested.json()["draftId"])
        demand, = saved.payload["request"]["review_demands"]
        assert demand["due_date"] == row["due"] and demand["original_due_date"] == old["due"]
    assert answer(client, "pass-early", task=row["taskId"], correct=True)["nextReview"]["examPassed"]
    assert not client.post(url, json=body).json()["tasks"]


def test_only_an_independent_success_ends_the_check(student):
    client, _ = student
    set_exam(client, TODAY + 5 * DAY)
    key = answer(client, "wrong")["reviewTaskId"]
    first = answer(client, "right", task=key, correct=True)["nextReview"]
    Clock.day += 2 * DAY
    action = f"/api/reviews/{first['taskId']}/actions"
    assert client.post(action, json={"action": "complete"}).json()["reviewedOnly"]
    pending = current(client)
    assert pending["examCheck"] and pending["streak"] == 1
    Clock.day += DAY
    following = answer(client, "pass", task=pending["taskId"], correct=True)["nextReview"]
    assert following["examPassed"] and following["streak"] == 2
    assert following["due"] == (Clock.day + 7 * DAY).isoformat()


def test_postpone_and_correction_replay(student):
    client, engine = student
    set_exam(client, TODAY + 5 * DAY)
    key = answer(client, "wrong")["reviewTaskId"]
    result = answer(client, "right", task=key, correct=True)
    early = result["nextReview"]
    assert early["due"] == "2026-12-31" and early["examCheck"]
    action = f"/api/reviews/{early['taskId']}/actions"
    assert client.post(action, json=dict(action="postpone", due="2027-01-03")).status_code == 422
    assert client.post(action, json=dict(action="postpone", due="2027-01-02")).status_code == 200
    postponed = current(client)
    assert postponed["originalDue"] == early["due"] and postponed["due"] == "2027-01-02"
    wrong = answer(client, "disputed")
    assert current(client)["streak"] == 0 and not current(client)["examCheck"]
    correct_disputed_answer(engine, wrong)
    assert current(client) == postponed
    assert answer(client, "right", task=key, correct=True) == result


def correct_disputed_answer(engine, wrong):
    with Session(engine) as db, db.begin():
        db.add(QuestionVersion(id="fixed", course_id=COURSE, root_version_id="sample-v1",
                               kind="single", knowledge_point="sample-topic", verification="verified", answer="C"))
        db.flush()
        revisions.revise_grade(db, user=USER, attempt_id=wrong["attemptId"], corrected_version_id="fixed",
                               expected_revision=1, reason="synthetic key correction")


def test_correction_restores_limit_even_if_pinning_did_not_change_due(student):
    client, engine = student
    old = fourth_answer(client)
    wrong = answer(client, "disputed")
    assert current(client)["due"] == "2026-12-30"
    set_exam(client)
    assert current(client)["due"] == "2026-12-30" and not current(client)["examCheck"]
    Clock.day += 2 * DAY
    correct_disputed_answer(engine, wrong)
    row = current(client)
    assert row["originalDue"] == old["due"] == "2027-01-28"
    assert row["due"] == "2027-01-03" and row["examCheck"] and row["streak"] == 4


def test_eve_new_error_due_today_but_no_same_day_loop(student):
    client, engine = student
    set_exam(client, TODAY + DAY)
    with Session(engine) as db:
        assert db.get(PlanExam, (USER, COURSE)).exam_date == TODAY + DAY
    key = answer(client, "wrong")["reviewTaskId"]
    row, = client.get(LIST + "&dueOnly=true").json()
    assert row["due"] == TODAY.isoformat() and row["examCheck"]
    action = f"/api/reviews/{key}/actions"
    assert client.post(action, json={"action": "postpone"}).status_code == 422
    assert client.post(action, json={"action": "complete"}).json()["reviewedOnly"]
    assert not client.get(LIST + "&dueOnly=true").json()
    assert current(client)["due"] == (TODAY + 2 * DAY).isoformat()
    assert not client.get(LIST + "&weekStart=2026-12-28").json()
    assert current(client)["streak"] == 0


def test_four_correct_exam_check_yields_to_weak_content(student):
    client, _ = student
    check = fourth_answer(client, pin_before_last=True)
    payload = dict(
        weekStart=(TODAY - DAY).isoformat(), policyVersion="adaptive-v1",
        goal=dict(examDate=EXAM.isoformat(), scope=["B"],
                  availability=[dict(weekday=1, start="18:00", end="18:30")]),
        reviewDemands=[dict(taskId=check["taskId"], topic="A", dueDate=check["due"], estimatedMinutes=30)],
        contentItems=[dict(topic="B", kind="weak", estimatedMinutes=30)],
    )
    response = client.post(f"/api/courses/{COURSE}/plan-drafts", json=payload)
    assert response.status_code == 201, response.text
    result = response.json()
    assert [t["topic"] for t in result["tasks"]] == ["B"]
    assert [t["topic"] for t in result["uncovered"]] == ["A"]
    assert current(client)["taskId"] == check["taskId"]
