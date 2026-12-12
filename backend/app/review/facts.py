"""Versioned practice and review inputs for the weekly-report aggregator."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..access import accessible_course
from ..models import Attempt, Event, Grade, Practice, ReviewTask

SHANGHAI = ZoneInfo("Asia/Shanghai")


def weekly_facts(db: Session, user: str, course_id: str, week_start: date) -> dict:
    """Read one Beijing week, retaining grade revisions and the original due dates."""
    accessible_course(db, user, course_id)
    if week_start.weekday() != 0:
        raise ValueError("week_start must be a Monday")
    end_date = week_start + timedelta(days=7)
    start = datetime.combine(week_start, time.min, SHANGHAI).astimezone(timezone.utc)
    end = datetime.combine(end_date, time.min, SHANGHAI).astimezone(timezone.utc)
    # Bound all reads by the same event watermark so a later write can trigger a new snapshot.
    events = list(db.scalars(select(Event).where(
        Event.user_id == user, Event.course_id == course_id,
    ).order_by(Event.id)))
    grades_by_attempt = {}
    review_ids = set()
    review_actions = []
    for event in events:
        if event.kind == "attemptGraded":
            grades_by_attempt[event.payload["attemptId"]] = event.payload.get("revision", 1)
            if "reviewTaskId" in event.payload:
                review_ids.add(event.payload["reviewTaskId"])
        elif event.kind in ("reviewComplete", "reviewPostpone", "reviewIgnore"):
            review_actions.append(event)
            if "nextTaskId" in event.payload:
                review_ids.add(event.payload["nextTaskId"])

    attempts = db.execute(select(Attempt, Grade).join(Grade).join(Practice).where(
        Practice.user_id == user, Practice.course_id == course_id,
        Attempt.created_at >= start, Attempt.created_at < end,
        Attempt.id.in_(grades_by_attempt),
    ).order_by(Attempt.created_at, Attempt.id)).all()
    tasks = db.scalars(select(ReviewTask).where(
        ReviewTask.user_id == user, ReviewTask.course_id == course_id,
        ReviewTask.original_due >= week_start, ReviewTask.original_due < end_date,
        ReviewTask.id.in_(review_ids),
    ).order_by(ReviewTask.original_due, ReviewTask.id)).all()
    completed = {
        event.payload["taskId"] for event in review_actions
        if event.kind == "reviewComplete"
        and _aware(event.occurred_at) < end
    }
    return {
        "courseId": course_id,
        "weekStart": week_start.isoformat(),
        "weekEnd": (end_date - timedelta(days=1)).isoformat(),
        "dataRevision": events[-1].id if events else 0,
        "ruleVersion": "if04-facts-v1",
        "attempts": [
            {"attemptId": attempt.id, "questionVersionId": attempt.question_id,
             "redoOf": attempt.redo_of, "category": grade.category, "revision": grade.revision,
             "score": grade.score, "maximum": grade.maximum}
            for attempt, grade in attempts if grade.revision == grades_by_attempt[attempt.id]
        ],
        "reviews": [
            {"taskId": task.id, "originalDue": task.original_due.isoformat(),
             "completedByWeekEnd": task.id in completed}
            for task in tasks
        ],
    }


def _aware(value: datetime) -> datetime:
    # SQLite test databases return timezone-aware columns without timezone metadata.
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
