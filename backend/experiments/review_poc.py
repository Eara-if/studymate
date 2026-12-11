"""Reproducible synthetic comparison. Run with python -m experiments.review_poc."""
from collections import Counter, deque
from datetime import datetime, timedelta, timezone
from math import exp
import json
from random import Random

from fsrs import Card, Rating, Scheduler

VERSION = "synthetic-v1"
START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def follow_prerequisites(topics, edges, target):
    graph = {topic: set() for topic in topics}
    for topic, prerequisite in edges:
        if topic not in topics or prerequisite not in topics or topics[topic] != topics[prerequisite]:
            raise ValueError("Invalid cross-course or unknown edge")
        graph[topic].add(prerequisite)

    def check_cycle(topic, path, checked):
        if topic in path:
            raise ValueError("Cyclic prerequisite")
        if topic not in checked:
            for prerequisite in graph[topic]:
                check_cycle(prerequisite, path | {topic}, checked)
            checked.add(topic)

    checked = set()
    for topic in graph:
        check_cycle(topic, set(), checked)
    direct = graph[target]
    return sorted(direct | {item for topic in direct for item in graph[topic]})


def predict(observations):
    mastery = 0.2
    for correct in observations:
        mastered = 0.9 if correct else 0.1
        learning = 0.25 if correct else 0.75
        posterior = mastery * mastered / (mastery * mastered + (1 - mastery) * learning)
        mastery = posterior + (1 - posterior) * 0.12
    return mastery * 0.9 + (1 - mastery) * 0.25


def evaluate_diagnosis():
    rng = Random(102)
    loss = Counter()
    repeats = Counter()
    count = 0
    for student in range(24):
        history = {topic: deque(maxlen=10) for topic in range(4)}
        for day in range(16):
            for topic, seen in history.items():
                # One verified, independent objective item per topic per day.
                outcome = rng.random() < min(0.95, 0.3 + topic * 0.08 + day * 0.022)
                if student >= 12 and day >= 10 and len(seen) >= 3:
                    baseline = sum(seen) / len(seen)
                    loss["fixed"] += (baseline - outcome) ** 2
                    loss["bkt"] += (predict(seen) - outcome) ** 2
                    count += 1
                seen.append(outcome)
        if student >= 12:
            # Each policy uses the same eligible candidate pool.
            chosen = {"fixed": set(), "uncertainty": set()}
            for index in range(8):
                topic = min(history, key=lambda value: abs(predict(history[value]) - 0.5))
                for policy, candidate in (("fixed", (index % 4, 0)), ("uncertainty", (topic, index % 6))):
                    repeats[policy] += candidate in chosen[policy]
                    chosen[policy].add(candidate)
    return {"observations": count, "brier": {key: round(value / count, 4) for key, value in loss.items()},
            "repeatRate": {key: repeats[key] / 96 for key in ("fixed", "uncertainty")}}


def simulate_schedule(use_fsrs):
    scheduler = Scheduler(enable_fuzzing=False)
    rng = Random(301)
    total = Counter()
    for _ in range(24):
        card = Card(due=START)
        day = last = streak = 0
        stability = 2.0
        while day < 60:
            recalled = rng.random() < exp(-(day - last) / stability)
            total["reviews"] += 1
            total["recalls"] += recalled
            stability = stability * 1.6 if recalled else max(2.0, stability / 2)
            if use_fsrs:
                card, _ = scheduler.review_card(card, Rating.Good if recalled else Rating.Again,
                                                START + timedelta(days=day))
                interval = max(1, (card.due.date() - START.date()).days - day)
            else:
                streak = min(4, streak + 1) if recalled else 0
                interval = (1, 3, 7, 14, 30)[streak]
            last, day = day, day + interval
    return dict(total)


def graph_checks():
    topics = {f"{course}-{i}": course for course in ("a", "b") for i in range(20)}
    edges = [(f"{course}-{i}", f"{course}-{i - 1}") for course in ("a", "b") for i in range(1, 20)]
    assert follow_prerequisites(topics, edges, "a-19") == ["a-17", "a-18"]
    for bad in (("a-0", "a-19"), ("a-0", "b-0")):
        try:
            follow_prerequisites(topics, edges + [bad], "a-19")
        except ValueError:
            continue
        raise AssertionError(f"Accepted invalid edge {bad}")
    return {"topics": len(topics), "edges": len(edges), "depth": 2}


if __name__ == "__main__":
    print(json.dumps({"dataVersion": VERSION, "bktVersion": "fixed-parameters-v1", "fsrsVersion": "5.1.3",
                      "diagnosis": evaluate_diagnosis(), "graph": graph_checks(),
                      "scheduling": {"fixed": simulate_schedule(False), "fsrs": simulate_schedule(True)}}, indent=2))
