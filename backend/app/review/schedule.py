"""Date rules shared by live writes, draft previews and grade-correction replay."""
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import select

from ..models import Event, PlanDraftRow, PlanExam, PlanVersionRow, ReviewTask

SHANGHAI = ZoneInfo("Asia/Shanghai")
INTERVALS = (1, 3, 7, 14, 30)


@dataclass(frozen=True)
class ReviewDate:
    due: date
    state: Literal["check", "passed"] | None = None

    @property
    def exam_check(self):
        return self.state == "check"


def next_review(day: date, streak: int, exam: date | None, *,
                passed: bool = False, completed: bool = True) -> ReviewDate:
    """Keep a second chance before the exam, without creating a same-day review loop."""
    interval = INTERVALS[min(streak, len(INTERVALS) - 1)]
    regular = day + timedelta(days=interval)
    if not exam or exam <= day:
        return ReviewDate(regular)
    if passed or (completed and (exam - day).days == 1):
        # A regular follow-up can be after the exam, but not on the exam day.
        if regular == exam:
            regular += timedelta(days=1)
        return ReviewDate(regular, "passed" if passed else None)
    return on_exam_set(regular, day, exam)


def after_completion(day, streak, exam, state, independent):
    passed = streak > 0 and (state == "passed" or (state == "check" and independent))
    return next_review(day, streak, exam, passed=passed)


def course_exam(db, user, course):
    """The pinned date wins. Older confirmed plans predate the plan_exams table."""
    saved = db.get(PlanExam, (user, course))
    if saved:
        return saved.exam_date
    first = db.scalar(select(PlanDraftRow.payload["request"]["goal"]["exam_date"].as_string())
                      .join(PlanVersionRow, PlanVersionRow.draft_id == PlanDraftRow.id)
                      .where(PlanVersionRow.user_id == user, PlanVersionRow.course_id == course,
                             PlanDraftRow.user_id == user, PlanDraftRow.course_id == course)
                      .order_by(PlanVersionRow.id).limit(1))
    return date.fromisoformat(first) if first else None


def exam_limit(day: date, exam: date) -> date:
    return day + timedelta(days=(exam - day).days // 2)


def on_exam_set(due: date, day: date, exam: date) -> ReviewDate:
    """Cap a new interval or an existing task at the midpoint. Never postpone it."""
    if exam > day:
        limit = exam_limit(day, exam)
        if due > limit:
            return ReviewDate(limit, "check")
    return ReviewDate(due)


def adjust_open_reviews(db, user, course, exam, now):
    day = now.astimezone(SHANGHAI).date()
    if exam <= day:
        return
    tasks = db.scalars(select(ReviewTask).where(
        ReviewTask.user_id == user, ReviewTask.course_id == course,
        ReviewTask.status == "open", ReviewTask.exam_state.is_(None)))
    for task in tasks:
        adjusted = on_exam_set(task.due, day, exam)
        payload = {"taskId": task.id, "examDate": exam.isoformat()}
        if adjusted.exam_check:
            task.due, task.exam_state = adjusted.due, adjusted.state
            kind = "reviewExamAdjusted"
            payload["due"] = task.due.isoformat()
        else:
            # Removing a mistaken grade can undo a reset and restore a longer interval.
            kind = "reviewExamLimit"
            payload["limit"] = exam_limit(day, exam).isoformat()
        db.add(Event(user_id=user, course_id=course, occurred_at=now, kind=kind, payload=payload))
