"""Topic diagnostics shared by recommendations and draft generation."""

from collections import defaultdict
from datetime import timedelta

from sqlalchemy import select

from .models import Event
from .reports.aggregation import eligible_attempts, RECENT_WINDOW
from .reports.service import read_attempts


def weighted(answers):
    weights = [0.8**i for i in range(len(answers))]
    return sum(w * a for w, a in zip(weights, reversed(answers))) / sum(weights)


def diagnostics(db, user, course, now):
    return review_signals(db, user, course, now)[0]


def review_signals(db, user, course, now):
    """Weighted mastery and unweighted miss rate from the same independent answers."""
    events = db.scalars(
        select(Event)
        .where(
            Event.user_id == user,
            Event.course_id == course,
            Event.kind.in_(("attemptGraded", "questionReported", "questionRestored")),
        )
        .order_by(Event.id)
    )
    start = now - RECENT_WINDOW
    rows = read_attempts(db, user, course, start - timedelta(days=1), now, now, list(events))
    by_topic = defaultdict(list)
    for row in eligible_attempts(sorted(rows, key=lambda r: (r.submitted_at, r.attempt_id))):
        if row.submitted_at >= start:
            by_topic[row.topic].append(row)
    mastery, error_rates = {}, {}
    for topic, history in by_topic.items():
        latest = history[-10:]
        if len({r.question_version_id for r in latest}) < 3:
            continue
        answers = [r.score == r.maximum for r in latest]
        mastery[topic] = weighted(answers)
        error_rates[topic] = answers.count(False) / len(answers)
    return mastery, error_rates
