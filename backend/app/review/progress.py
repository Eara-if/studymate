"""Review eligibility and reconstruction after an answer-key correction."""
from datetime import date, timedelta, timezone

from sqlalchemy import func, select

from ..models import Attempt, Event, Mistake, Practice, QuestionVersion, ReviewTask
from .schedule import SHANGHAI, ReviewDate, after_completion, course_exam, next_review


def recent_questions(db, user, course, now, *, exclude=None):
    query = select(func.coalesce(QuestionVersion.root_version_id, QuestionVersion.id)).select_from(
        Attempt
    ).join(Practice).join(QuestionVersion, Attempt.question_id == QuestionVersion.id).where(
        Practice.user_id == user, Practice.course_id == course, Attempt.skipped.is_(False),
        Attempt.created_at > now - timedelta(days=1), Attempt.created_at <= now,
    )
    if exclude is not None:
        query = query.where(Attempt.id != exclude)
    return set(db.scalars(query))


def can_advance(db, task, attempt, question):
    # A merged mistake resets the cut-off. Ignore its old event after a correction.
    events = select(Event.id).where(Event.user_id == task.user_id, Event.course_id == task.course_id)
    created = db.scalar(events.where(
        (Event.payload["reviewTaskId"].as_string() == task.id)
        | (Event.payload["nextTaskId"].as_string() == task.id),
    ).order_by(Event.id).limit(1))
    latest_reset = db.scalar(events.where(
        Event.payload["reviewTaskId"].as_string() == task.id,
        Event.payload["attemptId"].as_string().in_(
            select(Mistake.attempt_id).where(Mistake.review_id == task.id)),
    ).order_by(Event.id.desc()).limit(1))
    submitted = db.scalar(events.where(
        Event.kind == "attemptGraded", Event.payload["attemptId"].as_string() == attempt.id,
    ).limit(1))
    return (created is not None and submitted is not None and submitted > (latest_reset or created)
            and question.question_key not in recent_questions(
                db, task.user_id, task.course_id, attempt.created_at, exclude=attempt.id))


def rebuild_open_task(db, user, course, topic):
    """Replay effective mistakes, completions and postponements without editing past receipts."""
    tasks = {t.id: t for t in db.scalars(select(ReviewTask).where(
        ReviewTask.user_id == user, ReviewTask.course_id == course, ReviewTask.knowledge_point == topic))}
    active = next((t for t in tasks.values() if t.status == "open"), None)
    if active is None:
        return
    mistakes = dict(db.execute(select(Mistake.attempt_id, Mistake.review_id).where(
        Mistake.review_id.in_(tasks))).all())
    events = db.scalars(select(Event).where(
        Event.user_id == user, Event.course_id == course,
        Event.kind.in_(("attemptGraded", "gradeRevised", "aiMistake", "reviewComplete",
                        "reviewPostpone", "reviewExamAdjusted")),
    ).order_by(Event.id))
    exam = course_exam(db, user, course)
    streaks = {}
    schedules = {key: ReviewDate(task.original_due) for key, task in tasks.items()}
    for event in events:
        payload = event.payload
        instant = event.occurred_at
        if instant.tzinfo is None:
            instant = instant.replace(tzinfo=timezone.utc)
        day = instant.astimezone(SHANGHAI).date()
        if event.kind == "reviewComplete" and payload["taskId"] in tasks:
            previous = tasks[payload["taskId"]]
            streak = streaks.get(previous.id, 0)
            independent = previous.completion_attempt is not None and previous.completion_attempt not in mistakes
            if previous.completion_attempt in mistakes:
                streak = 0
            elif independent:
                streak = min(4, streak + 1)
            streaks[payload["nextTaskId"]] = streak
            # Older completions precede the exam constraint. A later adjustment has its own event.
            at_completion = date.fromisoformat(payload["examDate"]) if payload.get("examDate") else None
            schedules[payload["nextTaskId"]] = after_completion(
                day, streak, at_completion, schedules[previous.id].state, independent)
        elif event.kind in ("reviewPostpone", "reviewExamAdjusted") and payload["taskId"] in tasks:
            key = payload["taskId"]
            due = date.fromisoformat(payload["due"])
            if event.kind == "reviewExamAdjusted":
                # The adjustment was made once when the exam was pinned. Never
                # slide it forward, or delay an even earlier corrected mistake.
                if due <= schedules[key].due:
                    schedules[key] = ReviewDate(due, "check")
            else:
                schedules[key] = ReviewDate(due, schedules[key].state)
        elif event.kind in ("attemptGraded", "gradeRevised", "aiMistake"):
            key = payload.get("taskId") if event.kind == "aiMistake" else payload.get("reviewTaskId")
            if key in tasks and (event.kind == "aiMistake" or mistakes.get(payload["attemptId"]) == key):
                streaks[key] = 0
                reset = next_review(day, 0, exam, completed=False)
                schedules[key] = ReviewDate(min(schedules[key].due, reset.due), reset.state)
    active.streak = streaks.get(active.id, 0)
    active.due, active.exam_state = schedules[active.id].due, schedules[active.id].state


def has_review_reason(db, task, *, exclude=None):
    """A task may be shared by mistakes, follow-ups and several self-assessments."""
    if db.scalar(select(Mistake.attempt_id).where(Mistake.review_id == task.id).limit(1)) is not None:
        return True
    events = select(Event.payload).where(Event.user_id == task.user_id, Event.course_id == task.course_id)
    if db.scalar(events.where(Event.kind == "reviewComplete",
                              Event.payload["nextTaskId"].as_string() == task.id).limit(1)):
        return True
    current = {p["attemptId"]: p.get("reviewTaskId") for p in db.scalars(
        events.where(Event.kind == "shortAssessed").order_by(Event.id))}
    return any(key != exclude and value == task.id for key, value in current.items())
