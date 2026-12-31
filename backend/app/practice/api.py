import json
from datetime import datetime, timezone
from hashlib import sha256
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from ..auth.access import CurrentUser, DB, accessible_course
from ..models import Attempt, Event, Grade, Mistake, Practice, PracticeItem, QuestionVersion, Receipt, User
from ..review.api import complete_review, schedule_mistake
from ..review.progress import recent_questions
from .preview import eligible, open_review
from .grading import grade_question
from .flags import question_states

router = APIRouter(prefix="/api/practice", tags=["practice"])


class Submission(BaseModel):
    courseId: str
    practiceId: str
    questionVersionId: str
    submissionId: str = Field(min_length=1, max_length=128)
    answer: str | list[str] | None = None
    skipped: bool = False
    redoOf: str | None = None
    reviewTaskId: str | None = None

    @model_validator(mode="after")
    def check_answer(self):
        if self.skipped == (self.answer is not None):
            raise ValueError("Provide an answer or mark the item skipped")
        return self


@router.post("/submissions")
def submit(body: Submission, db: DB, user: CurrentUser):
    # Serialize writes for the same user, including different submissions for one topic.
    db.get(User, user, with_for_update=True)
    # Preserve the digest of submissions made before reviewTaskId was introduced.
    fields = body.model_dump()
    if body.reviewTaskId is None:
        fields.pop("reviewTaskId")
    payload = json.dumps(fields, sort_keys=True, ensure_ascii=False)
    digest = sha256(payload.encode()).hexdigest()
    previous = db.get(Receipt, (user, body.submissionId))
    if previous and previous.digest != digest:
        raise HTTPException(409, "Submission ID already used")
    course = accessible_course(db, user, body.courseId)
    if previous:
        return previous.result

    practice = db.get(Practice, body.practiceId)
    question = db.get(QuestionVersion, body.questionVersionId)
    if (practice is None or practice.user_id != user or practice.course_id != course.id
            or question is None or question.course_id != course.id
            or db.get(PracticeItem, (practice.id, question.id)) is None):
        raise HTTPException(404, "Practice item not found")

    if question_states(db, user, course.id, question.id).get(question.id, {}).get("paused"):
        raise HTTPException(409, "此题已暂停，撤回纠错后可以继续提交。")

    if body.redoOf:
        original = db.get(Attempt, body.redoOf)
        if original is None or original.practice_id != practice.id or original.question_id != question.id:
            raise HTTPException(404, "Original attempt not found")

    now = datetime.now(timezone.utc)
    review = None
    if body.reviewTaskId is not None:
        review = open_review(db, user, course.id, body.reviewTaskId)
        if body.skipped or body.redoOf is not None or not eligible(
            question, review, recent_questions(db, user, course.id, now)
        ):
            raise HTTPException(409, "本题已不符合独立复习条件，请重新选题。")
    attempt_id = uuid4().hex
    category, score, maximum = grade_question(question, body.answer, body.skipped)
    result = {
        "submissionId": body.submissionId, "attemptId": attempt_id,
        "questionVersionId": question.id, "category": category,
        "score": score / maximum if maximum is not None else None,
        "maximum": 1 if maximum is not None else None, "redoOf": body.redoOf,
    }
    db.add(Attempt(id=attempt_id, practice_id=practice.id, question_id=question.id,
                   redo_of=body.redoOf, answer=body.answer, skipped=body.skipped, created_at=now))
    db.flush()
    db.add(Grade(attempt_id=attempt_id, revision=1, category=category, score=score, maximum=maximum))
    if category == "verified" and score < maximum:
        task = schedule_mistake(db, user, course.id, question.knowledge_point, now)
        db.add(Mistake(attempt_id=attempt_id, review_id=task.id))
        result["reviewTaskId"] = task.id
    db.add(Event(user_id=user, course_id=course.id, kind="attemptGraded", occurred_at=now, payload=result.copy()))
    if review is not None:
        # Persist the attempt event before the completion event. Retry returns the same pair.
        db.flush()
        review.completion_attempt = attempt_id
        streak = min(4, review.streak + 1) if score == maximum else 0
        _, following = complete_review(db, review, now, streak)
        result["nextReview"] = {"taskId": following.id, "due": following.due.isoformat(),
                                "streak": following.streak}
        if following.exam_state == "check":
            result["nextReview"]["examCheck"] = True
        if review.exam_state == "check" and following.exam_state == "passed":
            result["nextReview"]["examPassed"] = True
    db.add(Receipt(user_id=user, submission_id=body.submissionId, digest=digest, result=result))
    db.commit()
    return result
