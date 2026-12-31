from datetime import date, datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from ..auth.access import accessible_course
from ..models import Course, Enrollment, Attempt, Event, Grade, Practice, QuestionVersion, ReviewTask, User
from .aggregation import DAY, RECENT_WINDOW, SHANGHAI, WEEK, calculate, midnight, percent
from .models import (
    Adjustment, AttemptRecord, PlanSuggestion, ReviewRecord, ScheduledAdjustment,
    SnapshotRow, WeeklyMetrics, WeeklySnapshot,
)

RULE_VERSION = "if04-weekly-v3"
ADJUSTMENT_MINUTES = 15


def topic_label(course, key):
    # The first two original calculus questions retain their legacy database key.
    return "导数与微分" if course == "sample-course" and key == "sample-topic" else key


def as_utc(value: datetime) -> datetime:
    # SQLite drops timezone metadata on read. The database values are written in UTC.
    return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)


def read_attempts(db: Session, user: str, course: str, start: datetime,
                  end: datetime, cutoff: datetime, events: list[Event]) -> list[AttemptRecord]:
    other_grade = aliased(Grade)
    latest_grade = (
        select(func.max(other_grade.revision))
        .where(other_grade.attempt_id == Attempt.id)
        .correlate(Attempt)
        .scalar_subquery()
    )
    records = db.execute(
        select(Attempt, Grade, QuestionVersion.knowledge_point)
        .join(Grade, Grade.attempt_id == Attempt.id)
        .join(Practice, Practice.id == Attempt.practice_id)
        .join(QuestionVersion, QuestionVersion.id == Attempt.question_id)
        .where(Practice.user_id == user, Practice.course_id == course,
               Grade.revision == latest_grade, Attempt.created_at >= as_utc(start),
               Attempt.created_at < as_utc(end), Attempt.created_at <= cutoff)
    )
    exposed = {
        event.payload.get("attemptId") for event in events
        if event.kind == "attemptGraded" and event.payload.get("answerSeen", False)
    }
    paused = set()
    assessments = {}
    for event in events:
        if event.kind == "questionReported":
            paused.add(event.payload["questionVersionId"])
        elif event.kind == "questionRestored":
            paused.discard(event.payload["questionVersionId"])
        elif event.kind == "shortAssessed":
            assessments[event.payload["attemptId"]] = event.payload["value"]
    return [
        AttemptRecord(
            self_assessment=assessments.get(attempt.id),
            attempt_id=attempt.id, question_version_id=attempt.question_id, topic=topic_label(course, topic),
            submitted_at=as_utc(attempt.created_at), revision=grade.revision,
            redo_of=attempt.redo_of, category=grade.category, score=grade.score,
            maximum=grade.maximum, answer_seen=attempt.id in exposed,
        )
        for attempt, grade, topic in records if attempt.question_id not in paused
    ]


def read_reviews(db: Session, user: str, course: str, week_start: date,
                 end: date, cutoff: datetime, events: list[Event]) -> tuple[list[ReviewRecord], list[ReviewRecord]]:
    statuses = {"reviewComplete": "completed", "reviewPostpone": "postponed",
                "reviewIgnore": "ignored", "reviewExamAdjusted": "pending"}
    actions = {}
    for event in sorted(events, key=lambda row: (as_utc(row.occurred_at), row.id)):
        if event.kind in statuses and as_utc(event.occurred_at) < midnight(end):
            actions[event.payload["taskId"]] = event

    days_due = min(cutoff.astimezone(SHANGHAI).date(), end - DAY)
    in_week = (ReviewTask.original_due >= week_start) & (ReviewTask.original_due < end)
    outstanding_now = (ReviewTask.status == "open") & (ReviewTask.due <= days_due)
    tasks = db.scalars(
        select(ReviewTask).where(
            ReviewTask.user_id == user, ReviewTask.course_id == course,
            ReviewTask.status != "withdrawn", in_week | outstanding_now,
        ).order_by(ReviewTask.original_due, ReviewTask.id)
    )
    weekly, outstanding = [], []
    for task in tasks:
        action = actions.get(task.id)
        status = statuses[action.kind] if action else "pending"
        due = date.fromisoformat(action.payload["due"]) if action else task.original_due
        record = ReviewRecord(task_id=task.id, topic=topic_label(course, task.knowledge_point), original_due=task.original_due,
                              due=due, status=status, completed_by_week_end=status == "completed")
        if week_start <= task.original_due < end:
            weekly.append(record)
        if task.status == "open" and task.due <= days_due:
            outstanding.append(record)
    return weekly, outstanding


def week_metrics(db, user, course, week_start, cutoff):
    end = week_start + WEEK
    events = list(db.scalars(
        select(Event).where(Event.user_id == user, Event.course_id == course,
                            Event.occurred_at <= cutoff).order_by(Event.id)
    ))
    data_revision = events[-1].id if events else 0
    window_start = min(midnight(end), cutoff) - RECENT_WINDOW - DAY
    attempts = read_attempts(db, user, course, window_start, midnight(end), cutoff, events)
    ratings = {e.payload["submissionId"]: e.payload["value"] for e in events if e.kind == "aiShortAssessed"}
    excluded = {e.payload["itemId"]: e.payload["excluded"] for e in events if e.kind == "aiQuestionFlag"}
    first = {}
    for event in events:
        if event.kind not in ("aiShortSubmitted", "aiObjectiveSubmitted") or not midnight(week_start) <= as_utc(event.occurred_at) < midnight(end):
            continue
        item_id = event.payload["itemId"]
        if excluded.get(item_id):
            continue
        objective = event.kind == "aiObjectiveSubmitted"
        attempts.append(AttemptRecord(
            attempt_id=f"ai-{event.id}", question_version_id=item_id, topic=event.payload["topic"],
            submitted_at=as_utc(event.occurred_at), revision=1, category="aiObjective" if objective else "selfAssessment",
            score=event.payload.get("score"), maximum=1 if objective else None, redo_of=first[item_id].attempt_id if item_id in first else None,
            self_assessment=ratings.get(event.id)))
        first.setdefault(item_id, attempts[-1])
    reviews, outstanding = read_reviews(db, user, course, week_start, end, cutoff, events)
    metrics = calculate(week_start, cutoff, attempts, reviews, outstanding)
    return metrics, data_revision


def overall_week(db: Session, user: str, week: date):
    cutoff = datetime.now(timezone.utc)
    enrolled = set(db.scalars(select(Enrollment.course_id).where(Enrollment.user_id == user)))
    courses = db.scalars(select(Course).where(Course.archived.is_(False),
                        (Course.owner_id == user) | Course.owner_id.is_(None)).order_by(Course.title))
    rows = []
    for course in courses:
        metrics, _ = week_metrics(db, user, course.id, week, cutoff)
        if not (course.owner_id or course.id in enrolled or metrics.attempts or metrics.reviews):
            continue
        rows.append(dict(courseId=course.id, title=course.title, verified=metrics.verified,
                         reference=metrics.reference, review=metrics.review,
                         selfAssessments=metrics.self_assessments, skipped=metrics.skipped, redone=metrics.redone))

    totals = {}
    for category in ("verified", "reference"):
        earned = sum(row[category].earned for row in rows)
        possible = sum(row[category].possible for row in rows)
        totals[category] = dict(earned=earned, possible=possible, percent=percent(earned, possible))
    totals["review"] = dict(completed=sum(row["review"].completed for row in rows),
                            due=sum(row["review"].due for row in rows))
    for key in ("selfAssessments", "skipped", "redone"):
        totals[key] = sum(row[key] for row in rows)
    return dict(weekStart=week, weekEnd=week + WEEK - DAY, courses=rows, totals=totals)


def capture_week(db: Session, user: str, course: str, week_start: date) -> WeeklySnapshot:
    accessible_course(db, user, course)
    # Match the per-user lock used by the submission and review writers.
    db.get(User, user, with_for_update=True)
    cutoff = datetime.now(timezone.utc)
    end = week_start + WEEK
    previous = db.scalar(
        select(SnapshotRow)
        .where(SnapshotRow.user_id == user, SnapshotRow.course_id == course,
               SnapshotRow.week_start == week_start)
        .order_by(SnapshotRow.version.desc()).limit(1)
    )
    metrics, data_revision = week_metrics(db, user, course, week_start, cutoff)
    if previous:
        existing = WeeklySnapshot.model_validate(previous.payload)
        if (existing.rule_version == RULE_VERSION and existing.data_revision == data_revision
                and WeeklyMetrics.model_validate(previous.payload) == metrics):
            return existing

    snapshot = WeeklySnapshot(
        **metrics.model_dump(), aggregate_id=uuid4().hex, course_id=course,
        week_start=week_start, week_end=end - DAY, data_cutoff=cutoff, data_revision=data_revision,
        rule_version=RULE_VERSION, version=previous.version + 1 if previous else 1,
        supersedes_aggregate_id=previous.id if previous else None,
    )
    db.add(SnapshotRow(id=snapshot.aggregate_id, user_id=user, course_id=course, week_start=week_start,
                       version=snapshot.version, payload=snapshot.model_dump(mode="json")))
    db.commit()
    return snapshot


def read_snapshot(db: Session, user: str, aggregate_id: str) -> WeeklySnapshot:
    row = db.get(SnapshotRow, aggregate_id)
    if row is None or row.user_id != user:
        raise HTTPException(404, "Weekly report not found")
    accessible_course(db, user, row.course_id)
    return WeeklySnapshot.model_validate(row.payload)


def plan_suggestion(snapshot: WeeklySnapshot, budget_minutes: int) -> PlanSuggestion:
    limit = budget_minutes // 5
    covered: list[ScheduledAdjustment] = []
    uncovered: list[Adjustment] = []
    for item in snapshot.adjustments:
        if (len(covered) + 1) * ADJUSTMENT_MINUTES <= limit:
            covered.append(ScheduledAdjustment(**item.model_dump(), minutes=ADJUSTMENT_MINUTES))
        else:
            uncovered.append(item)
    return PlanSuggestion(
        aggregate_id=snapshot.aggregate_id, course_id=snapshot.course_id,
        week_start=snapshot.week_start + WEEK, data_revision=snapshot.data_revision,
        rule_version=snapshot.rule_version, limit_minutes=limit,
        adjustments=covered, uncovered=uncovered,
    )
