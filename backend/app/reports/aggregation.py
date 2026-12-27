from collections import defaultdict
from datetime import date, datetime, time, timedelta
from itertools import islice
from typing import Iterable
from zoneinfo import ZoneInfo

from .models import (
    Adjustment, AttemptRecord, ReviewProgress, ReviewRecord, Sample, Scores,
    TopicPerformance, Trend, WeeklyMetrics,
)

SHANGHAI = ZoneInfo("Asia/Shanghai")
WEEK = timedelta(days=7)
DAY = timedelta(days=1)
RECENT_WINDOW = timedelta(days=30)


def midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, SHANGHAI)


def percent(numerator: float, denominator: float) -> float | None:
    return round(numerator * 100 / denominator, 2) if denominator else None


def scores(records: Iterable[AttemptRecord]) -> Scores:
    graded = [record for record in records if record.maximum and record.score is not None]
    # BR-07: each objective question contributes at most one point.
    earned = round(sum(record.score / record.maximum for record in graded), 8)
    possible = len(graded)
    return Scores(count=len(graded), earned=earned, possible=possible,
                  correct=sum(record.score == record.maximum for record in graded),
                  percent=percent(earned, possible))


def eligible_attempts(records: list[AttemptRecord]) -> list[AttemptRecord]:
    """Keep the first independent, verified answer in each same-question 24-hour period."""
    previous: dict[str, datetime] = {}
    accepted = []
    for record in records:
        if (record.category != "verified" or record.redo_of or record.answer_seen
                or record.score is None or not record.maximum):
            continue
        last = previous.get(record.question_version_id)
        if last is None or record.submitted_at - last >= DAY:
            previous[record.question_version_id] = record.submitted_at
            accepted.append(record)
    return accepted


def sample(records: Iterable[AttemptRecord], minimum: int) -> Sample:
    latest = list(islice(records, 10))
    distinct = len({record.question_version_id for record in latest})
    correct = sum(record.score == record.maximum for record in latest)
    enough = len(latest) >= minimum and distinct >= 3
    return Sample(count=len(latest), distinct_questions=distinct, correct=correct,
                  percent=percent(correct, len(latest)) if enough else None)


def calculate(
    week_start: date,
    cutoff: datetime,
    attempts: list[AttemptRecord],
    reviews: list[ReviewRecord],
    outstanding: list[ReviewRecord],
) -> WeeklyMetrics:
    start = midnight(week_start)
    end = start + WEEK
    attempts = sorted(attempts, key=lambda row: (row.submitted_at, row.attempt_id))
    week_attempts = [row for row in attempts if start <= row.submitted_at < end]
    first_attempts = [row for row in week_attempts if row.redo_of is None]
    verified = scores(row for row in first_attempts if row.category in ("verified", "aiObjective"))
    reference = scores(row for row in first_attempts if row.category == "reference")

    eligible = list(reversed(eligible_attempts(attempts)))
    current = sample((row for row in eligible if start <= row.submitted_at < end), 10)
    previous = sample((row for row in eligible if start - WEEK <= row.submitted_at < start), 10)
    change_points = None
    if current.percent is not None and previous.percent is not None:
        change_points = round(current.percent - previous.percent, 2)

    recent_end = min(end, cutoff)
    by_topic: dict[str, list[AttemptRecord]] = defaultdict(list)
    for row in eligible:
        if recent_end - RECENT_WINDOW <= row.submitted_at <= recent_end and row.submitted_at < end:
            by_topic[row.topic].append(row)
    recent = [
        TopicPerformance(topic=topic, sample=sample(rows, 3))
        for topic, rows in sorted(by_topic.items())
    ]

    completed = sum(row.completed_by_week_end for row in reviews)
    adjustments = [
        Adjustment(kind="review", topic=row.topic, reason="review_due",
                   task_id=row.task_id, original_due=row.original_due)
        for row in outstanding
    ]
    scheduled_topics = {row.topic for row in adjustments}
    for topic in sorted(recent, key=lambda r: r.sample.percent if r.sample.percent is not None else 101):
        if (topic.topic not in scheduled_topics and topic.sample.percent is not None
                and topic.sample.percent < 60):
            adjustments.append(Adjustment(kind="weak", topic=topic.topic, reason="topic_below_60"))

    # A recent miss merits practice even before we have enough evidence to diagnose.
    sparse = {r.topic for r in recent if r.sample.percent is None}
    for row in eligible:
        if (start <= row.submitted_at < end and row.topic in sparse
                and row.topic not in scheduled_topics and row.score < row.maximum):
            scheduled_topics.add(row.topic)
            adjustments.append(Adjustment(kind="weak", topic=row.topic, reason="recent_miss"))

    return WeeklyMetrics(
        verified=verified, reference=reference,
        self_assessments=sum(row.category == "selfAssessment" for row in first_attempts),
        skipped=sum(row.category == "skipped" for row in first_attempts),
        redone=sum(row.redo_of is not None for row in week_attempts),
        review=ReviewProgress(completed=completed, due=len(reviews),
                              percent=percent(completed, len(reviews))),
        recent_performance=recent, trend=Trend(current=current, previous=previous, change_points=change_points),
        attempts=week_attempts, reviews=reviews, adjustments=adjustments,
    )
