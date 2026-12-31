from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select

from ..auth.access import CurrentUser, DB, accessible_course
from ..models import ReviewTask
from ..planning.models import MAX_WEEKLY_MINUTES, ContentItem, DraftCreateRequest, PlanDraftOut, PlanRuleViolation, ReviewDemand
from ..planning.models import PlanConflict
from ..planning.store import PlanStore, get_store
from .aggregation import SHANGHAI, WEEK
from .models import PlanSuggestion, WeeklySnapshot
from .service import capture_week, overall_week, plan_suggestion, read_snapshot

router = APIRouter(prefix="/api/reports", tags=["reports"])


def report_week(weekStart: date | None) -> date:
    today = datetime.now(SHANGHAI).date()
    week = weekStart or date.fromordinal(today.toordinal() - today.weekday())
    if week.weekday() != 0 or week < date.min + WEEK * 5 or week > today:
        raise HTTPException(422, "weekStart must be a current or past Monday in Asia/Shanghai")
    return week


@router.get("/overview")
def weekly_overview(db: DB, user: CurrentUser, response: Response, weekStart: date | None = None):
    response.headers["Cache-Control"] = "private, no-store"
    return overall_week(db, user, report_week(weekStart))


@router.get("/weekly", response_model=WeeklySnapshot)
def weekly_report(courseId: str, db: DB, user: CurrentUser, response: Response,
                  weekStart: date | None = None) -> WeeklySnapshot:
    week = report_week(weekStart)
    response.headers["Cache-Control"] = "private, no-store"
    return capture_week(db, user, courseId, week)


@router.get("/weekly/{aggregate_id}", response_model=WeeklySnapshot)
def historical_report(aggregate_id: str, db: DB, user: CurrentUser, response: Response) -> WeeklySnapshot:
    response.headers["Cache-Control"] = "private, no-store"
    return read_snapshot(db, user, aggregate_id)


@router.get("/weekly/{aggregate_id}/plan-suggestion", response_model=PlanSuggestion)
def suggested_plan(aggregate_id: str, db: DB, user: CurrentUser, response: Response,
                   weeklyBudgetMinutes: Annotated[int, Query(ge=0, le=MAX_WEEKLY_MINUTES)]) -> PlanSuggestion:
    response.headers["Cache-Control"] = "private, no-store"
    return plan_suggestion(read_snapshot(db, user, aggregate_id), weeklyBudgetMinutes)


@router.post("/weekly/{aggregate_id}/plan-draft", response_model=PlanDraftOut, status_code=201)
def create_plan_draft(aggregate_id: str, baseline: DraftCreateRequest, db: DB, user: CurrentUser,
                      store: Annotated[PlanStore, Depends(get_store)]) -> PlanDraftOut:
    snapshot = read_snapshot(db, user, aggregate_id)
    course = accessible_course(db, user, snapshot.course_id)
    suggestion = plan_suggestion(snapshot, baseline.goal.capacity_minutes)
    if baseline.week_start != suggestion.week_start:
        raise HTTPException(422, "Plan week must follow the report week")

    reviews = list(baseline.review_demands)
    contents = list(baseline.content_items)
    task_ids = {item.task_id for item in reviews}
    topics = {item.topic for item in contents}
    # A report keeps the original due week. An accelerated task can now be
    # due much earlier, or already completed since the snapshot was taken.
    suggested = [item.task_id for item in suggestion.adjustments if item.kind == "review"]
    current = dict(db.execute(select(ReviewTask.id, ReviewTask.due).where(
        ReviewTask.id.in_(suggested), ReviewTask.user_id == user, ReviewTask.course_id == course.id,
        ReviewTask.status == "open")).all()) if suggested else {}
    for item in suggestion.adjustments:
        if item.kind == "review" and item.task_id and item.original_due:
            if item.task_id not in task_ids and item.task_id in current:
                reviews.append(ReviewDemand(task_id=item.task_id, topic=item.topic,
                                            due_date=current[item.task_id], original_due_date=item.original_due,
                                            estimated_minutes=item.minutes))
        elif item.topic not in topics:
            contents.append(ContentItem(topic=item.topic, kind="weak", estimated_minutes=item.minutes))
    payload = baseline.model_copy(update={
        "review_demands": reviews, "content_items": contents,
        "data_revision": f"{snapshot.data_revision}:{snapshot.aggregate_id}",
    })
    try:
        return store.create_draft(course.id, payload)
    except PlanConflict as exc:
        raise HTTPException(exc.status_code, detail=exc.detail()) from exc
    except PlanRuleViolation as exc:
        raise HTTPException(422, detail=exc.detail()) from exc
