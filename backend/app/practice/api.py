import json
from datetime import datetime, timezone
from hashlib import sha256
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from ..access import CurrentUser, DB, accessible_course
from ..models import Attempt, Event, Grade, Mistake, Practice, PracticeItem, QuestionVersion, Receipt, User
from ..review.api import schedule_mistake

router = APIRouter(prefix="/api/practice", tags=["practice"])


class Submission(BaseModel):
    courseId: str
    practiceId: str
    questionVersionId: str
    submissionId: str = Field(min_length=1, max_length=128)
    answer: str | list[str] | None = None
    skipped: bool = False
    redoOf: str | None = None

    @model_validator(mode="after")
    def check_answer(self):
        if self.skipped == (self.answer is not None):
            raise ValueError("Provide an answer or mark the item skipped")
        return self


@router.post("/submissions")
def submit(body: Submission, db: DB, user: CurrentUser):
    # Serialize writes for the same user, including different submissions for one topic.
    db.get(User, user, with_for_update=True)
    payload = json.dumps(body.model_dump(), sort_keys=True, ensure_ascii=False)
    digest = sha256(payload.encode()).hexdigest()
    previous = db.get(Receipt, (user, body.submissionId))
    if previous:
        if previous.digest != digest:
            raise HTTPException(409, "Submission ID already used")
        return previous.result

    course = accessible_course(db, user, body.courseId)
    practice = db.get(Practice, body.practiceId)
    question = db.get(QuestionVersion, body.questionVersionId)
    if (practice is None or practice.user_id != user or practice.course_id != course.id
            or question is None or question.course_id != course.id
            or db.get(PracticeItem, (practice.id, question.id)) is None):
        raise HTTPException(404, "Practice item not found")

    if body.redoOf:
        original = db.get(Attempt, body.redoOf)
        if original is None or original.practice_id != practice.id or original.question_id != question.id:
            raise HTTPException(404, "Original attempt not found")

    now = datetime.now(timezone.utc)
    attempt_id = uuid4().hex
    category, score, maximum = grade(question, body)
    result = {
        "submissionId": body.submissionId, "attemptId": attempt_id,
        "questionVersionId": question.id, "category": category,
        "score": score, "maximum": maximum, "redoOf": body.redoOf,
    }
    db.add(Attempt(id=attempt_id, practice_id=practice.id, question_id=question.id,
                   redo_of=body.redoOf, answer=body.answer, skipped=body.skipped, created_at=now))
    db.flush()
    db.add(Grade(attempt_id=attempt_id, revision=1, category=category, score=score, maximum=maximum))
    if category == "verified" and score == 0:
        task = schedule_mistake(db, user, course.id, question.knowledge_point, now)
        db.add(Mistake(attempt_id=attempt_id, review_id=task.id))
        result["reviewTaskId"] = task.id
    db.add(Receipt(user_id=user, submission_id=body.submissionId, digest=digest, result=result))
    db.add(Event(user_id=user, course_id=course.id, kind="attemptGraded", occurred_at=now, payload=result))
    db.commit()
    return result


def grade(question: QuestionVersion, body: Submission):
    if body.skipped:
        return "skipped", None, None
    if question.kind == "short":
        return "selfAssessment", None, None
    answer = body.answer
    expected = question.answer
    if isinstance(expected, list) != isinstance(answer, list):
        raise HTTPException(422, "Answer shape does not match question")
    if question.kind == "multiple" and isinstance(answer, list):
        correct = sorted(answer) == sorted(expected)
    else:
        correct = answer == expected
    return ("verified" if question.verification == "verified" else "reference"), int(correct), 1
