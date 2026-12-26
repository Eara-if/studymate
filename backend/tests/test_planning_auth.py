"""SM-04 补充：计划接口的登录要求与课程归属校验。"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base, database
from app.main import app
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

    app.dependency_overrides[database] = use_test_db
    try:
        yield TestClient(app), tokens, engine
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


def test_shared_course_draft_is_private(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    created = client.post("/api/courses/sample-course/plan-drafts", json=payload())
    assert created.status_code == 201
    draft_id = created.json()["draftId"]

    client.cookies.set("session", tokens["demo-b"])
    assert client.get("/api/courses/sample-course/active-plan").status_code == 200
    assert client.get(f"/api/plan-drafts/{draft_id}").status_code == 404


def test_unknown_draft_is_404_for_owner(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    assert client.get("/api/plan-drafts/does-not-exist").status_code == 404

def test_public_report_to_personal_plan(env):
    client, tokens, _ = env
    root = "/api/courses/sample-course"
    client.cookies.set("session", tokens["demo-a"])
    snap = client.get("/api/reports/weekly?courseId=sample-course").json()
    path = "/api/reports/weekly/" + snap["aggregateId"]
    for minutes in (-1, 0, 15, 29, 30, 2401, 4201, 6721, 10080, 10081):
        ok = 30 <= minutes <= 10080
        preview = client.get(path + "/plan-suggestion", params={"weeklyBudgetMinutes": minutes})
        assert preview.status_code == (200 if 0 <= minutes <= 10080 else 422)
        body = payload()
        week = date.fromisoformat(snap["weekStart"]) + timedelta(days=7)
        body["weekStart"] = week.isoformat()
        goal = body["goal"]
        goal["examDate"] = (week + timedelta(weeks=3)).isoformat()
        goal.pop("weeklyBudgetHours")
        goal["weeklyBudgetMinutes"] = minutes
        goal["availability"] = [dict(weekday=i, start="00:00", end="24:00") for i in range(7)]
        response = client.post(path + "/plan-draft", json=body)
        assert response.status_code == (201 if ok else 422), response.text
        if ok:
            assert preview.json()["limitMinutes"] == minutes // 5
            draft = response.json()
            assert draft["capacityMinutes"] == minutes
            assert bool(draft["warnings"]) == (minutes > 2400)
    assert not client.get(root + "/active-plan").json()["hasActivePlan"]
    draft_url = "/api/plan-drafts/" + draft["draftId"]
    headers = {"If-Match": "1"}
    request = {"expectedVersion": None, "submissionId": "same-id"}
    assert client.post(draft_url + "/confirm", json=request, headers=headers).status_code == 201
    active = client.get(root + "/active-plan").json()
    assert active["hasActivePlan"]
    client.cookies.set("session", tokens["demo-b"])
    assert client.get(path).status_code == 404
    assert not client.get(root + "/active-plan").json()["hasActivePlan"]
    assert client.get(draft_url).status_code == 404
    assert client.patch(draft_url, json={}, headers=headers).status_code == 404
    assert client.post(draft_url + "/confirm", json=request, headers=headers).status_code == 404
    assert client.post(draft_url + "/reject", headers=headers).status_code == 404
    other = client.post(root + "/plan-drafts", json=payload()).json()
    assert client.post("/api/plan-drafts/" + other["draftId"] + "/confirm",
                       json=request, headers=headers).status_code == 201
    assert client.get(root + "/active-plan").json()["planVersionId"] != active["planVersionId"]
    client.cookies.set("session", tokens["demo-a"])
    assert client.get(root + "/active-plan").json() == active


def test_cross_course_warning_only_for_owner(env):
    c, tokens, _ = env
    c.cookies.set("session", tokens["demo-a"])
    body = payload()
    body["goal"]["weeklyBudgetHours"] = 100
    d = c.post("/api/courses/sample-course/plan-drafts", json=body).json()
    c.post("/api/plan-drafts/" + d["draftId"] + "/confirm", headers={"If-Match":"1"},
           json={"submissionId":"cross","expectedVersion":None}).raise_for_status()
    data = c.post("/api/courses/demo-a-course/plan-drafts", json=body).json()
    assert "跨课程" in str(data["warnings"]) and "重叠" in str(data["warnings"])
    c.cookies.set("session", tokens["demo-b"])
    assert "重叠" not in str(c.post("/api/courses/demo-b-course/plan-drafts", json=body).json()["warnings"])

def test_minute_budget_compatibility(env):
    c, tokens, _ = env
    c.cookies.set("session", tokens["demo-a"])
    url = "/api/courses/sample-course/plan-drafts"
    body = payload()
    goal = body["goal"]
    for hours in (0.5, 40, 70, 112, 168):
        goal["weeklyBudgetHours"] = hours
        response = c.post(url, json=body)
        assert response.status_code == 201 and response.json()["weeklyBudgetMinutes"] == hours * 60
    goal["weeklyBudgetMinutes"] = 30
    assert c.post(url, json=body).status_code == 422
    del goal["weeklyBudgetHours"]
    goal["availability"] = [{"weekday":0,"start":"09:01","end":"10:00"}]
    response = c.post(url, json=body)
    assert response.json()["tasks"][0]["start"] == "09:15"
    goal["availability"][0]["end"] = "24:01"
    assert c.post(url, json=body).status_code == 422
