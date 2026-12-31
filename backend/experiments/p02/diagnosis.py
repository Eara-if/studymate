"""Offline comparison of BR-09/10 rules with the SM-10 candidate policies."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import log, log1p
from random import Random

VERSION = "synthetic-v2"
BKT_VERSION = "fixed-parameters-v1"
START = datetime(2026, 1, 1, tzinfo=timezone.utc)
HISTORY_LIMIT = 10


@dataclass(frozen=True)
class Observation:
    day: datetime
    question: str
    correct: bool | None
    verified_objective: bool = True
    independent: bool = True
    answer_seen: bool = False


def eligible_history(rows: list[Observation], before: datetime) -> list[Observation]:
    """Apply BR-10 to one student, course and topic, using only prior attempts."""
    last_included: dict[str, datetime] = {}
    eligible = []
    cutoff = before - timedelta(days=30)
    for row in sorted(rows, key=lambda item: item.day):
        if row.day >= before:
            break
        if not row.verified_objective or not row.independent or row.answer_seen or row.correct is None:
            continue
        previous = last_included.get(row.question)
        if previous is not None and row.day - previous < timedelta(hours=24):
            continue
        last_included[row.question] = row.day
        if row.day >= cutoff:
            eligible.append(row)
    return eligible[-HISTORY_LIMIT:]


def predict(rows: list[Observation]) -> dict[str, float] | None:
    if len({row.question for row in rows}) < 3:
        return None
    mastery = 0.2
    for row in rows:
        response_mastered = 0.9 if row.correct else 0.1
        response_unmastered = 0.25 if row.correct else 0.75
        known = mastery * response_mastered
        posterior = known / (known + (1 - mastery) * response_unmastered)
        mastery = posterior + (1 - posterior) * 0.12
    return {"rule": sum(row.correct is True for row in rows) / len(rows),
            "bkt": mastery * 0.9 + (1 - mastery) * 0.25}


@dataclass(frozen=True)
class Candidate:
    question: str
    topic: int
    due: bool = False
    seen_recently: bool = False


def select(pool: list[Candidate], estimates: dict[int, dict[str, float] | None],
           requested: int, explore: bool) -> list[tuple[Candidate, str]]:
    """Respect due items, distinct items and a 20% exploration limit."""
    remaining = sorted(pool, key=lambda item: (not item.due, item.question))
    selected = []
    exploration_budget = min(requested, len({item.question for item in pool})) // 5
    while remaining and len(selected) < requested:
        available = [item for item in remaining if not item.seen_recently] or remaining
        fresh_due = next((item for item in available if item.due), None)
        uncertain = [item for item in available if estimates[item.topic] is not None]
        if fresh_due:
            item, reason = fresh_due, "due"
        elif explore and exploration_budget and uncertain and not available[0].seen_recently:
            item = max(uncertain, key=lambda candidate: _uncertainty(estimates[candidate.topic]["bkt"]))
            reason = "uncertainty"
            exploration_budget -= 1
        else:
            item = min(available, key=lambda candidate: _rule_priority(estimates[candidate.topic]))
            reason = "recent-performance" if estimates[item.topic] else "insufficient-history"
        if item.seen_recently:
            reason = "repeat-needed"
        selected.append((item, reason))
        remaining = [candidate for candidate in remaining if candidate.question != item.question]
    return selected


def _rule_priority(estimate: dict[str, float] | None) -> tuple[bool, float]:
    return (estimate is None, estimate["rule"] if estimate is not None else 0.0)


def _uncertainty(probability: float) -> float:
    return probability * (1 - probability)


def _loss(probability: float, correct: bool) -> tuple[float, float]:
    clipped = max(1e-6, min(1 - 1e-6, probability))
    return (probability - correct) ** 2, -(log(clipped) if correct else log1p(-clipped))


def evaluate_diagnosis() -> dict:
    cohorts = {"development": (range(12), range(8, 10)),
               "heldOut": (range(12, 24), range(10, 16))}
    rng = Random(102)
    observed = defaultdict(list)
    for student in range(24):
        for day in range(16):
            for topic in range(4):
                question = f"t{topic}-day{day}"
                correct = rng.random() < min(0.95, 0.3 + topic * 0.08 + day * 0.022)
                observed[student, topic].append(Observation(START + timedelta(days=day), question, correct))

    scores = {}
    selection = {name: Counter() for name in ("rule", "uncertainty")}
    for cohort, (students, days) in cohorts.items():
        losses = {"rule": [], "bkt": []}
        for student in students:
            for day in days:
                estimates = {}
                for topic in range(4):
                    history = observed[student, topic]
                    target = history[day]
                    estimates[topic] = estimate = predict(eligible_history(history, target.day))
                    if estimate is not None:
                        for model, probability in estimate.items():
                            losses[model].append(_loss(probability, target.correct))
                if cohort == "heldOut":
                    pool = [
                        Candidate(f"t{topic}-candidate{index}", topic,
                                  due=index == 0 and topic == student % 4,
                                  seen_recently=(student + topic + day + index) % 4 == 0)
                        for topic in range(4) for index in range(3)
                    ]
                    for name, counts in selection.items():
                        chosen = select(pool, estimates, requested=5, explore=name == "uncertainty")
                        counts["selected"] += len(chosen)
                        counts["recentRepeats"] += sum(candidate.seen_recently for candidate, _ in chosen)
                        counts.update(reason for _, reason in chosen)
        scores[cohort] = {
            "students": len(students), "observations": len(losses["rule"]),
            "scores": {model: dict(zip(("brier", "logLoss"),
                                      (round(sum(values) / len(rows), 4) for values in zip(*rows))))
                       for model, rows in losses.items()},
        }
    return {"prediction": scores, "selection": {
        name: {"selected": counts["selected"], "repeatRate": counts["recentRepeats"] / counts["selected"],
               "reasons": {reason: count for reason, count in sorted(counts.items())
                           if reason not in ("selected", "recentRepeats")}}
        for name, counts in selection.items()
    }}
