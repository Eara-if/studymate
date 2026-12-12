"""IF01 的 HTTP 入口：草案生成、编辑与确认，以及活动计划查询。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, status

from .models import (
    ActivePlanOut,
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


@router.post(
    "/api/courses/{course_id}/plan-drafts",
    response_model=PlanDraftOut,
    status_code=status.HTTP_201_CREATED,
    summary="按目标与可用时段生成计划草案",
)
def create_draft(
    course_id: str,
    payload: DraftCreateRequest,
    store: PlanStore = Depends(get_store),
) -> PlanDraftOut:
    try:
        return store.create_draft(course_id, payload)
    except PlanRuleViolation as exc:
        raise _to_http(exc) from exc


@router.get(
    "/api/plan-drafts/{draft_id}",
    response_model=PlanDraftOut,
    summary="读取计划草案",
)
def read_draft(draft_id: str, store: PlanStore = Depends(get_store)) -> PlanDraftOut:
    try:
        return store.get_draft(draft_id)
    except PlanConflict as exc:
        raise _to_http(exc) from exc


@router.patch(
    "/api/plan-drafts/{draft_id}",
    response_model=PlanDraftOut,
    summary="编辑草案并按新输入重新生成，只提高 draftRevision",
)
def update_draft(
    draft_id: str,
    payload: DraftUpdateRequest,
    if_match: int = Header(alias="If-Match", description="草案当前的 draftRevision"),
    store: PlanStore = Depends(get_store),
) -> PlanDraftOut:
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
    if_match: int = Header(alias="If-Match", description="草案当前的 draftRevision"),
    store: PlanStore = Depends(get_store),
) -> ConfirmedPlanOut:
    try:
        result, _created = store.confirm(draft_id, payload, if_match)
        return result
    except PlanConflict as exc:
        raise _to_http(exc) from exc


@router.post(
    "/api/plan-drafts/{draft_id}/reject",
    response_model=PlanDraftOut,
    summary="拒绝草案：只在用计划不变，草案置为 rejected",
)
def reject_draft(
    draft_id: str,
    if_match: int = Header(alias="If-Match", description="草案当前的 draftRevision"),
    store: PlanStore = Depends(get_store),
) -> PlanDraftOut:
    try:
        return store.reject(draft_id, if_match)
    except PlanConflict as exc:
        raise _to_http(exc) from exc


@router.get(
    "/api/courses/{course_id}/active-plan",
    response_model=ActivePlanOut,
    summary="读取课程当前在用计划",
)
def read_active_plan(
    course_id: str, store: PlanStore = Depends(get_store)
) -> ActivePlanOut:
    return store.get_active(course_id)
