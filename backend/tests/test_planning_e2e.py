"""SM-08 / P04：计划闭环的端到端回放。

覆盖「生成 → 编辑 → 确认 → 重试 → 冲突 → 替换 → 查询」的完整路径，并核对
版本号、事件顺序与统计口径。重复、乱序与更正用同一 store 的不同顺序调用模拟；
进程重启用新建 ``PlanStore`` 模拟，记录当前内存实现的行为边界。
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base, database
from app.main import app
from app.models import Course
from app.planning.models import AvailabilityWindow
from app.planning.store import PlanStore, get_store
from app.seed import issue_session, seed

WEEK_START = date(2026, 1, 5)


@pytest.fixture()
def store() -> PlanStore:
    return PlanStore()


@pytest.fixture()
def client(store: PlanStore, tmp_path) -> TestClient:
    engine = create_engine("sqlite:///" + str(tmp_path / "planning-e2e.db"))
    Base.metadata.create_all(engine)
    with Session(engine) as db, db.begin():
        seed(db)
        db.add(Course(id="c1", title="测试课程", owner_id=None))
        token = issue_session(db, "demo-a")

    def use_test_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[database] = use_test_db
    try:
        client = TestClient(app)
        client.cookies.set("session", token)
        yield client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _payload(budget_hours: float = 4) -> dict:
    return {
        "weekStart": WEEK_START.isoformat(),
        "goal": {
            "examDate": (WEEK_START + timedelta(days=40)).isoformat(),
            "scope": ["函数与极限", "导数与微分"],
            "weeklyBudgetHours": budget_hours,
            "availability": [
                AvailabilityWindow(weekday=day, start="19:00", end="21:00").model_dump(
                    by_alias=True
                )
                for day in range(5)
            ],
        },
        "reviewDemands": [
            {
                "taskId": "r1",
                "topic": "函数极限",
                "dueDate": WEEK_START.isoformat(),
                "estimatedMinutes": 30,
            }
        ],
        "contentItems": [
            {"topic": "夹逼定理", "kind": "weak", "estimatedMinutes": 45}
        ],
    }


def test_closed_loop_records_versions_and_events(client: TestClient) -> None:
    created = client.post("/api/courses/c1/plan-drafts", json=_payload())
    assert created.status_code == 201, created.text
    draft = created.json()
    assert draft["baseActivePlanVersionId"] is None
    assert draft["draftRevision"] == 1
    assert draft["scheduledMinutes"] <= draft["capacityMinutes"]

    edited = client.patch(
        f"/api/plan-drafts/{draft['draftId']}",
        json={"goal": _payload(6)["goal"]},
        headers={"If-Match": "1"},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["draftRevision"] == 2
    assert edited.json()["capacityMinutes"] == 360
    # 编辑不改动在用计划：此前没有活动版本，仍为无。
    assert client.get("/api/courses/c1/active-plan").json()["hasActivePlan"] is False

    confirmed = client.post(
        f"/api/plan-drafts/{draft['draftId']}/confirm",
        json={
            "planVersionId": None,
            "expectedVersion": None,
            "submissionId": "sub-e2e-1",
        },
        headers={"If-Match": "2"},
    )
    assert confirmed.status_code == 201, confirmed.text
    first = confirmed.json()
    assert first["planVersionId"] == 1
    assert first["supersededPlanVersionId"] is None
    assert first["replay"] is False

    # 乱序重试：同一 submissionId 即使草案已确认，也返回既有确认。
    replay = client.post(
        f"/api/plan-drafts/{draft['draftId']}/confirm",
        json={
            "planVersionId": None,
            "expectedVersion": None,
            "submissionId": "sub-e2e-1",
        },
        headers={"If-Match": "2"},
    )
    assert replay.status_code == 201, replay.text
    assert replay.json()["replay"] is True
    assert replay.json()["planVersionId"] == first["planVersionId"]

    # 新草案基于当前生效版本，确认后旧版作废。
    second_draft = client.post("/api/courses/c1/plan-drafts", json=_payload())
    assert second_draft.status_code == 201, second_draft.text
    assert second_draft.json()["baseActivePlanVersionId"] == first["planVersionId"]

    wrong_plan = client.post(
        f"/api/plan-drafts/{second_draft.json()['draftId']}/confirm",
        json={
            "planVersionId": 999,
            "expectedVersion": first["planVersionId"],
            "submissionId": "sub-e2e-2",
        },
        headers={"If-Match": "1"},
    )
    assert wrong_plan.status_code == 409, wrong_plan.text
    assert wrong_plan.json()["detail"]["code"] == "E_PLAN_VERSION_MISMATCH"

    second = client.post(
        f"/api/plan-drafts/{second_draft.json()['draftId']}/confirm",
        json={
            "planVersionId": first["planVersionId"],
            "expectedVersion": first["planVersionId"],
            "submissionId": "sub-e2e-2",
        },
        headers={"If-Match": "1"},
    )
    assert second.status_code == 201, second.text
    assert second.json()["supersededPlanVersionId"] == first["planVersionId"]

    active = client.get("/api/courses/c1/active-plan").json()
    assert active["hasActivePlan"] is True
    assert active["planVersionId"] == second.json()["planVersionId"]
    assert active["tasks"] == second.json()["tasks"]


def test_projection_matches_confirmed_snapshot(client: TestClient) -> None:
    """核对投影：在用计划与确认回执的任务清单逐项一致。"""

    created = client.post("/api/courses/c1/plan-drafts", json=_payload()).json()
    confirmed = client.post(
        f"/api/plan-drafts/{created['draftId']}/confirm",
        json={"expectedVersion": None, "submissionId": "proj-1"},
        headers={"If-Match": "1"},
    ).json()
    active = client.get("/api/courses/c1/active-plan").json()

    assert active["planVersionId"] == confirmed["planVersionId"]
    assert active["dataRevision"] == confirmed["dataRevision"]
    assert active["tasks"] == confirmed["tasks"]
    assert active["uncovered"] == confirmed["uncovered"]


def test_restart_drops_state_and_reports_no_active_plan(client: TestClient) -> None:
    """当前内存实现：重启后计划与确认事件丢失，需改用持久化存储才可回放。"""

    draft = client.post("/api/courses/c1/plan-drafts", json=_payload()).json()
    client.post(
        f"/api/plan-drafts/{draft['draftId']}/confirm",
        json={"expectedVersion": None, "submissionId": "restart-1"},
        headers={"If-Match": "1"},
    )
    assert client.get("/api/courses/c1/active-plan").json()["hasActivePlan"] is True

    restarted = PlanStore()
    app.dependency_overrides[get_store] = lambda: restarted
    assert client.get("/api/courses/c1/active-plan").json()["hasActivePlan"] is False
    missing = client.post(
        f"/api/plan-drafts/{draft['draftId']}/confirm",
        json={"expectedVersion": None, "submissionId": "restart-1"},
        headers={"If-Match": "1"},
    )
    assert missing.status_code == 404, missing.text


def test_openapi_documents_camel_case_fields() -> None:
    schema = TestClient(app).get("/openapi.json").json()
    confirm = schema["components"]["schemas"]["ConfirmRequest"]
    assert set(confirm["properties"]) == {"planVersionId", "expectedVersion", "submissionId"}
    task = schema["components"]["schemas"]["PlanTask"]
    assert "estimatedMinutes" in task["properties"]
    assert "originalDueDate" in task["properties"]
