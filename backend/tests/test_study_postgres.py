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
from app.models import Attempt, ReviewTask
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

        def submit(identifier):
            with TestClient(app, cookies={"session": token}) as client:
                response = client.post("/api/practice/submissions", json={
                    "courseId": "sample-course", "practiceId": "demo-a-practice",
                    "questionVersionId": "sample-v1", "submissionId": identifier, "answer": "wrong",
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
    finally:
        app.dependency_overrides.pop(database, None)
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        engine.dispose()
