from datetime import timedelta
from importlib.util import find_spec
import unittest

from experiments.p02.diagnosis import START, Candidate, Observation, eligible_history, predict, select
from experiments.p03.prerequisites import Edge, follow_prerequisites, graph_checks
from experiments.adaptive.review_poc import simulate_schedule


class EligibilityTests(unittest.TestCase):
    def test_filters_unconfirmed_dependent_seen_skipped_and_future_rows(self):
        prior = START - timedelta(days=2)
        included = [
            Observation(prior, "A", True),
            Observation(prior + timedelta(hours=24), "A", False),
            Observation(prior, "B", True),
            Observation(prior, "C", False),
        ]
        excluded = [
            Observation(prior + timedelta(hours=23), "A", True),
            Observation(prior, "unconfirmed", True, verified_objective=False),
            Observation(prior, "redo", True, independent=False),
            Observation(prior, "seen", True, answer_seen=True),
            Observation(prior, "skipped", None),
            Observation(START, "target", True),
            Observation(START + timedelta(days=1), "future", True),
            Observation(START - timedelta(days=31), "stale", True),
        ]
        rows = eligible_history(excluded + included, START)
        self.assertCountEqual(rows, included)
        self.assertEqual(predict(rows)["rule"], 0.5)

    def test_enforces_recent_window_and_distinct_questions(self):
        boundary = Observation(START - timedelta(days=30), "boundary", False)
        self.assertEqual(eligible_history([boundary], START), [boundary])
        fresh = [Observation(START - timedelta(days=i), f"item{i}", True) for i in range(1, 12)]
        self.assertCountEqual(eligible_history([boundary, *fresh], START), fresh[:10])
        repeated = [Observation(row.day, "same", row.correct) for row in fresh]
        self.assertIsNone(predict(eligible_history(repeated, START)))


class SelectionTests(unittest.TestCase):
    def test_prioritizes_due_limits_exploration_and_avoids_repeats(self):
        estimates = {1: {"rule": 0.3, "bkt": 0.2}, 2: {"rule": 0.9, "bkt": 0.5}}
        pool = [Candidate("due", 2, due=True), Candidate("repeat", 1, seen_recently=True),
                Candidate("uncertain", 2), *[Candidate(str(index), 1) for index in range(5)]]
        chosen = select(pool, estimates, requested=5, explore=True)
        self.assertEqual([reason for _, reason in chosen], ["due", "uncertainty"] + ["recent-performance"] * 3)
        self.assertEqual(chosen[1][0].question, "uncertain")

    def test_shows_shortfall_and_falls_back_without_evidence(self):
        pool = [Candidate("fresh", 0), Candidate("fresh", 0), Candidate("recent", 0, seen_recently=True)]
        self.assertEqual([reason for _, reason in select(pool, {0: None}, requested=5, explore=True)],
                         ["insufficient-history", "repeat-needed"])


class GraphTests(unittest.TestCase):
    def test_only_reviewed_edges_with_sources_are_available(self):
        topics = {"a": "course", "b": "course", "c": "other"}
        self.assertEqual(follow_prerequisites(topics, [Edge("a", "b", "criterion")], "a"), [])
        self.assertEqual(follow_prerequisites(topics, [Edge("a", "b", "criterion", "reviewed")], "a"), ["b"])
        with self.assertRaisesRegex(ValueError, "source"):
            follow_prerequisites(topics, [Edge("a", "b", "", "reviewed")], "a")
        with self.assertRaisesRegex(ValueError, "cross-course"):
            follow_prerequisites(topics, [Edge("a", "c", "criterion")], "a")
        self.assertEqual(graph_checks()["reviewedEdges"], 0)


class ScheduleTests(unittest.TestCase):
    @unittest.skipUnless(find_spec("fsrs"), "Optional FSRS experiment dependency")
    def test_repeats_the_fsrs_comparison(self):
        self.assertEqual(simulate_schedule(True), simulate_schedule(True))

    def test_fixed_schedule_is_reproducible(self):
        fixed = simulate_schedule(False)
        self.assertEqual(fixed, simulate_schedule(False))
        self.assertIn(fixed["delayedRecallRate"], [round(n / 24, 4) for n in range(25)])
        self.assertEqual(fixed["reviewMinutes"], fixed["reviews"] / 2)
