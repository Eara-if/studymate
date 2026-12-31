from datetime import date, datetime, timedelta, timezone
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from ..auth.access import CurrentUser, DB, accessible_course
from ..models import Attempt, Event, Grade, Practice, QuestionVersion, ReviewTask, User
from ..practice.flags import question_states
from .progress import can_advance
from .schedule import SHANGHAI, ReviewDate, after_completion, course_exam, next_review, on_exam_set

router = APIRouter(prefix="/api/reviews", tags=["review"])


def new_task(db, user, course, topic, schedule: ReviewDate, streak=0):
    task = ReviewTask(id=uuid4().hex, user_id=user, course_id=course, knowledge_point=topic,
                      original_due=schedule.due, due=schedule.due, status="open", streak=streak,
                      exam_state=schedule.state)
    db.add(task)
    db.flush()
    return task


def schedule_mistake(db, user, course, topic, now):
    schedule = next_review(now.astimezone(SHANGHAI).date(), 0, course_exam(db, user, course), completed=False)
    task = db.scalar(select(ReviewTask).where(
        ReviewTask.user_id == user, ReviewTask.course_id == course,
        ReviewTask.knowledge_point == topic, ReviewTask.status == "open",
    ))
    if task is None:
        return new_task(db, user, course, topic, schedule)
    task.due = min(task.due, schedule.due)
    task.exam_state = schedule.state
    task.streak = 0
    return task


def summary(task, *, exam=None, preview=None):
    schedule = preview or ReviewDate(task.due, task.exam_state)
    result = {"taskId": task.id, "courseId": task.course_id, "knowledgePoint": task.knowledge_point,
              "originalDue": task.original_due.isoformat(), "due": schedule.due.isoformat(),
              "status": task.status, "streak": task.streak}
    if task.status == "open" and exam and schedule.due < exam:
        result.update(examDate=exam.isoformat(), examCheck=schedule.exam_check)
    if task.status == "completed":
        result["reviewedOnly"] = task.completion_attempt is None
    return result


@router.get("")
def list_reviews(db: DB, user: CurrentUser, courseId: str, dueOnly: bool = False,
                 weekStart: date | None = None, examDate: date | None = None):
    accessible_course(db, user, courseId)
    if weekStart and (weekStart.weekday() != 0 or dueOnly):
        raise HTTPException(422, "计划周须从周一开始，不能与仅查今日到期同时使用。")
    if examDate and not weekStart:
        raise HTTPException(422, "预览考前任务时请指定计划周。")
    today = datetime.now(SHANGHAI).date()
    saved = course_exam(db, user, courseId)
    exam = saved or examDate
    if exam and exam <= today:
        exam = None
    query = select(ReviewTask).where(
        ReviewTask.user_id == user, ReviewTask.course_id == courseId, ReviewTask.status != "withdrawn",
    )
    if weekStart:
        # Preview a first exam without pinning it or modifying the learner's task list.
        rows = []
        for task in db.scalars(query.where(ReviewTask.status == "open")):
            schedule = (on_exam_set(task.due, today, exam) if exam and not saved
                        else ReviewDate(task.due, task.exam_state))
            if (schedule.due - weekStart).days < 7 and (not exam or schedule.due < exam):
                rows.append(summary(task, exam=exam, preview=schedule))
        return sorted(rows, key=lambda row: (row["due"], row["taskId"]))
    if dueOnly:
        query = query.where(ReviewTask.status == "open", ReviewTask.due <= today)
    return [summary(task, exam=exam) for task in db.scalars(query.order_by(ReviewTask.due, ReviewTask.id))]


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

    if body.action == "postpone":
        due = body.due or max(task.due, today) + timedelta(days=1)
        exam = course_exam(db, user, task.course_id)
        if exam and today < exam and task.due < exam <= due:
            raise HTTPException(422, "考前复习最迟可推迟到考核前一天。")
        if not today < due <= today + timedelta(days=7):
            raise HTTPException(422, "New date must be within the next seven days")
        if due < task.due:
            raise HTTPException(422, "New date cannot precede the scheduled date")
        if due == task.due:
            return summary(task)
        task.due = due
    elif body.action == "ignore":
        task.status = "ignored"
    else:
        streak = task.streak
        if body.attemptId:
            attempt = db.get(Attempt, body.attemptId)
            practice = db.get(Practice, attempt.practice_id) if attempt else None
            question = db.get(QuestionVersion, attempt.question_id) if attempt else None
            if (practice is None or question is None or practice.user_id != user or practice.course_id != task.course_id
                    or question.knowledge_point != task.knowledge_point):
                raise HTTPException(404, "Review attempt not found")
            if question_states(db, user, task.course_id, question.id).get(question.id, {}).get("paused"):
                raise HTTPException(409, "暂停的题目不能用于复习。")
            grade = db.scalar(select(Grade).where(Grade.attempt_id == attempt.id).order_by(Grade.revision.desc()).limit(1))
            if grade is None:
                raise HTTPException(404, "Review attempt not found")
            if grade.category == "verified" and grade.score == grade.maximum and attempt.redo_of is None:
                if db.scalar(select(ReviewTask.id).where(ReviewTask.completion_attempt == attempt.id)):
                    raise HTTPException(409, "Attempt already counted")
                if can_advance(db, task, attempt, question):
                    task.completion_attempt = attempt.id
                    streak = min(streak + 1, 4)
            elif grade.category == "verified" and grade.score < grade.maximum:
                streak = 0
        result, _ = complete_review(db, task, now, streak)
        db.commit()
        return result

    result = summary(task)
    db.add(Event(user_id=user, course_id=task.course_id, occurred_at=now,
                 kind="review" + body.action.title(), payload=result))
    db.commit()
    return result


def complete_review(db, task, now, streak):
    """Close and reschedule inside the caller's transaction, under the user's lock."""
    task.status = "completed"
    db.flush()
    day = now.astimezone(SHANGHAI).date()
    exam = course_exam(db, task.user_id, task.course_id)
    schedule = after_completion(day, streak, exam, task.exam_state, task.completion_attempt is not None)
    following = new_task(db, task.user_id, task.course_id, task.knowledge_point, schedule, streak)
    result = summary(task)
    payload = {**result, "nextTaskId": following.id}
    if exam and exam > day:
        payload["examDate"] = exam.isoformat()
    db.add(Event(user_id=task.user_id, course_id=task.course_id, occurred_at=now,
                 kind="reviewComplete", payload=payload))
    return result, following
