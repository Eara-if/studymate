"""R03. From backend, set STUDYMATE_TEST_POSTGRES_URL to a disposable
postgresql+psycopg://USER:PASSWORD@127.0.0.1:PORT/p04_* database, then run
python -m experiments.p04.concurrency --out r03.json. Never use the app database.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import os
from pathlib import Path
import platform
import re
import subprocess
from threading import Barrier, Lock
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema


def run():
    url = make_url(os.environ["STUDYMATE_TEST_POSTGRES_URL"])
    if (url.drivername != "postgresql+psycopg" or url.host != "127.0.0.1"
            or not url.port or url.query or not re.fullmatch(r"p04_[a-z0-9_]+", url.database or "")):
        raise ValueError("Requires a disposable p04_* database on 127.0.0.1 with an explicit port")
    os.environ["DATABASE_URL"] = "sqlite://"
    os.environ["STUDYMATE_AI_EMBEDDED_WORKER"] = "0"
    from app.db import Base, database
    from app.main import app
    from app.models import Attempt, Event, Grade, Mistake, Receipt, ReviewTask
    from app.seed import issue_session, seed

    engine = create_engine(url, connect_args={"hostaddr": "127.0.0.1", "connect_timeout": 5})
    schema = "r03_" + uuid4().hex
    scoped = engine.execution_options(schema_translate_map={None: schema})
    barrier = Barrier(3, timeout=15)
    sessions, lock = set(), Lock()

    def concurrent_session():
        # Open three independent transactions before any submission can acquire the user lock.
        with Session(scoped) as db:
            pid = db.scalar(select(func.pg_backend_pid()))
            with lock:
                sessions.add(pid)
            barrier.wait()
            yield db

    def counts():
        with Session(scoped) as db:
            tables = (Attempt, Grade, Mistake, Receipt, Event, ReviewTask)
            values = {t.__tablename__: db.scalar(select(func.count()).select_from(t)) for t in tables}
            values["open"] = db.scalar(select(func.count()).select_from(ReviewTask)
                                       .where(ReviewTask.status == "open"))
            return values

    def submit(body):
        with TestClient(app, cookies={"session": token}) as client:
            response = client.post("/api/practice/submissions", json=body)
            return {"http": response.status_code, "receipt": response.json()}

    with engine.begin() as conn:
        version = conn.scalar(select(func.current_setting("server_version")))
        conn.execute(CreateSchema(schema))
    try:
        Base.metadata.create_all(scoped)
        with Session(scoped) as db, db.begin():
            seed(db)
            token = issue_session(db, "demo-a")
        app.dependency_overrides[database] = concurrent_session
        common = {"courseId": "sample-course", "practiceId": "demo-a-practice"}
        left = dict(common, submissionId="r03-a", questionVersionId="sample-v1", answer="B")
        right = dict(common, submissionId="r03-b", questionVersionId="sample-v2", answer="A")
        requests = [left, right, left]
        before = counts()
        with ThreadPoolExecutor(max_workers=3) as pool:
            responses = list(pool.map(submit, requests))
        after = counts()
        with Session(scoped) as db:
            rows = db.execute(select(Mistake.attempt_id, Mistake.review_id, Grade.revision, Grade.score)
                              .join(Grade, Grade.attempt_id == Mistake.attempt_id))
            links = [dict(row) for row in rows.mappings()]
            tasks = [dict(row) for row in db.execute(select(
                ReviewTask.id, ReviewTask.knowledge_point, ReviewTask.status, ReviewTask.streak)).mappings()]
            stored = dict(db.execute(select(Receipt.submission_id, Receipt.result)).all())
            kinds = list(db.scalars(select(Event.kind)))
        a, b, retry = [r["receipt"] for r in responses]
        checks = {
            "threeIndependentSessions": len(sessions) == 3,
            "http200": all(r["http"] == 200 for r in responses),
            "retryEqualsFirst": a == retry,
            "storedReceiptsMatch": stored == {"r03-a": a, "r03-b": b},
            "twoAttempts": a["attemptId"] != b["attemptId"],
            "oneTaskForBoth": a["reviewTaskId"] == b["reviewTaskId"] == tasks[0]["id"]
                              and tasks[0]["knowledge_point"] == "sample-topic",
            "twoWrongGrades": {r["attempt_id"] for r in links} == {a["attemptId"], b["attemptId"]}
                              and all(r["review_id"] == tasks[0]["id"] and r["revision"] == 1
                                      and r["score"] == 0 for r in links),
            "twoEvents": kinds == ["attemptGraded", "attemptGraded"],
            "counts": not any(before.values()) and after == {
                "attempts": 2, "grades": 2, "mistakes": 2, "receipts": 2,
                "learning_events": 2, "review_tasks": 1, "open": 1},
        }
    finally:
        app.dependency_overrides.pop(database, None)
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        engine.dispose()
    return {
        "case": "R03", "time": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
        "commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "postgresql": version, "python": platform.python_version(),
        "environment": "loopback / disposable schema / create_all + seed / FastAPI TestClient",
        "before": before, "requests": requests, "responsesInRequestOrder": responses,
        "after": after, "links": links, "tasks": tasks, "events": kinds,
        "checks": checks, "schemaDropped": True, "passed": all(checks.values()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    output = parser.parse_args().out
    report = run()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    raise SystemExit(0 if report["passed"] else 1)
