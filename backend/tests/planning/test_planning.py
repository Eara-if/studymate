"""SM-04 / P01：分层贪心排程与 IF01 版本冲突语义的测试。"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base, database
from app.main import app
from app.models import Course
from app.planning import scheduler
from app.planning.models import (
    AvailabilityWindow,
    ConfirmRequest,
    ContentItem,
    DraftCreateRequest,
    PlanGoal,
    PlanRuleViolation,
    ReviewDemand,
    to_minutes,
)
from app.planning.rules import validate_goal
from app.planning.store import PlanStore
from app.seed import issue_session, seed

WEEK_START = date(2026, 1, 5)  # 周一


def test_spread_across_four_available_evenings():
    goal = _goal([AvailabilityWindow(weekday=i, start="19:00", end="21:00")
                  for i in range(4)], hours=5.5)
    reviews = [ReviewDemand(task_id="jacobian", topic="雅各比矩阵",
                            due_date=WEEK_START + timedelta(days=6), estimated_minutes=120)]
    items = [ContentItem(topic=str(i), kind="weak", estimated_minutes=m)
             for i, m in enumerate([60, 30, 30, 30])]
    result = scheduler.build_schedule(goal, WEEK_START, reviews, items, [])
    assert result.scheduled_minutes == 270
    shorter = scheduler.build_schedule(goal, WEEK_START, reviews, items[:-1], [])
    assert len({t.task_date for t in shorter.tasks}) == 4
    assert [sum(t.estimated_minutes for t in result.tasks if t.task_date.weekday() == i)
            for i in range(4)] == [60, 60, 30, 120]


def test_balancing_must_not_displace_a_long_task():
    goal = _goal([AvailabilityWindow(weekday=i, start="19:00", end="21:00")
                  for i in range(2)])
    items = [ContentItem(topic=str(i), kind=k, estimated_minutes=m)
             for i, (k, m) in enumerate([("weak", 60), ("weak", 60), ("new", 120)])]
    result = scheduler.build_schedule(goal, WEEK_START, [], items, [])
    assert not result.uncovered
    assert result.scheduled_minutes == 240


@pytest.fixture()
def client(tmp_path) -> TestClient:
    engine = create_engine("sqlite:///" + str(tmp_path / "planning.db"))
    Base.metadata.create_all(engine)
    with Session(engine) as db, db.begin():
        seed(db)
        db.add(Course(id="c1", title="测试课程", owner_id=None))
        token = issue_session(db, "demo-a")

    def use_test_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[database] = use_test_db
    try:
        client = TestClient(app)
        client.cookies.set("session", token)
        yield client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _goal(
    availability: list[AvailabilityWindow],
    *,
    hours: float = 5.0,
    exam_days: int = 60,
    scope: list[str] | None = None,
) -> PlanGoal:
    return PlanGoal(
        exam_date=WEEK_START + timedelta(days=exam_days),
        scope=scope or ["函数", "极限"],
        practice_minutes=27,
        weekly_budget_hours=hours,
        availability=availability,
    )


def _payload(goal: PlanGoal, demands=None, items=None) -> dict:
    return {
        "weekStart": WEEK_START.isoformat(),
        "goal": goal.model_dump(by_alias=True, mode="json"),
        "reviewDemands": [
            item.model_dump(by_alias=True, mode="json") for item in (demands or [])
        ],
        "contentItems": [
            item.model_dump(by_alias=True, mode="json") for item in (items or [])
        ],
    }


def _windows(goal: PlanGoal) -> dict[int, list[tuple[int, int]]]:
    grouped: dict[int, list[tuple[int, int]]] = {}
    for window in goal.availability:
        grouped.setdefault(window.weekday, []).append(
            (to_minutes(window.start), to_minutes(window.end))
        )
    return grouped


def _assert_hard_constraints(goal: PlanGoal, result) -> None:
    windows = _windows(goal)
    per_day: dict[date, list[tuple[int, int]]] = {}
    practice: dict[date, int] = {}
    total = 0

    for task in result.tasks:
        assert task.task_date <= goal.exam_date
        start, end = to_minutes(task.start), to_minutes(task.end)
        assert end - start == task.estimated_minutes
        day_windows = windows.get(task.task_date.weekday(), [])
        assert any(ws <= start and end <= we for ws, we in day_windows), (
            f"{task.topic} 落在可用时段之外"
        )
        per_day.setdefault(task.task_date, []).append((start, end))
        total += task.estimated_minutes
        if task.kind == "practice":
            assert task.estimated_minutes == goal.practice_minutes
            practice[task.task_date] = practice.get(task.task_date, 0) + 1
        if task.kind == "review":
            assert task.original_due_date is not None
            assert task.task_date <= max(task.original_due_date, WEEK_START)

    assert total == result.scheduled_minutes
    assert total <= result.capacity_minutes
    assert result.buffer_minutes == int(result.capacity_minutes * 0.2) // 15 * 15
    for intervals in per_day.values():
        intervals.sort()
        for previous, current in zip(intervals, intervals[1:]):
            assert previous[1] <= current[0], "同一天任务重叠"
    assert all(count <= 1 for count in practice.values())
    content_minutes = sum(
        task.estimated_minutes
        for task in result.tasks
        if task.kind in {"prerequisite", "weak", "new"}
    )
    assert content_minutes <= result.capacity_minutes - result.buffer_minutes


AVAILABILITY_CASES = [
    # 一整周的晚间
    [AvailabilityWindow(weekday=d, start="19:00", end="22:00") for d in range(7)],
    # 只有一个工作日有 90 分钟
    [AvailabilityWindow(weekday=0, start="20:00", end="21:30")],
    # 每天两段，中间断开
    [
        AvailabilityWindow(weekday=d, start="07:30", end="08:30")
        for d in range(7)
    ]
    + [
        AvailabilityWindow(weekday=d, start="21:00", end="22:00")
        for d in range(7)
    ],
    # 只有周末
    [
        AvailabilityWindow(weekday=d, start="09:00", end="18:00")
        for d in (5, 6)
    ],
    # 大量极短时段（都会被 15 分钟粒度丢弃）
    [AvailabilityWindow(weekday=d, start="12:00", end="12:10") for d in range(7)],
    # 没有任何可用时段
    [],
]

BUDGET_CASES = [0.5, 1.0, 2.0, 5.0]

DEMAND_CASES = [
    [],
    [
        ReviewDemand(task_id="t1", topic="函数极限", due_date=WEEK_START - timedelta(days=2), estimated_minutes=15),
        ReviewDemand(task_id="t2", topic="导数", due_date=WEEK_START + timedelta(days=2), estimated_minutes=45),
        ReviewDemand(task_id="t3", topic="积分", due_date=WEEK_START + timedelta(days=6), estimated_minutes=30),
    ],
    [
        ReviewDemand(
            task_id=f"t{index}",
            topic=f"主题{index}",
            due_date=WEEK_START + timedelta(days=index % 7),
            estimated_minutes=30,
        )
        for index in range(12)
    ],
]

ITEM_CASES = [
    [],
    [
        ContentItem(topic="前置：三角恒等变换", kind="prerequisite", estimated_minutes=30),
        ContentItem(topic="薄弱：夹逼定理", kind="weak", estimated_minutes=45),
        ContentItem(topic="未学：洛必达法则", kind="new", estimated_minutes=30),
    ],
    [ContentItem(topic=f"未学知识点{index}", kind="new", estimated_minutes=30) for index in range(6)],
]


@pytest.mark.parametrize("availability", AVAILABILITY_CASES, ids=lambda a: f"windows{len(a)}")
@pytest.mark.parametrize("hours", BUDGET_CASES, ids=lambda h: f"budget{h}")
@pytest.mark.parametrize("demands", DEMAND_CASES, ids=lambda d: f"demands{len(d)}")
@pytest.mark.parametrize("items", ITEM_CASES, ids=lambda i: f"items{len(i)}")
def test_hard_constraints_zero_violations(availability, hours, demands, items) -> None:
    """P01：24 组边界时间表下硬约束违规数为零。"""

    goal = _goal(availability, hours=hours)
    warnings = validate_goal(goal, WEEK_START)
    result = scheduler.build_schedule(goal, WEEK_START, demands, items, warnings)
    _assert_hard_constraints(goal, result)


@pytest.mark.parametrize(
    "availability, exam_days, code",
    [
        ([], -1, "E_EXAM_DATE_PAST"),
        ([], 366, "E_EXAM_DATE_RANGE"),
        (
            [
                AvailabilityWindow(weekday=0, start="19:00", end="21:00"),
                AvailabilityWindow(weekday=0, start="20:00", end="22:00"),
            ],
            30,
            "E_AVAILABILITY_OVERLAP",
        ),
    ],
    ids=["past", "beyond-year", "overlap"],
)
def test_goal_hard_rules(availability, exam_days, code) -> None:
    goal = _goal(availability, exam_days=exam_days)
    with pytest.raises(PlanRuleViolation) as error:
        validate_goal(goal, WEEK_START)
    assert error.value.code == code


def test_review_demands_fill_before_content(client: TestClient) -> None:
    goal = _goal(
        [AvailabilityWindow(weekday=0, start="19:00", end="21:00")],
        hours=1.0,
    )
    demands = [
        ReviewDemand(task_id="r1", topic="到期复习", due_date=WEEK_START, estimated_minutes=30)
    ]
    items = [ContentItem(topic="薄弱知识点", kind="weak", estimated_minutes=30)]
    response = client.post(
        "/api/courses/c1/plan-drafts",
        json=_payload(goal, demands, items),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    kinds = [task["kind"] for task in body["tasks"]]
    assert kinds[0] == "review"
    assert body["tasks"][0]["reason"].startswith("到期复习")


def test_draft_lifecycle_and_conflicts(client: TestClient) -> None:
    goal = _goal([AvailabilityWindow(weekday=1, start="19:00", end="21:00")], hours=1.0)
    created = client.post("/api/courses/c1/plan-drafts", json=_payload(goal))
    assert created.status_code == 201, created.text
    draft = created.json()
    assert draft["draftRevision"] == 1
    assert draft["baseActivePlanVersionId"] is None
    assert draft["status"] == "draft"
    draft_id = draft["draftId"]

    stale = client.patch(
        f"/api/plan-drafts/{draft_id}",
        json={"goal": goal.model_dump(by_alias=True, mode="json")},
        headers={"If-Match": "9"},
    )
    assert stale.status_code == 412, stale.text
    assert stale.json()["detail"]["code"] == "E_DRAFT_REVISION_STALE"

    edited = client.patch(
        f"/api/plan-drafts/{draft_id}",
        json={"goal": goal.model_dump(by_alias=True, mode="json")},
        headers={"If-Match": "1"},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["draftRevision"] == 2

    confirmed = client.post(
        f"/api/plan-drafts/{draft_id}/confirm",
        json={"expectedVersion": None, "submissionId": "sub-1"},
        headers={"If-Match": "2"},
    )
    assert confirmed.status_code == 201, confirmed.text
    first = confirmed.json()
    assert first["planVersionId"] == 1
    assert first["replay"] is False
    assert first["supersededPlanVersionId"] is None

    replay = client.post(
        f"/api/plan-drafts/{draft_id}/confirm",
        json={"expectedVersion": None, "submissionId": "sub-1"},
        headers={"If-Match": "2"},
    )
    assert replay.status_code == 201, replay.text
    assert replay.json()["planVersionId"] == first["planVersionId"]
    assert replay.json()["replay"] is True

    active = client.get("/api/courses/c1/active-plan")
    assert active.status_code == 200
    assert active.json()["hasActivePlan"] is True
    assert active.json()["planVersionId"] == first["planVersionId"]


def test_weekly_plan_task_edits(client: TestClient) -> None:
    goal = _goal([AvailabilityWindow(weekday=2, start="19:00", end="21:00")], hours=1.0)
    first_draft = client.post("/api/courses/c1/plan-drafts", json=_payload(goal)).json()
    first = client.post(
        f"/api/plan-drafts/{first_draft['draftId']}/confirm",
        json={"expectedVersion": None, "submissionId": "s1"},
        headers={"If-Match": "1"},
    ).json()

    url = "/api/courses/c1"
    assert client.post(url + "/plan-drafts", json=_payload(goal)).status_code == 409
    endpoint = url + "/active-plan/tasks?weekStart=" + WEEK_START.isoformat()
    edit = dict(version=first["planVersionId"], topic="复习", kind="review",
                day=WEEK_START.isoformat(), start="09:15", minutes=27)
    added = client.patch(endpoint, json=edit)
    assert added.status_code == 200, added.text
    assert added.json()["tasks"][0]["end"] == "09:42"
    assert client.patch(endpoint, json=edit).status_code == 409
    edit.update(version=added.json()["planVersionId"], position=0, minutes=19)
    changed = client.patch(endpoint, json=edit).json()
    assert changed["tasks"][0]["end"] == "09:34"
    edit.update(version=changed["planVersionId"], remove=True)
    assert client.patch(endpoint, json=edit).json()["tasks"] == []
    assert client.post(url + "/plan-drafts", json=_payload(goal)).status_code == 409


def test_overload_reports_uncovered(client: TestClient) -> None:
    goal = _goal([AvailabilityWindow(weekday=0, start="19:00", end="20:00")], hours=0.5)
    demands = [
        ReviewDemand(task_id="r1", topic="复习一", due_date=WEEK_START, estimated_minutes=45),
    ]
    items = [ContentItem(topic="薄弱一", kind="weak", estimated_minutes=45)]
    created = client.post("/api/courses/c1/plan-drafts", json=_payload(goal, demands, items))
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["uncovered"], "超载时应说明未覆盖的知识点"
    assert any(item["kind"] == "weak" for item in body["uncovered"])
    assert all(0 <= to_minutes(task["start"]) < to_minutes(task["end"]) for task in body["tasks"])


def test_reject_keeps_active_plan(client: TestClient) -> None:
    """拒绝草案：草案置为 rejected，在用计划不受影响，且不能再次编辑或确认。"""

    goal = _goal([AvailabilityWindow(weekday=3, start="19:00", end="21:00")], hours=1.0)
    draft = client.post("/api/courses/c1/plan-drafts", json=_payload(goal)).json()
    draft_id = draft["draftId"]

    stale = client.post(f"/api/plan-drafts/{draft_id}/reject", headers={"If-Match": "9"})
    assert stale.status_code == 412, stale.text

    rejected = client.post(f"/api/plan-drafts/{draft_id}/reject", headers={"If-Match": "1"})
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"

    again = client.post(f"/api/plan-drafts/{draft_id}/reject", headers={"If-Match": "1"})
    assert again.status_code == 409, again.text
    assert again.json()["detail"]["code"] == "E_DRAFT_NOT_DRAFT"

    edit = client.patch(
        f"/api/plan-drafts/{draft_id}",
        json={"goal": goal.model_dump(by_alias=True, mode="json")},
        headers={"If-Match": "1"},
    )
    assert edit.status_code == 409, edit.text

    confirm = client.post(
        f"/api/plan-drafts/{draft_id}/confirm",
        json={"expectedVersion": None, "submissionId": "after-reject"},
        headers={"If-Match": "1"},
    )
    assert confirm.status_code == 409, confirm.text

    active = client.get("/api/courses/c1/active-plan").json()
    assert active["hasActivePlan"] is False


def test_reject_after_confirm_blocked(client: TestClient) -> None:
    goal = _goal([AvailabilityWindow(weekday=4, start="19:00", end="21:00")], hours=1.0)
    draft = client.post("/api/courses/c1/plan-drafts", json=_payload(goal)).json()
    confirmed = client.post(
        f"/api/plan-drafts/{draft['draftId']}/confirm",
        json={"expectedVersion": None, "submissionId": "keep-it"},
        headers={"If-Match": "1"},
    )
    assert confirmed.status_code == 201, confirmed.text

    rejected = client.post(
        f"/api/plan-drafts/{draft['draftId']}/reject",
        headers={"If-Match": "1"},
    )
    assert rejected.status_code == 409, rejected.text
    assert rejected.json()["detail"]["code"] == "E_DRAFT_NOT_DRAFT"

    active = client.get("/api/courses/c1/active-plan").json()
    assert active["planVersionId"] == confirmed.json()["planVersionId"]


def test_failed_commit_rolls_back_previous_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    """P04 保存回滚：提交中途失败时，旧版本、活动指针与草案状态全部复原。"""

    goal = _goal([AvailabilityWindow(weekday=5, start="09:00", end="12:00")], hours=2.0)
    payload = DraftCreateRequest(
        week_start=WEEK_START,
        goal=goal,
        review_demands=[],
        content_items=[],
    )
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = Session(engine)
    seed(db)
    db.add(Course(id="c1", title="测试课程", owner_id=None))
    db.commit()
    store = PlanStore(db, "demo-a")
    first_draft = store.create_draft("c1", payload)
    first, created = store.confirm(
        first_draft.draft_id,
        ConfirmRequest(expected_version=None, submission_id="s1"),
        1,
    )
    assert created is True
    assert store.get_active("c1").plan_version_id == first.plan_version_id

    payload.week_start += timedelta(days=7)
    second_draft = store.create_draft("c1", payload)
    assert second_draft.base_active_plan_version_id == first.plan_version_id

    original = store._commit_confirmation

    def broken_commit(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("模拟写入确认事件失败")

    monkeypatch.setattr(store, "_commit_confirmation", broken_commit)
    with pytest.raises(RuntimeError):
        store.confirm(
            second_draft.draft_id,
            ConfirmRequest(expected_version=first.plan_version_id, submission_id="s2"),
            1,
        )

    active_after_failure = store.get_active("c1")
    assert active_after_failure.plan_version_id == first.plan_version_id
    assert active_after_failure.data_revision == first.data_revision
    assert store.get_draft(second_draft.draft_id).status == "draft"

    monkeypatch.undo()
    retried, created = store.confirm(
        second_draft.draft_id,
        ConfirmRequest(expected_version=first.plan_version_id, submission_id="s2"),
        1,
    )
    assert created is True
    assert retried.plan_version_id == first.plan_version_id + 1
    assert retried.superseded_plan_version_id == first.plan_version_id
    assert store.get_active("c1").plan_version_id == retried.plan_version_id
