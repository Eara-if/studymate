"""Per-user annotations on immutable question versions and short-answer attempts."""
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..auth.access import CurrentUser, DB, accessible_course
from ..models import Attempt, Event, Practice, QuestionVersion, ReviewTask, User
from ..review.api import new_task
from ..review.facts import weekly_facts
from ..review.progress import SHANGHAI, has_review_reason
from ..review.schedule import course_exam, next_review
from .flags import question_states

router = APIRouter(prefix="/api/practice", tags=["practice"])


def owned_attempt(db, user, attempt_id):
    db.get(User, user, with_for_update=True)
    attempt = db.get(Attempt, attempt_id)
    practice = db.get(Practice, attempt.practice_id) if attempt else None
    if not practice or practice.user_id != user:
        raise HTTPException(404, "作答不存在。")
    course = accessible_course(db, user, practice.course_id)
    q = db.get(QuestionVersion, attempt.question_id)
    if not q or q.course_id != course.id:
        raise HTTPException(404, "题目不可用。")
    return attempt, q


class Annotation(BaseModel):
    action: Literal["check", "report", "restore"]
    reason: str = Field(default="", max_length=500)


@router.put("/attempts/{attempt_id}/question")
def annotate(attempt_id: str, body: Annotation, db: DB, user: CurrentUser):
    attempt, q = owned_attempt(db, user, attempt_id)
    state = question_states(db, user, q.course_id, q.id).get(q.id, {})
    now = datetime.now(timezone.utc)
    payload = {"attemptId": attempt.id, "questionVersionId": q.id}
    if body.action == "check":
        if attempt.skipped or not (q.prompt or {}).get("source") or state.get("paused"):
            raise HTTPException(409, "请先完成作答并对照可用来源。")
        if state.get("checkedAt"):
            return state
        kind = "questionChecked"
        payload["checkedAt"] = now.isoformat()
        state.update(checkedAt=payload["checkedAt"], checkedBy=user)
    else:
        pause = body.action == "report"
        if pause and not body.reason.strip():
            raise HTTPException(422, "请说明题目或答案的问题。")
        if bool(state.get("paused")) == pause:
            return state
        kind = "questionReported" if pause else "questionRestored"
        if pause:
            payload["reason"] = body.reason.strip()
        state["paused"] = pause
        state["reportAttemptId"] = attempt_id if pause else None
    db.add(Event(user_id=user, course_id=q.course_id, occurred_at=now, kind=kind, payload=payload))
    db.commit()
    return state


class Assessment(BaseModel):
    value: Literal["掌握", "部分掌握", "需要复习"]
    revision: int = Field(ge=0)


@router.get("/assessments")
def assessments(courseId: str, db: DB, user: CurrentUser):
    accessible_course(db, user, courseId)
    # Include unanswered assessments so a learner can continue on another device.
    rows = db.execute(select(Attempt, QuestionVersion).select_from(Attempt).join(Practice)
                      .join(QuestionVersion, Attempt.question_id == QuestionVersion.id).where(
                          Practice.user_id == user, Practice.course_id == courseId,
                          QuestionVersion.course_id == courseId, QuestionVersion.kind == "short",
                          Attempt.skipped.is_(False)).order_by(Attempt.created_at.desc(), Attempt.id))
    latest = {p["attemptId"]: p for p in db.scalars(select(Event.payload).where(
        Event.user_id == user, Event.course_id == courseId, Event.kind == "shortAssessed").order_by(Event.id))}
    return [{"attemptId": a.id, "questionVersionId": q.id, "stem": (q.prompt or {}).get("stem"),
             "answer": a.answer, "revision": 0, "createdAt": a.created_at.replace(tzinfo=timezone.utc)
             if a.created_at.tzinfo is None else a.created_at, **latest.get(a.id, {})} for a, q in rows]


@router.put("/attempts/{attempt_id}/assessment")
def assess(attempt_id: str, body: Assessment, db: DB, user: CurrentUser):
    attempt, q = owned_attempt(db, user, attempt_id)
    if q.kind != "short" or attempt.skipped:
        raise HTTPException(422, "仅可自评已作答的简答题。")
    previous = db.scalar(select(Event.payload).where(
        Event.user_id == user, Event.course_id == q.course_id, Event.kind == "shortAssessed",
        Event.payload["attemptId"].as_string() == attempt_id).order_by(Event.id.desc()).limit(1)) or {}
    if previous.get("value") == body.value:
        return previous
    if body.revision != previous.get("revision", 0):
        raise HTTPException(409, "自评已在其他页面更新，请重新加载自评。")
    now = datetime.now(timezone.utc)
    payload = {"attemptId": attempt.id, "questionVersionId": q.id, "value": body.value,
               "revision": body.revision + 1, "assessedAt": now.isoformat()}
    if body.value == "需要复习":
        task = db.scalar(select(ReviewTask).where(
            ReviewTask.user_id == user, ReviewTask.course_id == q.course_id,
            ReviewTask.knowledge_point == q.knowledge_point, ReviewTask.status == "open"))
        if task is None:
            schedule = next_review(now.astimezone(SHANGHAI).date(), 0,
                                   course_exam(db, user, q.course_id), completed=False)
            task = new_task(db, user, q.course_id, q.knowledge_point, schedule)
        payload["reviewTaskId"] = task.id
    elif previous.get("reviewTaskId"):
        task = db.get(ReviewTask, previous["reviewTaskId"])
        if task.status == "open" and not has_review_reason(db, task, exclude=attempt_id):
            task.status = "withdrawn"
            payload["withdrawnReviewTaskId"] = task.id
    db.add(Event(user_id=user, course_id=q.course_id, occurred_at=now, kind="shortAssessed", payload=payload))
    db.commit()
    return payload


@router.get("/week")
def week(courseId: str, db: DB, user: CurrentUser):
    """Read-only current week for the course workspace. Does not publish a report or a plan."""
    today = datetime.now(SHANGHAI).date()
    facts = weekly_facts(db, user, courseId, today - timedelta(days=today.weekday()))
    attempts = facts.pop("attempts")
    reviews = facts.pop("reviews")
    initial = [a for a in attempts if not a["redoOf"]]

    def scores(category):
        rows = [a for a in initial if a["category"] == category]
        total = sum(a["score"] for a in rows)
        maximum = sum(a["maximum"] for a in rows)
        return {"earned": round(total, 3), "maximum": maximum,
                "percent": round(100 * total / maximum, 1) if maximum else None,
                "correct": sum(a["score"] == a["maximum"] for a in rows)}

    short = [a["selfAssessment"] for a in initial if a["category"] == "selfAssessment"]
    return {**facts, "verified": scores("verified"), "reference": scores("reference"),
            "assessments": {key: short.count(key) for key in ("掌握", "部分掌握", "需要复习")},
            "unassessed": short.count(None), "skipped": sum(a["category"] == "skipped" for a in initial),
            "redos": len(attempts) - len(initial), "due": len(reviews),
            "completed": sum(r["completedByWeekEnd"] for r in reviews)}
