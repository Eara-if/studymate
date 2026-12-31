"""SM-04 补充：异常时间输入、多课程冲突边界、拒绝后重新生成与复习/周报联动。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base, database
from app.main import app
from app.models import Course, ReviewTask
from app.seed import issue_session, seed

SHANGHAI = ZoneInfo("Asia/Shanghai")
TODAY = datetime.now(SHANGHAI).date()
WEEK_START = TODAY - timedelta(days=TODAY.weekday())


@pytest.fixture()
def env(tmp_path):
    engine = create_engine("sqlite:///" + str(tmp_path / "planning-sm04.db"))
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


def payload(**goal_overrides) -> dict:
    goal = {
        "examDate": (WEEK_START + timedelta(days=30)).isoformat(),
        "scope": ["函数与极限"],
        "weeklyBudgetHours": 3,
        "availability": [{"weekday": 1, "start": "19:00", "end": "21:00"}],
    }
    goal.update(goal_overrides)
    return {
        "weekStart": WEEK_START.isoformat(),
        "goal": goal,
        "reviewDemands": [],
        "contentItems": [{"topic": "夹逼定理", "kind": "weak", "estimatedMinutes": 30}],
    }


def confirm(client, draft: dict) -> dict:
    response = client.post(
        f"/api/plan-drafts/{draft['draftId']}/confirm",
        headers={"If-Match": str(draft["draftRevision"])},
        json={"submissionId": f"sub-{draft['draftId']}", "expectedVersion": None},
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.parametrize(
    "window",
    [
        {"weekday": 0, "start": "9:00", "end": "10:00"},
        {"weekday": 0, "start": "09:00", "end": "24:01"},
        {"weekday": 0, "start": "24:00", "end": "24:00"},
        {"weekday": 0, "start": "10:00", "end": "10:00"},
        {"weekday": 0, "start": "11:00", "end": "10:00"},
        {"weekday": 7, "start": "09:00", "end": "10:00"},
        {"weekday": -1, "start": "09:00", "end": "10:00"},
        {"weekday": 0, "start": "23:59", "end": "24:00"},
    ],
)
def test_invalid_availability_windows_return_422(env, window):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    # 23:59-24:00 只有 1 分钟，是合法输入但不产生任务；其余均为非法输入。
    response = client.post(
        "/api/courses/sample-course/plan-drafts",
        json=payload(availability=[window]),
    )
    if window == {"weekday": 0, "start": "23:59", "end": "24:00"}:
        assert response.status_code == 201, response.text
        assert "短于 15 分钟" in str(response.json()["warnings"])
    else:
        assert response.status_code == 422, response.text


def test_invalid_goal_and_budget_inputs(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    url = "/api/courses/sample-course/plan-drafts"

    for hours in (0.49, 168.01, 3.3333333):
        body = payload()
        body["goal"]["weeklyBudgetHours"] = hours
        assert client.post(url, json=body).status_code == 422, hours

    body = payload()
    body["goal"].pop("weeklyBudgetHours")
    for minutes in (29, 20.5, 10081):
        body["goal"]["weeklyBudgetMinutes"] = minutes
        assert client.post(url, json=body).status_code == 422, minutes

    body = payload(scope=[])
    assert client.post(url, json=body).status_code == 422
    body = payload(scope=["函数与极限", "函数与极限"])
    assert client.post(url, json=body).status_code == 422
    body = payload(availability=[])
    response = client.post(url, json=body)
    assert response.status_code == 201
    assert any("尚未填写可用时段" in warning for warning in response.json()["warnings"])
    assert response.json()["tasks"] == []


def test_week_start_and_exam_date_boundaries(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    url = "/api/courses/sample-course/plan-drafts"

    body = payload()
    body["weekStart"] = (WEEK_START + timedelta(days=1)).isoformat()
    assert client.post(url, json=body).status_code == 422

    for delta, expected in ((-1, 422), (366, 422), (1, 422), (365, 201)):
        body = payload(examDate=(WEEK_START + timedelta(days=delta)).isoformat())
        assert client.post(url, json=body).status_code == expected, delta

    body = payload()
    body["goal"]["examDate"] = "2026-02-30"
    assert client.post(url, json=body).status_code == 422


def test_exam_date_persists_after_reject_and_across_weeks(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    root = "/api/courses/sample-course"
    body = payload()
    draft = client.post(root + "/plan-drafts", json=body).json()
    client.post("/api/plan-drafts/" + draft["draftId"] + "/reject",
                headers={"If-Match": "1"}).raise_for_status()
    body["weekStart"] = (WEEK_START + timedelta(days=7)).isoformat()
    selected = client.get(root + "/active-plan", params={"weekStart": body["weekStart"]}).json()
    assert not selected["hasActivePlan"] and selected["examDate"] == body["goal"]["examDate"]
    body["goal"]["examDate"] = (WEEK_START + timedelta(days=60)).isoformat()
    assert client.post(root + "/plan-drafts", json=body).json()["detail"]["code"] == "E_EXAM_LOCKED"


def test_cross_course_overlap_and_budget_warnings(env):
    client, tokens, engine = env
    client.cookies.set("session", tokens["demo-a"])

    first = client.post(
        "/api/courses/sample-course/plan-drafts",
        json=payload(weeklyBudgetHours=100),
    )
    confirm(client, first.json())

    # 从可用时段扣除高数已经确认的任务。
    overlap = payload(weeklyBudgetHours=100)
    overlap["goal"]["availability"] = [
        {"weekday": 1, "start": "19:00", "end": "21:00"}
    ]
    draft = client.post("/api/courses/demo-a-course/plan-drafts", json=overlap)
    assert draft.status_code == 201
    warnings = str(draft.json()["warnings"])
    assert "已避开与《高等数学》在用任务重叠的时段" in warnings
    slots = client.get("/api/courses/demo-a-course/occupied-times",
                       params={"weekStart": WEEK_START.isoformat()}).json()
    assert slots and all(slot["courseTitle"] == "高等数学" for slot in slots)
    assert not any(a["date"] == b["date"] and a["start"] < b["end"] and b["start"] < a["end"]
                   for a in draft.json()["tasks"] for b in slots)
    assert "超过一周总时长" in warnings

    # 不同星期或不同周不视为冲突。
    other_day = payload(weeklyBudgetHours=3)
    other_day["goal"]["availability"] = [
        {"weekday": 2, "start": "20:00", "end": "22:00"}
    ]
    assert "重叠" not in str(
        client.post("/api/courses/demo-a-course/plan-drafts", json=other_day).json()["warnings"]
    )
    other_week = payload(weeklyBudgetHours=3)
    other_week["weekStart"] = (WEEK_START + timedelta(days=7)).isoformat()

    assert "重叠" not in str(
        client.post("/api/courses/demo-a-course/plan-drafts", json=other_week).json()["warnings"]
    )

    # 已归档课程的旧计划不再参与跨课程比较。
    with Session(engine) as db, db.begin():
        db.get(Course, "sample-course").archived = True
    archived = payload(weeklyBudgetHours=3)
    archived["goal"]["availability"] = [{"weekday": 1, "start": "19:00", "end": "21:00"}]
    assert "跨课程" not in str(
        client.post("/api/courses/demo-a-course/plan-drafts", json=archived).json()["warnings"]
    )

    # 其他用户不受该在用计划影响。
    client.cookies.set("session", tokens["demo-b"])
    teammate = payload(weeklyBudgetHours=3)
    teammate["goal"]["availability"] = [{"weekday": 1, "start": "19:00", "end": "21:00"}]
    assert "重叠" not in str(
        client.post("/api/courses/demo-b-course/plan-drafts", json=teammate).json()["warnings"]
    )


@pytest.mark.parametrize("policy", ["adaptive-v1", "policy-greedy-1"])
def test_stale_cross_course_draft_can_be_rescheduled(env, policy):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    body = payload()
    body.update(policyVersion=policy, weekStart=(WEEK_START + timedelta(days=7)).isoformat())
    first, second = [client.post(f"/api/courses/{cid}/plan-drafts", json=body).json()
                     for cid in ("sample-course", "demo-a-course")]
    assert first["tasks"] and first["tasks"] == second["tasks"]
    confirm(client, first)
    path = "/api/plan-drafts/" + second["draftId"]
    conflict = client.post(path + "/confirm", headers={"If-Match": "1"},
                           json={"submissionId": "stale", "expectedVersion": None})
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "E_COURSE_TIME_CONFLICT"
    updated = client.patch(path, headers={"If-Match": "1"}, json={}).json()
    assert updated["tasks"][0]["start"] == first["tasks"][-1]["end"]
    confirm(client, updated)


def test_weekly_calendar_includes_all_active_courses_for_current_learner(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    for cid in ("sample-course", "demo-a-course"):
        draft = client.post(f"/api/courses/{cid}/plan-drafts", json=payload()).json()
        confirm(client, draft)
    query = {"weekStart": WEEK_START.isoformat()}
    calendar = client.get("/api/planning/calendar", params=query).json()
    assert {item["courseTitle"] for item in calendar} == {"高等数学", "个人学习示例"}
    other = client.get("/api/courses/sample-course/occupied-times", params=query).json()
    assert other == [item for item in calendar if item["courseTitle"] != "高等数学"]
    client.cookies.set("session", tokens["demo-b"])
    assert client.get("/api/planning/calendar", params=query).json() == []


def test_overview_uses_personal_course_scope(env):
    client, tokens, engine = env
    client.cookies.set("session", tokens["demo-a"])
    with Session(engine) as db, db.begin():
        for cid in ("demo-a-course", "sample-course"):
            db.add(ReviewTask(id="review-" + cid, user_id="demo-a", course_id=cid,
                              knowledge_point="本周复习", original_due=TODAY, due=TODAY,
                              status="open", streak=0))
    summary = client.get("/api/reports/overview").json()
    ids = {row["courseId"] for row in summary["courses"]}
    assert "demo-a-course" in ids and "demo-b-course" not in ids
    assert summary["totals"]["review"] == {"completed": 0, "due": 2}
    assert summary["weekStart"] == WEEK_START.isoformat()
    for key in ("verified", "reference"):
        assert summary["totals"][key]["possible"] == sum(row[key]["possible"] for row in summary["courses"])


def test_report_draft_marks_fully_booked_week_uncovered(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    body = payload(availability=[{"weekday": 0, "start": "07:00", "end": "07:30"}])
    body.update(policyVersion="adaptive-v1", weekStart=(WEEK_START + timedelta(days=7)).isoformat())
    confirm(client, client.post("/api/courses/sample-course/plan-drafts", json=body).json())
    report = client.get("/api/reports/weekly", params={"courseId": "demo-a-course"}).json()
    response = client.post(f"/api/reports/weekly/{report['aggregateId']}/plan-draft", json=body)
    assert response.status_code == 201
    assert not response.json()["tasks"]
    assert response.json()["uncovered"][0]["topic"] == body["contentItems"][0]["topic"]


def test_reject_then_regenerate_and_confirm(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    url = "/api/courses/sample-course/plan-drafts"

    first = client.post(url, json=payload())
    assert first.status_code == 201
    first_draft = first.json()
    active_v1 = confirm(client, first_draft)

    next_week = (WEEK_START + timedelta(days=7)).isoformat()
    second = client.post(url, json={**payload(weeklyBudgetHours=4), "weekStart": next_week}).json()
    draft_url = f"/api/plan-drafts/{second['draftId']}"
    assert second["baseActivePlanVersionId"] == active_v1["planVersionId"]

    updated = client.patch(
        draft_url,
        json={"goal": payload(weeklyBudgetHours=5)["goal"]},
        headers={"If-Match": "1"},
    )
    assert updated.status_code == 200 and updated.json()["draftRevision"] == 2

    stale = client.post(draft_url + "/reject", headers={"If-Match": "1"})
    assert stale.status_code == 412

    rejected = client.post(draft_url + "/reject", headers={"If-Match": "2"})
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"

    # 已拒绝草案不能再编辑或确认；在用计划保持原版本。
    assert client.patch(draft_url, json={}, headers={"If-Match": "2"}).status_code == 409
    assert (
        client.post(
            draft_url + "/confirm",
            headers={"If-Match": "2"},
            json={"submissionId": "rejected-sub", "expectedVersion": active_v1["planVersionId"]},
        ).status_code
        == 409
    )
    active = client.get(url.replace("/plan-drafts", "/active-plan")).json()
    assert active["planVersionId"] == active_v1["planVersionId"]

    # 修改输入后可生成新草案并确认，替换上一版本。
    regenerated = client.post(url, json={**payload(weeklyBudgetHours=6), "weekStart": next_week})
    assert regenerated.status_code == 201
    new_draft = regenerated.json()
    assert new_draft["baseActivePlanVersionId"] == active_v1["planVersionId"]
    confirmed = client.post(
        f"/api/plan-drafts/{new_draft['draftId']}/confirm",
        headers={"If-Match": "1"},
        json={
            "submissionId": f"sub-{new_draft['draftId']}",
            "expectedVersion": active_v1["planVersionId"],
        },
    )
    assert confirmed.status_code == 201, confirmed.text
    assert confirmed.json()["supersededPlanVersionId"] == active_v1["planVersionId"]
    active = client.get(url.replace("/plan-drafts", "/active-plan")).json()
    assert active["planVersionId"] == confirmed.json()["planVersionId"]


def test_due_review_link_to_plan_and_weekly_report(env):
    client, tokens, engine = env
    client.cookies.set("session", tokens["demo-a"])
    task_id = "review-sm04-due"
    with Session(engine) as db, db.begin():
        db.add(
            ReviewTask(
                id=task_id,
                user_id="demo-a",
                course_id="sample-course",
                knowledge_point="夹逼定理",
                original_due=TODAY,
                due=TODAY,
                status="open",
                streak=0,
            )
        )

    due = client.get("/api/reviews", params={"courseId": "sample-course", "dueOnly": "true"})
    assert due.status_code == 200
    items = [item for item in due.json() if item["taskId"] == task_id]
    assert len(items) == 1
    task = items[0]
    assert task["knowledgePoint"] == "夹逼定理" and task["due"] == TODAY.isoformat()

    # 计划草案直接带入到期复习，排在待补内容之前并保留原截止日。
    body = payload(availability=[{"weekday": 0, "start": "19:00", "end": "21:00"}])
    body["reviewDemands"] = [
        {
            "taskId": task["taskId"],
            "topic": task["knowledgePoint"],
            "dueDate": task["due"],
            "estimatedMinutes": 30,
        }
    ]
    draft = client.post("/api/courses/sample-course/plan-drafts", json=body)
    assert draft.status_code == 201, draft.text
    tasks = draft.json()["tasks"]
    assert tasks and tasks[0]["kind"] == "review" and tasks[0]["topic"] == "夹逼定理"
    assert tasks[0]["originalDueDate"] == TODAY.isoformat()
    assert any(item["kind"] == "weak" for item in tasks)

    # 周报建议带入下周计划：周报建议中保留该复习任务，草案自动合并去重。
    snapshot = client.get("/api/reports/weekly", params={"courseId": "sample-course"})
    assert snapshot.status_code == 200
    data = snapshot.json()
    suggestion = client.get(
        f"/api/reports/weekly/{data['aggregateId']}/plan-suggestion",
        params={"weeklyBudgetMinutes": 150},
    )
    assert suggestion.status_code == 200
    suggested = suggestion.json()["adjustments"]
    assert any(item.get("taskId") == task_id and item.get("kind") == "review" for item in suggested)

    next_week = date.fromisoformat(data["weekStart"]) + timedelta(days=7)
    report_body = payload()
    report_body["weekStart"] = next_week.isoformat()
    report_body["goal"]["availability"] = [
        {"weekday": 0, "start": "19:00", "end": "21:00"}
    ]
    merged = client.post(
        f"/api/reports/weekly/{data['aggregateId']}/plan-draft",
        json=report_body,
    )
    assert merged.status_code == 201, merged.text
    review_tasks = [item for item in merged.json()["tasks"] if item["kind"] == "review"]
    assert [item["topic"] for item in review_tasks] == ["夹逼定理"]
    assert review_tasks[0]["originalDueDate"] == TODAY.isoformat()

    # 同一任务已由前端带入时不会重复。
    deduped = client.post(
        f"/api/reports/weekly/{data['aggregateId']}/plan-draft",
        json=body | {"weekStart": next_week.isoformat()},
    )
    assert deduped.status_code == 201, deduped.text
    review_tasks = [item for item in deduped.json()["tasks"] if item["kind"] == "review"]
    assert [item["topic"] for item in review_tasks] == ["夹逼定理"]

    # 周报建议生成的草案可直接确认，并成为该课程下一周的在用计划。
    merged_draft = merged.json()
    assert merged_draft["weekStart"] == next_week.isoformat()
    confirmed = client.post(
        f"/api/plan-drafts/{merged_draft['draftId']}/confirm",
        headers={"If-Match": str(merged_draft["draftRevision"])},
        json={"submissionId": f"sub-{merged_draft['draftId']}", "expectedVersion": None},
    )
    assert confirmed.status_code == 201, confirmed.text
    active_next = client.get("/api/courses/sample-course/active-plan")
    assert active_next.status_code == 200
    active_payload = active_next.json()
    assert active_payload["planVersionId"] == confirmed.json()["planVersionId"]
    assert any(
        task["kind"] == "review" and task["topic"] == "夹逼定理"
        for task in active_payload["tasks"]
    )
    assert all(task["date"] >= next_week.isoformat() for task in active_payload["tasks"])

    assert client.post(f"/api/reports/weekly/{data['aggregateId']}/plan-draft",
                       json=report_body).status_code == 409


def test_companion_private_versioned_checks_and_streak(env, monkeypatch):
    from app.planning import companion
    client, tokens, _ = env
    path = "/api/companion"
    assert client.get(path).status_code == 401
    client.cookies.set("session", tokens["demo-a"])
    assert client.post(path + "/visit").json()["gap"] == 0
    body = payload()
    body["contentItems"] *= 2
    url = "/api/courses/demo-a-course/plan-drafts"
    draft = client.post(url, json=body).json()
    assert not client.get(path).json()["tasks"]
    version = confirm(client, draft)["planVersionId"]
    mark = f"{path}/tasks/{version}/0"
    for _ in range(2):
        assert client.put(mark, json={"done": True}).status_code == 200
    data = client.get(path).json()
    assert data["completedToday"] == 1
    assert data["streak"] == 1
    assert [t["state"] for t in data["tasks"][:2]] == ["done", "pending"]
    assert data["exams"][0]["date"] == body["goal"]["examDate"]
    client.cookies.set("session", tokens["demo-b"])
    assert client.put(mark, json={"done": False}).status_code == 404
    assert not client.get(path).json()["tasks"]
    client.cookies.set("session", tokens["demo-a"])
    client.put(mark, json={"done": False})
    assert client.get(path).json()["completedToday"] == 0
    assert client.get(path).json()["streak"] == 0
    edit = {"version": version, "position": 1, "remove": True}
    assert client.patch("/api/courses/demo-a-course/active-plan/tasks",
                        params={"weekStart": body["weekStart"]}, json=edit).status_code == 200
    assert client.put(mark, json={"done": True}).status_code == 409
    monkeypatch.setattr(companion, "today", lambda: TODAY + timedelta(days=7))
    assert client.post(path + "/visit").json()["gap"] == 7
    assert client.post(path + "/visit").json()["gap"] == 0


@pytest.mark.parametrize("offset", [-2, 2])
def test_actual_day_independent_of_schedule(env, monkeypatch, offset):
    from app.planning import companion
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    draft = client.post("/api/courses/demo-a-course/plan-drafts", json=payload()).json()
    version = confirm(client, draft)["planVersionId"]
    scheduled = date.fromisoformat(client.get("/api/companion").json()["tasks"][0]["date"])
    monkeypatch.setattr(companion, "today", lambda: scheduled + timedelta(days=offset))
    assert client.put(f"/api/companion/tasks/{version}/0", json={"done": True}).is_success
    assert client.get("/api/companion").json()["completedToday"] == 1
    monkeypatch.setattr(companion, "today", lambda: scheduled + timedelta(days=offset + 1))
    snapshot = client.get("/api/companion").json()
    assert snapshot["completedToday"] == 0
    assert snapshot["tasks"][0]["state"] == "done"


def test_companion_linked_review(env):
    client, tokens, engine = env
    client.cookies.set("session", tokens["demo-a"])
    with Session(engine) as db, db.begin():
        db.add(ReviewTask(id="linked", user_id="demo-a", course_id="demo-a-course",
                          knowledge_point="微分", original_due=TODAY, due=TODAY, status="open", streak=0))
    body = payload(availability=[{"weekday": 0, "start": "19:00", "end": "21:00"}])
    body["reviewDemands"] = [{"taskId": "linked", "topic": "微分", "dueDate": TODAY.isoformat()}]
    version = confirm(client, client.post("/api/courses/demo-a-course/plan-drafts", json=body).json())["planVersionId"]
    assert client.get("/api/companion").json()["due"] == {"demo-a-course": 1}
    assert client.put(f"/api/companion/tasks/{version}/0", json={"done": True}).status_code == 409
    assert client.post("/api/reviews/linked/actions", json={"action": "complete"}).status_code == 200
    data = client.get("/api/companion").json()
    assert data["tasks"][0]["state"] == "done" and not data["due"]
    assert data["completedToday"] == 1
    assert data["streak"] == 1


def test_review_due_date_across_month_boundary(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    week_start = date(2026, 3, 30)  # 周一，跨到 4 月
    body = payload()
    body["weekStart"] = week_start.isoformat()
    body["goal"]["examDate"] = (week_start + timedelta(days=30)).isoformat()
    body["goal"]["weeklyBudgetHours"] = 2
    body["goal"]["availability"] = [
        {"weekday": 0, "start": "19:00", "end": "21:00"},
        {"weekday": 1, "start": "19:00", "end": "21:00"},
    ]
    body["contentItems"] = []
    # 截止日落在下个月（4 月 1 日），应排在本周周一/周二，而不是被日期比较漏掉。
    body["reviewDemands"] = [
        {
            "taskId": "review-next-month",
            "topic": "夹逼定理",
            "dueDate": "2026-04-01",
            "estimatedMinutes": 30,
        }
    ]
    draft = client.post("/api/courses/demo-a-course/plan-drafts", json=body)
    assert draft.status_code == 201, draft.text
    review_tasks = [item for item in draft.json()["tasks"] if item["kind"] == "review"]
    assert len(review_tasks) == 1
    assert review_tasks[0]["date"] in ("2026-03-30", "2026-03-31")
    assert review_tasks[0]["originalDueDate"] == "2026-04-01"
    assert draft.json()["uncovered"] == []


def test_postponed_review_uses_current_deadline_and_preserves_history(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    body = payload()  # Only Tuesday is available.
    original = WEEK_START.isoformat()
    body["reviewDemands"] = [{
        "taskId": "moved", "topic": "微分", "originalDueDate": original,
        "dueDate": (WEEK_START + timedelta(days=1)).isoformat(), "estimatedMinutes": 30,
    }]
    url = "/api/courses/sample-course/plan-drafts"
    result = client.post(url, json=body).json()
    review = next(t for t in result["tasks"] if t["kind"] == "review")
    assert review["date"] == body["reviewDemands"][0]["dueDate"]
    assert review["originalDueDate"] == original
    body["goal"]["availability"] = []
    missing = client.post(url, json=body).json()["uncovered"]
    assert next(t for t in missing if t["kind"] == "review")["originalDueDate"] == original


def test_overdue_review_scheduled_at_earliest_day(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    week_start = date(2026, 4, 6)
    body = payload()
    body["weekStart"] = week_start.isoformat()
    body["goal"]["examDate"] = (week_start + timedelta(days=30)).isoformat()
    body["goal"]["weeklyBudgetHours"] = 2
    body["goal"]["availability"] = [
        {"weekday": 0, "start": "19:00", "end": "21:00"},
    ]
    body["contentItems"] = []
    body["reviewDemands"] = [
        {
            "taskId": "review-overdue",
            "topic": "夹逼定理",
            "dueDate": "2026-04-03",
            "estimatedMinutes": 30,
        }
    ]
    draft = client.post("/api/courses/demo-a-course/plan-drafts", json=body)
    assert draft.status_code == 201, draft.text
    review_tasks = [item for item in draft.json()["tasks"] if item["kind"] == "review"]
    assert len(review_tasks) == 1
    assert review_tasks[0]["date"] == "2026-04-06"  # 周一（本周最早可用规则）
    assert review_tasks[0]["originalDueDate"] == "2026-04-03"
    assert review_tasks[0]["reason"].startswith("逾期复习")
    assert draft.json()["uncovered"] == []

def test_structured_scope_schedules_new_types_and_respects_split_flag(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    body = payload(scope=["重点章节", "难点章节"], availability=[
        {"weekday": day, "start": "19:00", "end": "19:15"} for day in range(4)
    ])
    body.update(policyVersion="adaptive-v1", weekStart=(WEEK_START + timedelta(days=7)).isoformat())
    body["contentItems"] = [
        {"topic": "重点章节", "kind": "important", "estimatedMinutes": 30, "allowSplit": True},
        {"topic": "难点章节", "kind": "difficult", "estimatedMinutes": 30, "allowSplit": False},
    ]
    path = "/api/courses/sample-course/plan-drafts"
    result = client.post(path, json=body)
    assert result.status_code == 201, result.text
    assert [task["kind"] for task in result.json()["tasks"]] == ["important", "important"]
    assert result.json()["uncovered"][0]["kind"] == "difficult"
    body["contentItems"][1]["allowSplit"] = True
    result = client.post(path, json=body).json()
    assert sorted(task["kind"] for task in result["tasks"]) == ["difficult", "difficult", "important", "important"]


def test_available_windows_set_capacity_without_budget(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    body = payload(availability=[{"weekday": 0, "start": "09:00", "end": "09:15"}])
    del body["goal"]["weeklyBudgetHours"]
    body.update(policyVersion="adaptive-v1", weekStart=(WEEK_START + timedelta(days=7)).isoformat())
    body["contentItems"][0]["estimatedMinutes"] = 15
    draft = client.post("/api/courses/sample-course/plan-drafts", json=body).json()
    assert draft["capacityMinutes"] == draft["scheduledMinutes"] == 15
    body["goal"]["availability"][0]["end"] = "11:00"
    body["contentItems"][0]["estimatedMinutes"] = 120
    edited = client.patch("/api/plan-drafts/" + draft["draftId"], headers={"If-Match": "1"},
                          json={"goal": body["goal"], "contentItems": body["contentItems"]}).json()
    assert edited["capacityMinutes"] == edited["scheduledMinutes"] == 120


def test_exercise_plan_resolves_course_resources(env):
    client, tokens, _ = env
    client.cookies.set("session", tokens["demo-a"])
    root = "/api/courses/sample-course"
    client.put(root + "/selection?selected=true").raise_for_status()
    topic = "导数与微分"
    assert topic in client.get(root + "/plan-topics").json()
    body = payload()
    body["contentItems"] = [{"kind": "prerequisite", "topic": topic, "activity": "exercise"}]
    draft = client.post(root + "/plan-drafts", json=body).json()
    task = draft["tasks"][0]
    assert (task["activity"], task["kind"]) == ("exercise", "new")
    confirm(client, draft)
    assert client.get("/api/companion").json()["tasks"][0]["activity"] == "exercise"
    data = client.get(root + "/plan-resources", params={"topic": topic, "activity": "exercise"}).json()
    assert data["questions"] and all(q["topic"] == topic for q in data["questions"])
    for mode in ("learn", "review"):
        data = client.get(root + "/plan-resources", params={"topic": topic, "activity": mode}).json()
        assert data["readings"] and topic in data["readings"][0]["text"]
    assert client.get("/api/courses/demo-b-course/plan-resources",
                      params={"topic": topic, "activity": "learn"}).status_code == 404
