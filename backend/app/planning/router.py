"""IF01 的 HTTP 入口：草案生成、编辑与确认，以及活动计划查询。"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Header, HTTPException, status

from ..auth.access import DB, CurrentUser, accessible_course
from .models import (
    ActivePlanOut, TaskEdit,
    ConfirmRequest,
    ConfirmedPlanOut,
    DraftCreateRequest,
    DraftUpdateRequest,
    PlanConflict,
    PlanDraftOut,
    PlanRuleViolation,
)
from .store import PlanStore, get_store

router = APIRouter(tags=["planning"])


def _to_http(exc: PlanConflict | PlanRuleViolation) -> HTTPException:
    status_code = exc.status_code if isinstance(exc, PlanConflict) else 422
    return HTTPException(status_code=status_code, detail=exc.detail())


def _require_owned_draft(db: DB, user: CurrentUser, store: PlanStore, draft_id: str) -> None:
    """草案不存在给 404，别人的课程也给 404，避免暴露草案是否存在。"""

    try:
        course_id = store.draft_course(draft_id)
    except (PlanConflict, PlanRuleViolation) as exc:
        raise _to_http(exc) from exc
    accessible_course(db, user, course_id)


@router.post(
    "/api/courses/{course_id}/plan-drafts",
    response_model=PlanDraftOut,
    status_code=status.HTTP_201_CREATED,
    summary="按目标与可用时段生成计划草案",
)
def create_draft(
    course_id: str,
    payload: DraftCreateRequest,
    db: DB,
    user: CurrentUser,
    store: PlanStore = Depends(get_store),
) -> PlanDraftOut:
    accessible_course(db, user, course_id)
    try:
        return store.create_draft(course_id, payload)
    except (PlanRuleViolation, PlanConflict) as exc:
        raise _to_http(exc) from exc


@router.get(
    "/api/plan-drafts/{draft_id}",
    response_model=PlanDraftOut,
    summary="读取计划草案",
)
def read_draft(
    draft_id: str,
    db: DB,
    user: CurrentUser,
    store: PlanStore = Depends(get_store),
) -> PlanDraftOut:
    _require_owned_draft(db, user, store, draft_id)
    try:
        return store.get_draft(draft_id)
    except (PlanConflict, PlanRuleViolation) as exc:
        raise _to_http(exc) from exc


@router.patch(
    "/api/plan-drafts/{draft_id}",
    response_model=PlanDraftOut,
    summary="编辑草案并按新输入重新生成，只提高 draftRevision",
)
def update_draft(
    draft_id: str,
    payload: DraftUpdateRequest,
    db: DB,
    user: CurrentUser,
    if_match: int = Header(alias="If-Match", description="草案当前的 draftRevision"),
    store: PlanStore = Depends(get_store),
) -> PlanDraftOut:
    _require_owned_draft(db, user, store, draft_id)
    try:
        return store.update_draft(draft_id, payload, if_match)
    except (PlanConflict, PlanRuleViolation) as exc:
        raise _to_http(exc) from exc


@router.post(
    "/api/plan-drafts/{draft_id}/confirm",
    response_model=ConfirmedPlanOut,
    status_code=status.HTTP_201_CREATED,
    summary="确认计划：草案变则 412，现行版本变则 409",
)
def confirm_draft(
    draft_id: str,
    payload: ConfirmRequest,
    db: DB,
    user: CurrentUser,
    if_match: int = Header(alias="If-Match", description="草案当前的 draftRevision"),
    store: PlanStore = Depends(get_store),
) -> ConfirmedPlanOut:
    _require_owned_draft(db, user, store, draft_id)
    try:
        result, _created = store.confirm(draft_id, payload, if_match)
        return result
    except (PlanConflict, PlanRuleViolation) as exc:
        raise _to_http(exc) from exc


@router.post(
    "/api/plan-drafts/{draft_id}/reject",
    response_model=PlanDraftOut,
    summary="拒绝草案：只在用计划不变，草案置为 rejected",
)
def reject_draft(
    draft_id: str,
    db: DB,
    user: CurrentUser,
    if_match: int = Header(alias="If-Match", description="草案当前的 draftRevision"),
    store: PlanStore = Depends(get_store),
) -> PlanDraftOut:
    _require_owned_draft(db, user, store, draft_id)
    try:
        return store.reject(draft_id, if_match)
    except (PlanConflict, PlanRuleViolation) as exc:
        raise _to_http(exc) from exc


@router.get(
    "/api/courses/{course_id}/active-plan",
    response_model=ActivePlanOut,
    summary="读取课程当前在用计划",
)
def read_active_plan(
    course_id: str,
    db: DB,
    user: CurrentUser,
    store: PlanStore = Depends(get_store),
    weekStart: date | None = None,
) -> ActivePlanOut:
    accessible_course(db, user, course_id)
    return store.get_active(course_id, weekStart)

@router.patch("/api/courses/{course_id}/active-plan/tasks", response_model=ActivePlanOut)
def edit_task(course_id: str, weekStart: date, payload: TaskEdit, db: DB, user: CurrentUser,
              store: PlanStore = Depends(get_store)):
    accessible_course(db, user, course_id)
    try:
        return store.edit_task(course_id, weekStart, payload)
    except (PlanRuleViolation, PlanConflict) as exc:
        raise _to_http(exc) from exc


@router.get("/api/courses/{course_id}/occupied-times")
def occupied_times(course_id: str, weekStart: date, db: DB, user: CurrentUser,
                   store: PlanStore = Depends(get_store)):
    accessible_course(db, user, course_id)
    return calendar_slots(store, weekStart, course_id)


@router.get("/api/planning/calendar")
def personal_calendar(weekStart: date, store: PlanStore = Depends(get_store)):
    return calendar_slots(store, weekStart)


def calendar_slots(store, week, exclude_course=None):
    slots = [dict(courseTitle=title, date=task.task_date, start=task.start, end=task.end, topic=task.topic)
             for title, plan in store.weekly_plans(week, exclude_course) for task in plan.result.tasks]
    return sorted(slots, key=lambda slot: (slot["date"], slot["start"], slot["courseTitle"]))
