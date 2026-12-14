from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from ..access import CurrentUser, DB, accessible_course
from ..models import Attempt, Practice, PracticeItem, QuestionVersion, ReviewTask

router = APIRouter(prefix="/api/practice", tags=["practice"])


@router.get("/preview")
def preview(courseId: str, db: DB, user: CurrentUser):
    accessible_course(db, user, courseId)
    practice = db.scalar(select(Practice).where(
        Practice.user_id == user, Practice.course_id == courseId).order_by(Practice.id).limit(1))
    if not practice:
        return {"practiceId": None, "questions": []}
    now = datetime.now(timezone.utc)
    recent = set(db.scalars(select(Attempt.question_id).where(
        Attempt.practice_id == practice.id, Attempt.created_at >= now - timedelta(days=1))))
    due = set(db.scalars(select(ReviewTask.knowledge_point).where(
        ReviewTask.course_id == courseId, ReviewTask.user_id == user, ReviewTask.status == "open",
        ReviewTask.due <= now.astimezone(ZoneInfo("Asia/Shanghai")).date())))
    candidates = db.scalars(select(QuestionVersion).join(PracticeItem).where(
        PracticeItem.practice_id == practice.id, QuestionVersion.course_id == courseId
    ).order_by(QuestionVersion.id))
    questions = []
    for q in candidates:
        if not q.prompt:
            continue
        prompt = q.prompt
        questions.append({"questionVersionId": q.id, "type": q.kind, "stem": prompt["stem"],
                          "options": prompt.get("options", []), "topic": prompt["topic"],
                          "source": prompt.get("source"), "verification": q.verification,
                          "recent": q.id in recent, "due": q.knowledge_point in due})
    questions.sort(key=lambda q: (not q["due"], q["recent"]))
    return {"practiceId": practice.id, "questions": questions}


@router.get("/attempts/{attempt_id}/feedback")
def feedback(attempt_id: str, db: DB, user: CurrentUser):
    attempt = db.get(Attempt, attempt_id)
    practice = db.get(Practice, attempt.practice_id) if attempt else None
    if not practice or practice.user_id != user:
        raise HTTPException(404, "Attempt not found")
    accessible_course(db, user, practice.course_id)
    question = db.get(QuestionVersion, attempt.question_id)
    return {"reference": None if attempt.skipped else question.answer}
