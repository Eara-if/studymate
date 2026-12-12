from datetime import date, datetime, timedelta, timezone
from typing import Literal
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from ..access import CurrentUser, DB, accessible_course
from ..models import Attempt, Event, Grade, Practice, QuestionVersion, ReviewTask, User

router = APIRouter(prefix="/api/reviews", tags=["review"])
SHANGHAI = ZoneInfo("Asia/Shanghai")


def new_task(db, user, course, topic, due, streak=0):
    task = ReviewTask(id=uuid4().hex, user_id=user, course_id=course, knowledge_point=topic,
                      original_due=due, due=due, status="open", streak=streak)
    db.add(task)
    db.flush()
    return task


def schedule_mistake(db, user, course, topic, now):
    due = now.astimezone(SHANGHAI).date() + timedelta(days=1)
    task = db.scalar(select(ReviewTask).where(
        ReviewTask.user_id == user, ReviewTask.course_id == course,
        ReviewTask.knowledge_point == topic, ReviewTask.status == "open",
    ))
    if task is None:
        return new_task(db, user, course, topic, due)
    task.due = min(task.due, due)
    task.streak = 0
    return task


def summary(task):
    return {"taskId": task.id, "courseId": task.course_id, "knowledgePoint": task.knowledge_point,
            "originalDue": task.original_due.isoformat(), "due": task.due.isoformat(),
            "status": task.status, "streak": task.streak}


@router.get("")
def list_reviews(db: DB, user: CurrentUser, courseId: str, dueOnly: bool = False):
    accessible_course(db, user, courseId)
    query = select(ReviewTask).where(ReviewTask.user_id == user, ReviewTask.course_id == courseId)
    if dueOnly:
        query = query.where(ReviewTask.status == "open", ReviewTask.due <= datetime.now(SHANGHAI).date())
    return [summary(task) for task in db.scalars(query.order_by(ReviewTask.due, ReviewTask.id))]


class ReviewAction(BaseModel):
    action: Literal["postpone", "ignore", "complete"]
    due: date | None = None
    attemptId: str | None = None


@router.post("/{task_id}/actions")
def act(task_id: str, body: ReviewAction, db: DB, user: CurrentUser):
    db.get(User, user, with_for_update=True)
    task = db.get(ReviewTask, task_id)
    if task is None or task.user_id != user:
        raise HTTPException(404, "Review task not found")
    accessible_course(db, user, task.course_id)
    now = datetime.now(timezone.utc)
    today = now.astimezone(SHANGHAI).date()
    if task.status != "open":
        if task.status == {"complete": "completed", "ignore": "ignored"}.get(body.action):
            return summary(task)
        raise HTTPException(409, "Review task is closed")

    data = {}
    if body.action == "postpone":
        due = body.due or today + timedelta(days=1)
        if not today < due <= today + timedelta(days=7):
            raise HTTPException(422, "New date must be within the next seven days")
        task.due = due
    elif body.action == "ignore":
        task.status = "ignored"
    else:
        streak = task.streak
        if body.attemptId:
            attempt = db.get(Attempt, body.attemptId)
            practice = db.get(Practice, attempt.practice_id) if attempt else None
            question = db.get(QuestionVersion, attempt.question_id) if attempt else None
            if (practice is None or practice.user_id != user or practice.course_id != task.course_id
                    or question.knowledge_point != task.knowledge_point):
                raise HTTPException(404, "Review attempt not found")
            grade = db.scalar(select(Grade).where(Grade.attempt_id == attempt.id).order_by(Grade.revision.desc()).limit(1))
            if grade.category == "verified" and grade.score == 1 and attempt.redo_of is None:
                if db.scalar(select(ReviewTask.id).where(ReviewTask.completion_attempt == attempt.id)):
                    raise HTTPException(409, "Attempt already counted")
                task.completion_attempt = attempt.id
                streak = min(streak + 1, 4)
            elif grade.category == "verified" and grade.score == 0:
                streak = 0
        task.status = "completed"
        db.flush()
        following = new_task(db, user, task.course_id, task.knowledge_point,
                             today + timedelta(days=(1, 3, 7, 14, 30)[streak]), streak)
        data["nextTaskId"] = following.id
        data["reviewedOnly"] = task.completion_attempt is None

    result = summary(task)
    db.add(Event(user_id=user, course_id=task.course_id, occurred_at=now,
                 kind="review" + body.action.title(), payload={**result, **data}))
    db.commit()
    return result
