"""SM-04 补充：计划接口的登录要求与课程归属校验。"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base, database
from app.main import app
from app.planning.store import PlanStore, get_store
from app.seed import issue_session, seed

WEEK_START = date(2026, 1, 5)


@pytest.fixture()
def env(tmp_path):
    engine = create_engine("sqlite:///" + str(tmp_path / "planning-auth.db"))
    Base.metadata.create_all(engine)
    with Session(engine) as db, db.begin():
        seed(db)
        tokens = {user: issue_session(db, user) for user in ("demo-a", "demo-b")}

    def use_test_db():
        with Session(engine) as db:
            yield db

    store = PlanStore()
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[database] = use_test_db
    try:
        yield TestClient(app), tokens, store
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def payload() -> dict:
    return {
        "weekStart": WEEK_START.isoformat(),
        "goal": {
            "examDate": (WEEK_START + timedelta(days=30)).isoformat(),
            "scope": ["函数与极限"],
            "weeklyBudgetHours": 3,
            "availability": [
                {"weekday": 1, "start": "19:00", "end": "21:00"},
            ],
        },
        "reviewDemands": [],
        "contentItems": [{"topic": "夹逼定理", "kind": "weak", "estimatedMinutes": 30}],
    }


def test_all_planning_endpoints_require_session(env):
    client, _, _ = env
    for method, path in [
        ("post", "/api/courses/sample-course/plan-drafts"),
        ("get", "/api/plan-drafts/unknown"),
        ("patch", "/api/plan-drafts/unknown"),
        ("post", "/api/plan-drafts/unknown/confirm"),
        ("post", "/api/plan-drafts/unknown/reject"),
        ("get", "/api/courses/sample-course/active-plan"),
    ]:
        response = getattr(client, method)(path)
        assert response.status_code == 401, (method, path, response.status_code)


def test_other_users_private_course_is_not_found(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    created = client.post("/api/courses/demo-a-course/plan-drafts", json=payload())
    assert created.status_code == 201
    draft_id = created.json()["draftId"]

    client.cookies.set("session", tokens["demo-b"])
    assert client.get(f"/api/plan-drafts/{draft_id}").status_code == 404
    assert client.get("/api/courses/demo-a-course/active-plan").status_code == 404
    assert client.post("/api/courses/demo-a-course/plan-drafts", json=payload()).status_code == 404
    assert client.get(f"/api/plan-drafts/{draft_id}").status_code == 404


def test_shared_course_draft_is_readable_by_members(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    created = client.post("/api/courses/sample-course/plan-drafts", json=payload())
    assert created.status_code == 201
    draft_id = created.json()["draftId"]

    client.cookies.set("session", tokens["demo-b"])
    # 公共课程两人都能用，草案跟着课程走，不按人切分
    assert client.get("/api/courses/sample-course/active-plan").status_code == 200
    assert client.get(f"/api/plan-drafts/{draft_id}").status_code == 200


def test_unknown_draft_is_404_for_owner(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    assert client.get("/api/plan-drafts/does-not-exist").status_code == 404
