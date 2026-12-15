from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.db import Base, database
from app.main import app
from app.models import Attempt, Course, Event, Grade, Mistake, Practice, PracticeItem, QuestionVersion, Receipt, ReviewTask
from app.practice.revisions import revise_grade
from app.review.facts import weekly_facts
from app.seed import issue_session, seed


@pytest.fixture
def study(tmp_path):
    engine = create_engine("sqlite:///" + str(tmp_path / "study.db"))
    Base.metadata.create_all(engine)
    with Session(engine) as db, db.begin():
        seed(db)
        seed(db)
        tokens = [issue_session(db, user) for user in ("demo-a", "demo-b")]

    def use_test_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[database] = use_test_db
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client, engine, tokens
    finally:
        app.dependency_overrides.pop(database)
        engine.dispose()


def test_private_courses_and_files(study):
    client, _, tokens = study
    assert client.get("/api/courses").status_code == 401
    for owner, other, token in (("demo-a", "demo-b", tokens[0]), ("demo-b", "demo-a", tokens[1])):
        client.cookies.set("session", token)
        assert client.get(f"/api/courses/{owner}-course").status_code == 200
        assert client.get(f"/api/courses/{other}-course").status_code == 404
        assert client.get(f"/api/courses/{owner}-course/materials/{owner}-file/file").status_code == 200
        assert client.get(f"/api/courses/{other}-course/materials/{other}-file/file").status_code == 404
        assert client.get(f"/api/courses/sample-course/materials/{owner}-file/file").status_code == 404


def submission(**changes):
    return {"courseId": "sample-course", "practiceId": "demo-a-practice",
            "questionVersionId": "sample-v1", "submissionId": "first", "answer": "wrong", **changes}


def test_retry_redo_and_review(study):
    client, _, tokens = study
    client.cookies.set("session", tokens[0])
    endpoint = "/api/practice/submissions"
    first = client.post(endpoint, json=submission())
    assert first.status_code == 200, first.text
    receipt = first.json()
    assert client.post(endpoint, json=submission()).json() == receipt
    assert client.post(endpoint, json=submission(answer="A")).status_code == 409
    redo = client.post(endpoint, json=submission(submissionId="redo", redoOf=receipt["attemptId"])).json()
    assert redo["attemptId"] != receipt["attemptId"]
    assert redo["reviewTaskId"] == receipt["reviewTaskId"]
    path = f"/api/reviews/{receipt['reviewTaskId']}/actions"
    postponed = client.post(path, json={"action": "postpone"}).json()
    assert date.fromisoformat(postponed["due"]) - date.fromisoformat(postponed["originalDue"]) == timedelta(days=1)
    assert client.post(path, json={"action": "postpone", "due": postponed["due"]}).json() == postponed
    assert client.post(path, json={"action": "postpone", "due": postponed["originalDue"]}).status_code == 422
    correct = client.post(endpoint, json=submission(questionVersionId="sample-v2",
                          submissionId="correct", answer="B")).json()
    completed = client.post(path, json={"action": "complete", "attemptId": correct["attemptId"]}).json()
    assert completed["status"] == "completed"
    assert completed["reviewedOnly"] is False
    assert client.post(path, json={"action": "complete", "attemptId": correct["attemptId"]}).json() == completed
    tasks = client.get("/api/reviews", params={"courseId": "sample-course"}).json()
    assert len(tasks) == 2 and tasks[1]["streak"] == 1
    ignored = client.post(f"/api/reviews/{tasks[1]['taskId']}/actions", json={"action": "ignore"}).json()
    assert ignored["status"] == "ignored"


def test_submission_rolls_back_on_late_flush_failure(study, monkeypatch):
    client, engine, tokens = study
    client.cookies.set("session", tokens[0])

    def fail_commit(db):
        db.flush()
        raise RuntimeError("Injected failure before commit")

    monkeypatch.setattr(Session, "commit", fail_commit)
    assert client.post("/api/practice/submissions", json=submission()).status_code == 500
    with Session(engine) as db:
        for entity in (Attempt, Grade, Mistake, ReviewTask, Receipt, Event):
            assert db.scalar(select(func.count()).select_from(entity)) == 0


def test_weekly_facts_keep_original_due_across_weeks(study, monkeypatch):
    from app.practice import api as practice_api
    from app.review import api as review_api

    class Clock(datetime):
        instant = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)

        @classmethod
        def now(cls, zone):
            return cls.instant.astimezone(zone)

    monkeypatch.setattr(practice_api, "datetime", Clock)
    monkeypatch.setattr(review_api, "datetime", Clock)
    client, engine, tokens = study
    client.cookies.set("session", tokens[0])
    receipt = client.post("/api/practice/submissions", json=submission()).json()
    path = f"/api/reviews/{receipt['reviewTaskId']}/actions"
    first_week = date(2026, 12, 7)
    second_week = first_week + timedelta(days=7)
    assert client.post(path, json={"action": "postpone", "due": "2026-12-18"}).status_code == 200
    Clock.instant += timedelta(days=5)
    assert client.post(path, json={"action": "complete"}).status_code == 200

    with Session(engine) as db:
        first = weekly_facts(db, "demo-a", "sample-course", first_week)
        second = weekly_facts(db, "demo-a", "sample-course", second_week)
        assert first["attempts"][0]["attemptId"] == receipt["attemptId"]
        original = next(row for row in first["reviews"] if row["taskId"] == receipt["reviewTaskId"])
        assert original == {"taskId": receipt["reviewTaskId"], "originalDue": "2026-12-13",
                            "completedByWeekEnd": False}
        assert all(row["taskId"] != original["taskId"] for row in second["reviews"])
        other = weekly_facts(db, "demo-b", "sample-course", second_week)
        assert other["attempts"] == other["reviews"] == []


def test_fill_partial_score_schedules_review_and_replays_receipt(study):
    client, engine, tokens = study
    with Session(engine) as db, db.begin():
        db.add(QuestionVersion(id="fill-v1", course_id="sample-course", knowledge_point="fill-topic",
                               kind="fill", verification="teamVerified",
                               answer=[{"accepted": ["1/2", "0.5"], "value": "0.5", "tolerance": "0.02"}, "8"]))
        db.flush()
        db.add(PracticeItem(practice_id="demo-a-practice", question_id="fill-v1"))
    client.cookies.set("session", tokens[0])
    endpoint = "/api/practice/submissions"
    body = submission(questionVersionId="fill-v1", answer=["0.52", "9"])
    receipt = client.post(endpoint, json=body).json()
    assert (receipt["category"], receipt["score"], receipt["maximum"]) == ("verified", 0.5, 1)
    assert receipt["reviewTaskId"]
    assert client.post(endpoint, json=body).json() == receipt
    assert client.post(endpoint, json={**body, "submissionId": "bad-shape", "answer": ["0.52"]}).status_code == 422
    with Session(engine) as db:
        grade = db.get(Grade, (receipt["attemptId"], 1))
        assert (grade.score, grade.maximum) == (1, 2)


def test_retry_requires_current_course_access(study):
    client, engine, tokens = study
    with Session(engine) as db, db.begin():
        db.add(Practice(id="personal-practice", course_id="demo-a-course", user_id="demo-a"))
        db.add(QuestionVersion(id="personal-v1", course_id="demo-a-course", knowledge_point="private",
                               kind="single", verification="verified", answer="A"))
        db.flush()
        db.add(PracticeItem(practice_id="personal-practice", question_id="personal-v1"))
    client.cookies.set("session", tokens[0])
    body = submission(courseId="demo-a-course", practiceId="personal-practice", questionVersionId="personal-v1")
    endpoint = "/api/practice/submissions"
    assert client.post(endpoint, json=body).status_code == 200
    with Session(engine) as db, db.begin():
        db.get(Course, "demo-a-course").archived = True
    assert client.post(endpoint, json=body).status_code == 404


def test_old_correct_attempt_only_completes_review_without_advancing_streak(study):
    client, _, tokens = study
    client.cookies.set("session", tokens[0])
    endpoint = "/api/practice/submissions"
    correct = client.post(endpoint, json=submission(questionVersionId="sample-v2", answer="B")).json()
    wrong = client.post(endpoint, json=submission(submissionId="wrong")).json()
    result = client.post(f"/api/reviews/{wrong['reviewTaskId']}/actions",
                         json={"action": "complete", "attemptId": correct["attemptId"]}).json()
    assert result["status"] == "completed"
    assert result["reviewedOnly"] is True
    tasks = client.get("/api/reviews", params={"courseId": "sample-course"}).json()
    assert len(tasks) == 2
    assert all(task["streak"] == 0 for task in tasks)


def test_grade_correction_preserves_receipt_and_prior_weekly_facts(study, monkeypatch):
    from app.practice import api as practice_api

    class Clock(datetime):
        @classmethod
        def now(cls, zone):
            return datetime(2026, 12, 8, 10, tzinfo=timezone.utc).astimezone(zone)

    monkeypatch.setattr(practice_api, "datetime", Clock)
    client, engine, tokens = study
    client.cookies.set("session", tokens[0])
    endpoint = "/api/practice/submissions"
    body = submission(answer="B")
    receipt = client.post(endpoint, json=body).json()
    week = date(2026, 12, 7)
    with Session(engine) as db, db.begin():
        old_facts = weekly_facts(db, "demo-a", "sample-course", week)
        db.add(QuestionVersion(id="sample-v1-corrected", root_version_id="sample-v1",
                               course_id="sample-course", knowledge_point="sample-topic",
                               kind="single", verification="teamVerified", answer="B"))
        db.flush()
        correction = {"attempt_id": receipt["attemptId"], "corrected_version_id": "sample-v1-corrected",
                      "expected_revision": 1, "reason": "Answer key corrected"}
        with pytest.raises(ValueError, match="Attempt not found"):
            revise_grade(db, user="demo-b", **correction)
        assert revise_grade(db, user="demo-a", **correction).revision == 2
        with pytest.raises(ValueError, match="Grade revision has changed"):
            revise_grade(db, user="demo-a", **correction)

    with Session(engine) as db:
        latest = weekly_facts(db, "demo-a", "sample-course", week)
        assert latest["dataRevision"] > old_facts["dataRevision"]
        assert old_facts["attempts"][0]["score"] == 0
        assert len(old_facts["reviews"]) == 1
        assert latest["attempts"][0]["score"] == 1
        assert latest["attempts"][0]["revision"] == 2
        assert latest["attempts"][0]["questionVersionId"] == "sample-v1"
        assert latest["reviews"] == []
        assert weekly_facts(db, "demo-a", "sample-course", week, data_revision=old_facts["dataRevision"]) == old_facts
    assert client.post(endpoint, json=body).json() == receipt
    assert client.get("/api/reviews", params={"courseId": "sample-course"}).json() == []
