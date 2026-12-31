from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from ..auth.access import CurrentUser, DB, accessible_course
from ..learning import diagnostics
from ..review.progress import recent_questions
from .grading import VERIFIED
from .flags import question_states
from ..models import Attempt, Practice, PracticeItem, QuestionVersion, ReviewTask

router = APIRouter(prefix="/api/practice", tags=["practice"])


def open_review(db, user, course, task_id):
    task = db.get(ReviewTask, task_id)
    if not task or task.user_id != user or task.course_id != course:
        raise HTTPException(404, "Review task not found")
    if task.status != "open":
        raise HTTPException(409, "复习任务已结束，请刷新列表。")
    return task


def eligible(question, task, recent):
    return (question.knowledge_point == task.knowledge_point and question.verification in VERIFIED
            and question.kind in {"single", "trueFalse", "multiple", "fill"}
            and question.question_key not in recent and bool(question.prompt))


@router.get("/preview")
def preview(courseId: str, db: DB, user: CurrentUser, reviewTaskId: str | None = None):
    accessible_course(db, user, courseId)
    task = open_review(db, user, courseId, reviewTaskId) if reviewTaskId is not None else None
    practice = db.scalar(select(Practice).where(
        Practice.user_id == user, Practice.course_id == courseId).order_by(Practice.id).limit(1))
    if not practice:
        return {"practiceId": None, "questions": []}
    now = datetime.now(timezone.utc)
    answered = recent_questions(db, user, courseId, now) if task else set()
    completed = dict(db.execute(select(Attempt.question_id, Attempt.id).where(
        Attempt.practice_id == practice.id, Attempt.skipped.is_(False)
    ).order_by(Attempt.created_at, Attempt.id)).all())
    recent = set(db.scalars(select(Attempt.question_id).where(
        Attempt.practice_id == practice.id, Attempt.created_at >= now - timedelta(days=1))))
    due = set(db.scalars(select(ReviewTask.knowledge_point).where(
        ReviewTask.course_id == courseId, ReviewTask.user_id == user, ReviewTask.status == "open",
        ReviewTask.due <= now.astimezone(ZoneInfo("Asia/Shanghai")).date())))
    candidates = db.scalars(select(QuestionVersion).join(PracticeItem).where(
        PracticeItem.practice_id == practice.id, QuestionVersion.course_id == courseId
    ).order_by(QuestionVersion.id))
    states = question_states(db, user, courseId)
    rates = {} if task else diagnostics(db, user, courseId, now)
    questions = []
    for q in candidates:
        state = states.get(q.id, {})
        if not q.prompt or (task and (state.get("paused") or not eligible(q, task, answered))):
            continue
        prompt = q.prompt
        questions.append({"questionVersionId": q.id, **state,
                          "blankCount": len(q.answer) if q.kind == "fill" and isinstance(q.answer, list) else 1,
                          "type": q.kind, "stem": prompt["stem"],
                          "options": prompt.get("options", []), "topic": prompt["topic"],
                          "mastery": rates.get(prompt["topic"]),
                          "source": prompt.get("source"), "verification": q.verification,
                          "completedAttemptId": completed.get(q.id), "recent": q.id in recent, "due": q.knowledge_point in due})
    questions.sort(key=lambda q: (not q["due"], q["recent"]))
    return {"practiceId": practice.id, "questions": questions[:1] if task else questions}


@router.get("/attempts/{attempt_id}/feedback")
def feedback(attempt_id: str, db: DB, user: CurrentUser):
    attempt = db.get(Attempt, attempt_id)
    practice = db.get(Practice, attempt.practice_id) if attempt else None
    if not practice or practice.user_id != user:
        raise HTTPException(404, "Attempt not found")
    accessible_course(db, user, practice.course_id)
    question = db.get(QuestionVersion, attempt.question_id)
    if attempt.skipped:
        return {"reference": None}
    result = {"reference": question.answer}
    if explanation := (question.prompt or {}).get("explanation"):
        result["explanation"] = explanation
    return result
