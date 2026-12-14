"""Append a verified correction within the caller's transaction."""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..access import accessible_course
from ..models import Attempt, Event, Grade, Mistake, Practice, QuestionVersion, ReviewTask, User
from ..review.api import schedule_mistake
from ..review.progress import rebuild_open_task
from .grading import grade_question


def revise_grade(
    db: Session, *, user: str, attempt_id: str, corrected_version_id: str, expected_revision: int, reason: str,
) -> Grade:
    """Apply an already reviewed answer-key correction and leave the original receipt intact."""
    if not reason.strip():
        raise ValueError("A correction reason is required")
    db.get(User, user, with_for_update=True)
    attempt = db.get(Attempt, attempt_id)
    practice = db.get(Practice, attempt.practice_id) if attempt else None
    if practice is None or practice.user_id != user:
        raise ValueError("Attempt not found")
    accessible_course(db, user, practice.course_id)

    original = db.get(QuestionVersion, attempt.question_id)
    corrected = db.get(QuestionVersion, corrected_version_id)
    if (corrected is None or corrected.id == original.id or corrected.course_id != practice.course_id
            or corrected.root_version_id != original.question_key
            or corrected.knowledge_point != original.knowledge_point or corrected.kind != original.kind):
        raise ValueError("Correction must use a new version of the same question, course, topic and type")
    category, score, maximum = grade_question(corrected, attempt.answer, attempt.skipped)
    if category != "verified":
        raise ValueError("Correction must produce a verified objective grade")

    latest = db.scalar(select(Grade).where(Grade.attempt_id == attempt_id).order_by(Grade.revision.desc()).limit(1))
    if latest.revision != expected_revision:
        raise ValueError("Grade revision has changed")

    grade = Grade(attempt_id=attempt_id, revision=latest.revision + 1, category=category,
                  score=score, maximum=maximum)
    now = datetime.now(timezone.utc)
    payload = {
        "attemptId": attempt_id, "questionVersionId": original.id, "correctedQuestionVersionId": corrected.id,
        "revision": grade.revision, "reason": reason.strip(),
    }
    mistake = db.get(Mistake, attempt_id)
    if score < maximum and mistake is None:
        task = schedule_mistake(db, user, practice.course_id, original.knowledge_point, now)
        db.add(Mistake(attempt_id=attempt_id, review_id=task.id))
        payload["reviewTaskId"] = task.id
    elif score == maximum and mistake is not None:
        task = db.get(ReviewTask, mistake.review_id)
        db.delete(mistake)
        db.flush()
        if task.status == "open" and not _has_another_review_reason(db, task):
            task.status = "withdrawn"
            payload["withdrawnReviewTaskId"] = task.id

    db.add(grade)
    db.add(Event(user_id=user, course_id=practice.course_id, kind="gradeRevised", occurred_at=now, payload=payload))
    db.flush()
    if score == maximum and mistake is not None:
        rebuild_open_task(db, user, practice.course_id, original.knowledge_point)
        db.flush()
    return grade


def _has_another_review_reason(db: Session, task: ReviewTask) -> bool:
    if db.scalar(select(Mistake.attempt_id).where(Mistake.review_id == task.id).limit(1)) is not None:
        return True
    return db.scalar(select(Event.id).where(
        Event.user_id == task.user_id, Event.course_id == task.course_id,
        Event.kind == "reviewComplete", Event.payload["nextTaskId"].as_string() == task.id,
    ).limit(1)) is not None
