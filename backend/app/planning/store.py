"""SM-04 的内存存储：草案、版本与确认事件。

Part III 阶段尚未引入数据库，这里用一个进程内的仓储把 IF01 的版本语义
（草案 revision、活动计划 version、幂等提交）落实下来，接口层的行为与将来
换成 SQL 事务时保持一致：

* 编辑草案只提高 ``draft_revision``；
* 确认时用 ``If-Match`` 校验草案、用 ``expectedVersion`` 校验活动计划；
* 新版本启用、旧版本作废与确认事件写入在同一个锁内完成。
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime

from . import scheduler
from .models import (
    ActivePlanOut,
    ConfirmRequest,
    ConfirmedPlanOut,
    ContentItem,
    DraftCreateRequest,
    DraftUpdateRequest,
    PlanConflict,
    PlanDraftOut,
    PlanGoal,
    PlanRuleViolation,
    PlanTask,
    ReviewDemand,
    ScheduleResult,
    UncoveredTask,
    utc_now,
)
from .rules import validate_goal


@dataclass
class StoredDraft:
    draft_id: str
    course_id: str
    week_start: date
    goal: PlanGoal
    review_demands: list[ReviewDemand]
    content_items: list[ContentItem]
    data_revision: str
    policy_version: str
    draft_revision: int
    base_active_plan_version_id: int | None
    result: ScheduleResult
    status: str = "draft"


@dataclass
class StoredVersion:
    plan_version_id: int
    course_id: str
    draft_id: str
    week_start: date
    data_revision: str
    policy_version: str
    tasks: list[PlanTask]
    uncovered: list[UncoveredTask]
    confirmed_at: datetime
    submission_id: str
    expected_version: int | None
    superseded_plan_version_id: int | None
    status: str = "active"
    superseded_by: int | None = None


@dataclass
class Confirmation:
    """一次确认事件，用于按 submissionId 幂等返回。"""

    course_id: str
    submission_id: str
    plan_version_id: int


class PlanStore:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._drafts: dict[str, StoredDraft] = {}
        self._versions: dict[int, StoredVersion] = {}
        self._active: dict[str, int] = {}
        self._confirmations: dict[tuple[str, str], Confirmation] = {}
        self._next_version = 1

    # ------------------------------------------------------------------ 草案
    def create_draft(self, course_id: str, payload: DraftCreateRequest) -> PlanDraftOut:
        warnings = validate_goal(payload.goal, payload.week_start)
        result = scheduler.build_schedule(
            payload.goal,
            payload.week_start,
            payload.review_demands,
            payload.content_items,
            warnings,
        )
        with self._lock:
            draft = StoredDraft(
                draft_id=uuid.uuid4().hex,
                course_id=course_id,
                week_start=payload.week_start,
                goal=payload.goal,
                review_demands=list(payload.review_demands),
                content_items=list(payload.content_items),
                data_revision=payload.data_revision,
                policy_version=payload.policy_version,
                draft_revision=1,
                base_active_plan_version_id=self._active.get(course_id),
                result=result,
            )
            self._drafts[draft.draft_id] = draft
            return self._draft_out(draft)

    def get_draft(self, draft_id: str) -> PlanDraftOut:
        with self._lock:
            return self._draft_out(self._require_draft(draft_id))

    def update_draft(
        self, draft_id: str, payload: DraftUpdateRequest, if_match: int
    ) -> PlanDraftOut:
        with self._lock:
            draft = self._require_draft(draft_id)
            self._require_draft_state(draft, if_match)
            goal = payload.goal or draft.goal
            demands = (
                payload.review_demands
                if payload.review_demands is not None
                else draft.review_demands
            )
            items = (
                payload.content_items
                if payload.content_items is not None
                else draft.content_items
            )
            warnings = validate_goal(goal, draft.week_start)
            result = scheduler.build_schedule(goal, draft.week_start, demands, items, warnings)
            draft.goal = goal
            draft.review_demands = list(demands)
            draft.content_items = list(items)
            draft.result = result
            draft.draft_revision += 1
            return self._draft_out(draft)

    # ------------------------------------------------------------------ 确认
    def confirm(
        self, draft_id: str, payload: ConfirmRequest, if_match: int
    ) -> tuple[ConfirmedPlanOut, bool]:
        """返回（结果, 是否新建）。重复提交沿用首次结果，写入失败时整体回滚。"""

        with self._lock:
            draft = self._require_draft(draft_id)
            existing = self._confirmations.get((draft.course_id, payload.submission_id))
            if existing is not None:
                version = self._versions[existing.plan_version_id]
                return self._confirmed_out(draft, version, replay=True), False

            self._require_draft_state(draft, if_match)
            if (
                payload.plan_version_id is not None
                and payload.plan_version_id != draft.base_active_plan_version_id
            ):
                raise PlanConflict(
                    409,
                    "E_PLAN_VERSION_MISMATCH",
                    "请求中的 planVersionId 与该草案所依据的生效版本不一致",
                )
            active_id = self._active.get(draft.course_id)
            if payload.expected_version != active_id:
                raise PlanConflict(
                    409,
                    "E_PLAN_VERSION_CONFLICT",
                    "现行计划已被更新，请刷新后重新确认",
                )

            if draft.status != "draft":
                raise PlanConflict(409, "E_DRAFT_NOT_DRAFT", "该草案已处理，不能再次确认")

            snapshot = self._snapshot()
            try:
                version = self._commit_confirmation(draft, payload, active_id)
            except BaseException:
                self._restore(snapshot)
                raise
            return self._confirmed_out(draft, version, replay=False), True

    def reject(self, draft_id: str, if_match: int) -> PlanDraftOut:
        """拒绝草案：草案置为 rejected，在用计划与既有版本保持不变。"""

        with self._lock:
            draft = self._require_draft(draft_id)
            self._require_draft_state(draft, if_match)
            draft.status = "rejected"
            return self._draft_out(draft)

    def _commit_confirmation(
        self, draft: StoredDraft, payload: ConfirmRequest, active_id: int | None
    ) -> StoredVersion:
        """把「启用新版本 + 作废旧版本 + 写确认事件」当作一次提交。"""

        plan_version_id = self._next_version
        self._next_version += 1
        version = StoredVersion(
            plan_version_id=plan_version_id,
            course_id=draft.course_id,
            draft_id=draft.draft_id,
            week_start=draft.week_start,
            data_revision=draft.data_revision,
            policy_version=draft.policy_version,
            tasks=list(draft.result.tasks),
            uncovered=list(draft.result.uncovered),
            confirmed_at=utc_now(),
            submission_id=payload.submission_id,
            expected_version=payload.expected_version,
            superseded_plan_version_id=active_id,
        )
        if active_id is not None:
            previous = self._versions[active_id]
            previous.status = "superseded"
            previous.superseded_by = plan_version_id
        self._versions[plan_version_id] = version
        self._active[draft.course_id] = plan_version_id
        self._confirmations[(draft.course_id, payload.submission_id)] = Confirmation(
            course_id=draft.course_id,
            submission_id=payload.submission_id,
            plan_version_id=plan_version_id,
        )
        draft.status = "confirmed"
        return version

    # ------------------------------------------------------------------ 回滚
    def _snapshot(self) -> tuple:
        """写入前拍快照；换成 SQL 实现后由数据库事务取代。"""

        return (
            dict(self._versions),
            {vid: (item.status, item.superseded_by) for vid, item in self._versions.items()},
            dict(self._active),
            dict(self._confirmations),
            self._next_version,
            {did: item.status for did, item in self._drafts.items()},
        )

    def _restore(self, snapshot: tuple) -> None:
        versions, version_states, active, confirmations, next_version, draft_states = (
            snapshot
        )
        self._versions = dict(versions)
        for vid, (state, superseded_by) in version_states.items():
            version = self._versions.get(vid)
            if version is not None:
                version.status = state
                version.superseded_by = superseded_by
        self._active = dict(active)
        self._confirmations = dict(confirmations)
        self._next_version = next_version
        for draft_id, state in draft_states.items():
            draft = self._drafts.get(draft_id)
            if draft is not None:
                draft.status = state

    # ------------------------------------------------------------------ 查询
    def draft_course(self, draft_id: str) -> str:
        """草案所属课程，供路由层做课程归属校验；未知草案按 404 处理。"""

        return self._require_draft(draft_id).course_id

    def get_active(self, course_id: str) -> ActivePlanOut:
        with self._lock:
            active_id = self._active.get(course_id)
            if active_id is None:
                return ActivePlanOut(course_id=course_id, has_active_plan=False)
            version = self._versions[active_id]
            return ActivePlanOut(
                course_id=course_id,
                has_active_plan=True,
                plan_version_id=version.plan_version_id,
                data_revision=version.data_revision,
                policy_version=version.policy_version,
                tasks=list(version.tasks),
                uncovered=list(version.uncovered),
            )

    def reset(self) -> None:
        with self._lock:
            self._drafts.clear()
            self._versions.clear()
            self._active.clear()
            self._confirmations.clear()
            self._next_version = 1

    # ------------------------------------------------------------------ 内部
    def _require_draft(self, draft_id: str) -> StoredDraft:
        draft = self._drafts.get(draft_id)
        if draft is None:
            raise PlanConflict(404, "E_DRAFT_NOT_FOUND", "草案不存在")
        return draft

    def _require_draft_state(self, draft: StoredDraft, if_match: int) -> None:
        if draft.status != "draft":
            raise PlanConflict(409, "E_DRAFT_NOT_DRAFT", "该草案已处理，不能再次编辑")
        if draft.draft_revision != if_match:
            raise PlanConflict(
                412,
                "E_DRAFT_REVISION_STALE",
                "草案已被其他操作修改，请刷新后再试",
            )

    def _draft_out(self, draft: StoredDraft) -> PlanDraftOut:
        result = draft.result
        return PlanDraftOut(
            draft_id=draft.draft_id,
            course_id=draft.course_id,
            status=draft.status,
            draft_revision=draft.draft_revision,
            base_active_plan_version_id=draft.base_active_plan_version_id,
            data_revision=draft.data_revision,
            policy_version=draft.policy_version,
            week_start=draft.week_start,
            capacity_minutes=result.capacity_minutes,
            buffer_minutes=result.buffer_minutes,
            scheduled_minutes=result.scheduled_minutes,
            tasks=list(result.tasks),
            uncovered=list(result.uncovered),
            warnings=list(result.warnings),
        )

    def _confirmed_out(
        self, draft: StoredDraft, version: StoredVersion, replay: bool
    ) -> ConfirmedPlanOut:
        return ConfirmedPlanOut(
            plan_version_id=version.plan_version_id,
            course_id=version.course_id,
            draft_id=version.draft_id,
            superseded_plan_version_id=version.superseded_plan_version_id,
            expected_version=version.expected_version,
            data_revision=version.data_revision,
            policy_version=version.policy_version,
            tasks=list(version.tasks),
            uncovered=list(version.uncovered),
            confirmed_at=version.confirmed_at,
            submission_id=version.submission_id,
            replay=replay,
        )


_store = PlanStore()


def get_store() -> PlanStore:
    """FastAPI 依赖：测试可覆盖成独立实例。"""

    return _store


__all__ = ["PlanStore", "get_store"]
