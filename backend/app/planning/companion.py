"""Private companion dashboard. Only confirmed, current plan versions are actionable."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, StrictBool
from sqlalchemy import func, select

from ..auth.access import DB, CurrentUser, courses
from ..models import CompanionVisit, Event, PlanCheck, PlanVersionRow, PlanDraftRow, ReviewTask
from ..review.progress import SHANGHAI
from .store import Draft, PlanStore

router = APIRouter(prefix="/api/companion", tags=["planning"])


def today():
    return datetime.now(SHANGHAI).date()


@router.post("/visit")
def visit(db: DB, user: CurrentUser):
    day = today()
    PlanStore(db, user)._lock()
    row = db.get(CompanionVisit, user)
    gap = (day - row.last_day).days if row else 0
    if row is None:
        db.add(CompanionVisit(user_id=user, last_day=day))
    elif gap > 0:
        row.last_day = day
    db.commit()
    return {"gap": max(gap, 0), "day": day}


def completions_today(db, user, day):
    # Count actions even if a newer plan was confirmed later that day.
    checks = db.scalar(select(func.count()).select_from(PlanCheck).join(PlanVersionRow)
                       .where(PlanVersionRow.user_id == user, PlanCheck.studied_on == day))
    start = datetime.combine(day, datetime.min.time(), SHANGHAI).astimezone(timezone.utc)
    reviews = db.scalar(select(func.count()).select_from(Event).where(
        Event.user_id == user, Event.kind == "reviewComplete",
        Event.occurred_at >= start, Event.occurred_at < start + timedelta(days=1)))
    return checks + reviews


def streak(db, user, day):
    days = set(db.scalars(select(PlanCheck.studied_on).join(PlanVersionRow)
                          .where(PlanVersionRow.user_id == user).distinct()))
    times = db.scalars(select(Event.occurred_at).where(
        Event.user_id == user, Event.kind.in_(("attemptGraded", "reviewComplete", "shortAssessed"))))
    for at in times:
        if not at.tzinfo:
            at = at.replace(tzinfo=timezone.utc)
        days.add(at.astimezone(SHANGHAI).date())
    cursor = day if day in days else day - timedelta(days=1)
    count = 0
    while cursor in days:
        count += 1
        cursor -= timedelta(days=1)
    return count


@router.get("")
def summary(db: DB, user: CurrentUser, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    day = today()
    selected = {c["courseId"]: c["title"] for c in courses(db, user) if c["selected"]}
    latest = select(func.max(PlanVersionRow.id)).join(PlanDraftRow, PlanDraftRow.id == PlanVersionRow.draft_id).where(
        PlanVersionRow.user_id == user, PlanVersionRow.course_id.in_(selected)
    ).group_by(PlanVersionRow.course_id, PlanDraftRow.payload["request"]["week_start"].as_string())
    plans = db.execute(select(PlanVersionRow, PlanDraftRow.payload)
                       .join(PlanDraftRow, PlanDraftRow.id == PlanVersionRow.draft_id)
                       .where(PlanVersionRow.id.in_(latest), PlanDraftRow.user_id == user)).all()
    checked = set(db.execute(select(PlanCheck.version_id, PlanCheck.position)
                             .where(PlanCheck.version_id.in_([v.id for v, _ in plans]))))
    reviews = {r.id: r for r in db.scalars(select(ReviewTask).where(
        ReviewTask.user_id == user, ReviewTask.course_id.in_(selected)))}
    due = {}
    for r in reviews.values():
        if r.status == "open" and r.due <= day:
            due[r.course_id] = due.get(r.course_id, 0) + 1
    items = []
    exams = []
    for version, payload in plans:
        draft = Draft.model_validate(payload)
        deadlines = {r.task_id: r.due_date for r in draft.request.review_demands}
        cid = version.course_id
        exam = draft.request.goal.exam_date
        if exam >= day and not any(e["courseId"] == cid for e in exams):
            exams.append({"courseId": cid, "date": exam})
        for index, task in enumerate(draft.result.tasks):
            linked = reviews.get(task.task_id) if task.kind == "review" else None
            if linked and linked.course_id != cid:
                linked = None
            state = "done" if (version.id, index) in checked else "pending"
            if linked:
                if linked.status == "completed":
                    state = "done"
                elif linked.status != "open" or linked.due > deadlines.get(task.task_id, task.task_date):
                    state = "inactive"
            items.append({"courseId": cid, "version": version.id, "index": index,
                          "date": task.task_date, "start": task.start, "end": task.end,
                          "activity": "review" if task.kind == "review" else "exercise" if task.kind == "practice" else task.activity,
                          "topic": task.topic, "state": state, "linked": bool(linked)})
    return {"userId": user, "day": day, "courses": selected, "tasks": items,
            "completedToday": completions_today(db, user, day),
            "due": due, "exams": exams, "streak": streak(db, user, day)}


class Check(BaseModel):
    done: StrictBool


@router.put("/tasks/{version}/{index}")
def check(version: int, index: int, body: Check, db: DB, user: CurrentUser):
    store = PlanStore(db, user)
    store._lock()
    row = db.get(PlanVersionRow, version)
    if not row or row.user_id != user or not any(
            c["courseId"] == row.course_id and c["selected"] for c in courses(db, user)):
        raise HTTPException(404, "计划不可用")
    draft = Draft.model_validate(store._row(row.draft_id).payload)
    if store._active(row.course_id, draft.request.week_start).id != version:
        raise HTTPException(409, "计划已更新，请刷新")
    tasks = draft.result.tasks
    if not 0 <= index < len(tasks):
        raise HTTPException(404, "任务不存在")
    task = tasks[index]
    if task.kind == "review" and db.scalar(select(ReviewTask.id).where(
            ReviewTask.id == task.task_id, ReviewTask.user_id == user, ReviewTask.course_id == row.course_id)):
        raise HTTPException(409, "请到错题复习中完成关联任务")
    mark = db.get(PlanCheck, (version, index))
    if body.done and not mark:
        db.add(PlanCheck(version_id=version, position=index, studied_on=today()))
    elif not body.done and mark:
        db.delete(mark)
    db.commit()
    return {"done": body.done}
