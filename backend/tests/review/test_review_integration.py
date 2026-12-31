"""Regression cases for grading revisions, review eligibility and atomic retry."""
from datetime import date, timedelta
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Attempt, Event, Grade, Mistake, PracticeItem, QuestionVersion, ReviewTask
from app.practice.revisions import revise_grade
from tests.study.test_study import study, submission

PREVIEW = "/api/practice/preview?courseId=sample-course"
SUBMIT = "/api/practice/submissions"


@pytest.fixture
def session(study):
    client, engine, tokens = study
    client.cookies.set("session", tokens[0])
    return client, engine


def submit(client, name, question="sample-v1", answer="B", **kwargs):
    body = submission(submissionId=name, questionVersionId=question, answer=answer, **kwargs)
    response = client.post(SUBMIT, json=body)
    assert response.status_code == 200, response.text
    return response.json()


def active(client):
    rows = client.get("/api/reviews?courseId=sample-course").json()
    current, = [t for t in rows if t["status"] == "open"]
    return current


def correct(db, receipt, version):
    return revise_grade(db, user="demo-a", attempt_id=receipt["attemptId"],
                        corrected_version_id=version, expected_revision=1, reason="Answer key corrected")


def test_latest_effective_mistake_overrides_earlier_success(session):
    client, _ = session
    first = submit(client, "wrong")
    earlier = submit(client, "correct", "sample-v2")
    later = submit(client, "later", "sample-v2", "A")
    assert first["reviewTaskId"] == later["reviewTaskId"]
    expected_due = active(client)["due"]
    response = client.post(f"/api/reviews/{first['reviewTaskId']}/actions",
                           json={"action": "complete", "attemptId": earlier["attemptId"]})
    assert response.json()["reviewedOnly"] is True
    current = active(client)
    assert (current["streak"], current["due"]) == (0, expected_due)


def test_different_question_same_topic_is_rejected(session):
    client, engine = session
    first = submit(client, "wrong")
    with Session(engine) as db, db.begin():
        with pytest.raises(ValueError, match="same question"):
            correct(db, first, "sample-v2")
        assert db.scalar(select(func.count()).select_from(Grade)) == 1
        assert db.get(Mistake, first["attemptId"])


@pytest.mark.parametrize("postpone,other_error", [(False, False), (True, False), (True, True)])
def test_correcting_merged_mistake_replays_effective_history(session, postpone, other_error):
    client, engine = session
    first = submit(client, "wrong")
    submit(client, "correct", "sample-v2", reviewTaskId=first["reviewTaskId"])
    before = active(client)
    assert before["streak"] == 1
    if postpone:
        path = f"/api/reviews/{before['taskId']}/actions"
        before = client.post(path, json={"action": "postpone"}).json()
    with Session(engine) as db, db.begin():
        for key, answer, root in (("third", "A", None), ("third-fixed", "B", "third")):
            db.add(QuestionVersion(id=key, root_version_id=root, course_id="sample-course",
                                   knowledge_point="sample-topic", kind="single", verification="teamVerified",
                                   answer=answer, prompt={"topic": "sample-topic", "stem": "1+1=?"}))
        db.flush()
        db.add(PracticeItem(practice_id="demo-a-practice", question_id="third"))
    disputed = submit(client, "disputed", "third")
    reset = active(client)
    assert reset["streak"] == 0 and reset["due"] < before["due"]
    if other_error:
        submit(client, "other")
    with Session(engine) as db, db.begin():
        correct(db, disputed, "third-fixed")
    assert active(client) == (reset if other_error else before)
    assert submit(client, "disputed", "third") == disputed


def test_review_preview_and_atomic_retry(session):
    client, engine = session
    first = submit(client, "wrong")
    task = first["reviewTaskId"]
    question, = client.get(PREVIEW + "&reviewTaskId=" + task).json()["questions"]
    assert question["questionVersionId"] == "sample-v2" and "answer" not in question
    due = date.fromisoformat(active(client)["due"])
    receipt = submit(client, "review", "sample-v2", reviewTaskId=task)
    assert receipt["nextReview"]["streak"] == 1
    assert date.fromisoformat(receipt["nextReview"]["due"]) == due + timedelta(days=2)
    assert submit(client, "review", "sample-v2", reviewTaskId=task) == receipt
    assert active(client)["taskId"] == receipt["nextReview"]["taskId"]
    assert client.get(PREVIEW + "&reviewTaskId=" + active(client)["taskId"]).json()["questions"] == []
    assert client.post(SUBMIT, json=submission(submissionId="review", answer="A")).status_code == 409
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Attempt)) == 2
        assert db.scalar(select(func.count()).select_from(ReviewTask)) == 2
        assert db.scalar(select(func.count()).select_from(Event).where(Event.kind == "reviewComplete")) == 1


def test_reject_repeated_unrelated_and_other_user_review(study):
    client, _, tokens = study
    client.cookies.set("session", tokens[0])
    task = submit(client, "wrong")["reviewTaskId"]
    for question in ("sample-v1", "sample-v3", "sample-v14"):
        body = submission(questionVersionId=question, reviewTaskId=task, answer="A")
        assert client.post(SUBMIT, json=body).status_code == 409
    assert active(client)["taskId"] == task
    client.cookies.set("session", tokens[1])
    assert client.get(PREVIEW + "&reviewTaskId=" + task).status_code == 404
    body = submission(practiceId="demo-b-practice", questionVersionId="sample-v2", reviewTaskId=task, answer="B")
    assert client.post(SUBMIT, json=body).status_code == 404


def test_failed_review_rolls_back_and_wrong_review_resets(session, monkeypatch):
    client, engine = session
    task = submit(client, "wrong")["reviewTaskId"]
    with monkeypatch.context() as patch:
        def fail(db):
            db.flush()
            raise RuntimeError("Simulated commit failure")
        patch.setattr(Session, "commit", fail)
        body = submission(questionVersionId="sample-v2", reviewTaskId=task, answer="A")
        assert client.post(SUBMIT, json=body).status_code == 500
    assert active(client)["taskId"] == task
    wrong = submit(client, "first", "sample-v2", "A", reviewTaskId=task)
    assert wrong["score"] == 0 and active(client)["streak"] == 0
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Attempt)) == 2


def test_multi_blank_partial_score_and_skip(session):
    client, _ = session
    q, = [q for q in client.get(PREVIEW).json()["questions"] if q["blankCount"] == 2]
    assert "answer" not in q
    key = q["questionVersionId"]
    assert submit(client, "partial", key, [" 3 ", ""])["score"] == 0.5
    assert submit(client, "skipped", key, None, skipped=True)["category"] == "skipped"
    assert submit(client, "full", key, ["3", "5"])["score"] == 1
