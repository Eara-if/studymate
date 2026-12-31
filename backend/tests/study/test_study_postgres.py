import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db import Base, database
from app.main import app
from app.models import Attempt, Event, ReviewTask
from app.seed import issue_session, seed


def test_concurrent_submissions_share_one_open_review():
    url = os.getenv("STUDYMATE_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("Requires STUDYMATE_TEST_POSTGRES_URL")
    engine = create_engine(url)
    schema = "study_test_" + uuid4().hex
    scoped = engine.execution_options(schema_translate_map={None: schema})
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))

    def use_test_db():
        with Session(scoped) as db:
            yield db

    try:
        Base.metadata.create_all(scoped)
        with Session(scoped) as db, db.begin():
            seed(db)
            token = issue_session(db, "demo-a")
        app.dependency_overrides[database] = use_test_db

        def submit(identifier, question="sample-v1", answer="wrong", **extra):
            with TestClient(app, cookies={"session": token}) as client:
                response = client.post("/api/practice/submissions", json={
                    "courseId": "sample-course", "practiceId": "demo-a-practice",
                    "questionVersionId": question, "submissionId": identifier, "answer": answer, **extra,
                })
                assert response.status_code == 200, response.text
                return response.json()

        with ThreadPoolExecutor(max_workers=4) as pool:
            first, retry, second = pool.map(submit, ("first", "first", "second"))
        assert first == retry
        assert first["attemptId"] != second["attemptId"]
        assert first["reviewTaskId"] == second["reviewTaskId"]
        with Session(scoped) as db:
            assert db.scalar(select(func.count()).select_from(ReviewTask)) == 1
            assert db.scalar(select(func.count()).select_from(Attempt)) == 2

        correct = submit("correct", "sample-v2", "B")
        path = f"/api/reviews/{first['reviewTaskId']}/actions"
        with TestClient(app, cookies={"session": token}) as client:
            action = {"action": "complete", "attemptId": correct["attemptId"]}
            completed = client.post(path, json=action)
            assert completed.status_code == 200, completed.text
            assert completed.json()["reviewedOnly"] is False
            assert client.post(path, json=action).json() == completed.json()
        with Session(scoped) as db:
            tasks = db.scalars(select(ReviewTask).where(ReviewTask.status == "open")).all()
            assert len(tasks) == 1 and tasks[0].streak == 1
        # Two retries for the same independent review must commit exactly one completion.
        wrong = submit("new-topic", "sample-v3")
        def review(identifier):
            return submit(identifier, "sample-v5", ["A", "C"], reviewTaskId=wrong["reviewTaskId"])

        with ThreadPoolExecutor(max_workers=2) as pool:
            one, two = pool.map(review, ("challenge", "challenge"))
        assert one == two and one["nextReview"]["streak"] == 1
        with Session(scoped) as db:
            assert db.scalar(select(func.count()).select_from(Attempt)) == 5
            assert db.scalar(select(func.count()).select_from(ReviewTask)) == 4
        short = submit("short", "sample-v14", "sample answer")

        def assess(_):
            with TestClient(app, cookies={"session": token}) as client:
                response = client.put(f"/api/practice/attempts/{short['attemptId']}/assessment",
                                      json={"revision": 0, "value": "需要复习"})
                assert response.status_code == 200, response.text
                return response.json()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first_save, retry_save = pool.map(assess, range(2))
        assert first_save == retry_save
        assert first_save["reviewTaskId"] == one["nextReview"]["taskId"]
        with Session(scoped) as db:
            assert db.scalar(select(func.count()).select_from(Event).where(Event.kind == "shortAssessed")) == 1
            assert db.get(ReviewTask, first_save["reviewTaskId"]).streak == 1
        with TestClient(app, cookies={"session":token}) as client:
            draft = client.post("/api/courses/sample-course/plan-drafts", json={
                "weekStart":"2026-12-14", "goal":{"examDate":"2027-01-16", "scope":["test"],
                "weeklyBudgetMinutes":2401}}).json()

        def confirm(_):
            with TestClient(app, cookies={"session":token}) as client:
                response = client.post("/api/plan-drafts/" + draft["draftId"] + "/confirm",
                    json={"expectedVersion":None, "submissionId":"same-confirm"}, headers={"If-Match":"1"})
                assert response.status_code == 201, response.text
                return response.json()

        with ThreadPoolExecutor(max_workers=2) as pool:
            result, retry = pool.map(confirm, range(2))
        assert result["planVersionId"] == retry["planVersionId"]
        assert result["replay"] != retry["replay"]
    finally:
        app.dependency_overrides.pop(database, None)
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        engine.dispose()
