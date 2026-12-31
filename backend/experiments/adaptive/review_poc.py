"""Reproduce SM-10 with python -m experiments.adaptive.review_poc."""
from collections import Counter
from datetime import timedelta
from importlib.metadata import version
import json
from math import exp
from random import Random

from experiments.p02.diagnosis import BKT_VERSION, START, VERSION, evaluate_diagnosis
from experiments.p03.prerequisites import graph_checks

DAYS = 60
CARDS = 24
SECONDS_PER_REVIEW = 30
TIME_BUDGET_MINUTES = 240


def simulate_schedule(use_fsrs: bool) -> dict:
    if use_fsrs:
        from fsrs import Card, Rating, Scheduler

        scheduler = Scheduler(enable_fuzzing=False)
        rating_map = {True: Rating.Good, False: Rating.Again}
    rng = Random(301)
    total = Counter()
    for index in range(CARDS):
        # Reuse the same per-card, per-calendar-day draws in both arms.
        draws = [rng.random() for _ in range(DAYS + 1)]
        if use_fsrs:
            card = Card(card_id=index, due=START)
        day = last = streak = 0
        stability = 2.0
        while day < DAYS:
            recalled = draws[day] < exp(-(day - last) / stability)
            total["reviews"] += 1
            total["recalls"] += recalled
            stability = stability * 1.6 if recalled else max(2.0, stability / 2)
            if use_fsrs:
                card, _ = scheduler.review_card(card, rating_map[recalled], START + timedelta(days=day))
                interval = max(1, (card.due.date() - START.date()).days - day)
            else:
                streak = min(4, streak + 1) if recalled else 0
                interval = (1, 3, 7, 14, 30)[streak]
            last, day = day, day + interval
        total["delayedRecalls"] += draws[DAYS] < exp(-(DAYS - last) / stability)

    minutes = total["reviews"] * SECONDS_PER_REVIEW / 60
    return {**total, "delayedRecallRate": round(total["delayedRecalls"] / CARDS, 4),
            "reviewMinutes": minutes, "withinTimeBudget": minutes <= TIME_BUDGET_MINUTES}


if __name__ == "__main__":
    print(json.dumps({
        "dataVersion": VERSION,
        "bktVersion": BKT_VERSION,
        "diagnosis": evaluate_diagnosis(),
        "graph": graph_checks(),
        "scheduling": {
            "fsrsVersion": version("fsrs"),
            "parameters": "library defaults; fuzzing disabled; at least one calendar day",
            "ratingMap": {"recalled": "Good", "forgotten": "Again"},
            "simulatedCards": CARDS, "commonDelayedProbeDay": DAYS,
            "secondsPerReview": SECONDS_PER_REVIEW, "budgetMinutes": TIME_BUDGET_MINUTES,
            "fixed": simulate_schedule(False), "fsrs": simulate_schedule(True),
        },
    }, ensure_ascii=False, indent=2))
