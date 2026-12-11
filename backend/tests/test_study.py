from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.db import Base, database
from app.main import app
from app.models import Attempt, Event, Grade, Mistake, Receipt, ReviewTask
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
    assert postponed["originalDue"] == postponed["due"]
    correct = client.post(endpoint, json=submission(questionVersionId="sample-v2",
                          submissionId="correct", answer="B")).json()
    completed = client.post(path, json={"action": "complete", "attemptId": correct["attemptId"]}).json()
    assert completed["status"] == "completed"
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
    from app.review.facts import weekly_facts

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
