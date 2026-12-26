"""Offline deterministic tests for scripts/bayes_event_rate.py (BAYES 0.1).

Synthetic fixtures only; no network, database, provider, or real financial data.
Covers exact hand-calculated Beta-Bernoulli posterior updates, sequential batch
invariance, strict input validation/overflow guards, an in-memory mutation witness
for ignoring the prior, and regression checks against STAT calibration.v1.
"""
from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import stat_probability_calibration as stat_mod

TOL = 1e-12


def _naive_ignore_prior_rate(*, successes: int, trials: int, alpha: float, beta: float) -> float:
    """Deliberately flawed mutation witness that ignores (alpha, beta)."""
    return successes / trials


class TestBayesEventRate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from scripts import bayes_event_rate as mod

        cls.mod = mod

    def _assert_estimate(self, res, *, alpha, beta, s, n, post_a, post_b, p, status):
        self.assertEqual(res["prior_alpha"], alpha)
        self.assertEqual(res["prior_beta"], beta)
        self.assertEqual(type(res["successes"]), int)
        self.assertEqual(type(res["trials"]), int)
        self.assertEqual(res["successes"], s)
        self.assertEqual(res["trials"], n)
        self.assertAlmostEqual(res["posterior_alpha"], post_a, delta=TOL)
        self.assertAlmostEqual(res["posterior_beta"], post_b, delta=TOL)
        self.assertAlmostEqual(res["predictive_probability"], p, delta=TOL)
        self.assertGreaterEqual(res["predictive_probability"], 0.0)
        self.assertLessEqual(res["predictive_probability"], 1.0)
        self.assertEqual(res["status"], status)
        self.assertIs(res["has_observations"], n > 0)
        self.assertIs(res["research_only"], True)

    def test_hand_calculated_table_cases(self):
        # Beta(5,5) is used strictly for synthetic testing, never as a universal financial default.
        cases = [
            # (alpha, beta, successes, trials, expected_post_a, expected_post_b, expected_p, status)
            (5, 5, 0, 0, 5.0, 5.0, 0.5, "PRIOR_ONLY"),
            (5, 5, 7, 10, 12.0, 8.0, 0.6, "UPDATED"),
            (1, 9, 0, 10, 1.0, 19.0, 0.05, "UPDATED"),
            (1, 1, 10, 10, 11.0, 1.0, 11.0 / 12.0, "UPDATED"),
            (2, 3, 3, 5, 5.0, 5.0, 0.5, "UPDATED"),
        ]
        for a, b, s, n, pa, pb, p, status in cases:
            with self.subTest(alpha=a, beta=b, successes=s, trials=n):
                res = self.mod.estimate_event_rate(successes=s, trials=n, alpha=a, beta=b)
                self._assert_estimate(
                    res, alpha=float(a), beta=float(b), s=s, n=n,
                    post_a=pa, post_b=pb, p=p, status=status,
                )

        # Explicitly verify PRIOR_ONLY states there are no observations.
        prior_only = self.mod.estimate_event_rate(successes=0, trials=0, alpha=5, beta=5)
        self.assertEqual(prior_only["status"], "PRIOR_ONLY")
        self.assertIs(prior_only["has_observations"], False)
        self.assertIn("no observation", prior_only["note"].lower())

        # Posterior predictive probability with Beta(5,5) and 7/10 differs from raw frequency 0.7.
        updated = self.mod.estimate_event_rate(successes=7, trials=10, alpha=5, beta=5)
        self.assertNotAlmostEqual(updated["predictive_probability"], 0.7, delta=1e-6)

    def test_sequential_batch_update_matches_single_update(self):
        # Single update: Beta(2,3) + (3 successes in 5 trials) -> Beta(5,5), p=0.5
        single = self.mod.estimate_event_rate(successes=3, trials=5, alpha=2, beta=3)

        # Two sequential batches: (1/2) then (2/3)
        step1 = self.mod.estimate_event_rate(successes=1, trials=2, alpha=2, beta=3)
        step2 = self.mod.estimate_event_rate(
            successes=2,
            trials=3,
            alpha=step1["posterior_alpha"],
            beta=step1["posterior_beta"],
        )
        self.assertAlmostEqual(step2["posterior_alpha"], single["posterior_alpha"], delta=TOL)
        self.assertAlmostEqual(step2["posterior_beta"], single["posterior_beta"], delta=TOL)
        self.assertAlmostEqual(step2["predictive_probability"], single["predictive_probability"], delta=TOL)
        self.assertEqual(step2["status"], "UPDATED")

        # Reverse batch order yields identical posterior (exchangeability).
        rev1 = self.mod.estimate_event_rate(successes=2, trials=3, alpha=2, beta=3)
        rev2 = self.mod.estimate_event_rate(
            successes=1,
            trials=2,
            alpha=rev1["posterior_alpha"],
            beta=rev1["posterior_beta"],
        )
        self.assertAlmostEqual(rev2["posterior_alpha"], single["posterior_alpha"], delta=TOL)
        self.assertAlmostEqual(rev2["posterior_beta"], single["posterior_beta"], delta=TOL)
        self.assertAlmostEqual(rev2["predictive_probability"], single["predictive_probability"], delta=TOL)

    def test_keyword_only_and_repeat_call_determinism(self):
        with self.assertRaises(TypeError):
            self.mod.estimate_event_rate(3, 5, 2, 3)  # type: ignore[misc]

        r1 = self.mod.estimate_event_rate(successes=7, trials=10, alpha=5, beta=5)
        r2 = self.mod.estimate_event_rate(successes=7, trials=10, alpha=5, beta=5)
        self.assertEqual(r1, r2)

    def test_rejects_invalid_counts_priors_and_overflow(self):
        # Count bounds: s > n, negative s, negative n
        for s, n in ((6, 5), (-1, 5), (0, -1), (-2, -1)):
            with self.subTest(case="count_bounds", s=s, n=n):
                with self.assertRaises(ValueError):
                    self.mod.estimate_event_rate(successes=s, trials=n, alpha=2, beta=3)

        # Non-integer counts (including bool, float, str, None)
        for bad in (True, False, 1.0, 0.5, "1", None):
            with self.subTest(case="bad_successes", bad=bad):
                with self.assertRaises(ValueError):
                    self.mod.estimate_event_rate(successes=bad, trials=5, alpha=2, beta=3)  # type: ignore[arg-type]
            with self.subTest(case="bad_trials", bad=bad):
                with self.assertRaises(ValueError):
                    self.mod.estimate_event_rate(successes=0, trials=bad, alpha=2, beta=3)  # type: ignore[arg-type]

        # Invalid priors: zero, negative, NaN, +/-Inf, bool, str, None
        for bad_prior in (0, 0.0, -1, -1e-9, math.nan, math.inf, -math.inf, True, False, "5", None):
            with self.subTest(case="bad_alpha", bad=bad_prior):
                with self.assertRaises(ValueError):
                    self.mod.estimate_event_rate(successes=1, trials=2, alpha=bad_prior, beta=3)  # type: ignore[arg-type]
            with self.subTest(case="bad_beta", bad=bad_prior):
                with self.assertRaises(ValueError):
                    self.mod.estimate_event_rate(successes=1, trials=2, alpha=2, beta=bad_prior)  # type: ignore[arg-type]

        # Overflow: posterior sum or float conversion exceeds IEEE-754 finite range
        overflow_cases = [
            {"successes": 0, "trials": 0, "alpha": 1e308, "beta": 1e308},
            {"successes": 0, "trials": 10**400, "alpha": 1.0, "beta": 1.0},
            {"successes": 10**400, "trials": 10**400, "alpha": 1.0, "beta": 1.0},
            {"successes": 0, "trials": 0, "alpha": 10**400, "beta": 1.0},
            {"successes": 0, "trials": 0, "alpha": 1.0, "beta": 10**400},
        ]
        for kwargs in overflow_cases:
            with self.subTest(case="overflow", kwargs=kwargs):
                with self.assertRaises(ValueError):
                    self.mod.estimate_event_rate(**kwargs)

    def test_mutation_witness_ignoring_prior_fails_assertions(self):
        # Mutation witness (not a historical bug): prove assertions catch a formula that drops (alpha, beta).
        with self.assertRaises(ZeroDivisionError):
            _naive_ignore_prior_rate(successes=0, trials=0, alpha=5, beta=5)

        for a, b, s, n, expected_p in (
            (5, 5, 7, 10, 0.6),
            (1, 9, 0, 10, 0.05),
            (1, 1, 10, 10, 11.0 / 12.0),
        ):
            flawed = _naive_ignore_prior_rate(successes=s, trials=n, alpha=a, beta=b)
            actual = self.mod.estimate_event_rate(successes=s, trials=n, alpha=a, beta=b)["predictive_probability"]
            self.assertAlmostEqual(actual, expected_p, delta=TOL)
            self.assertGreater(abs(flawed - expected_p), 1e-2)

    def test_stat_scorer_regression_and_infinite_log_loss_preserved(self):
        # Retain worse-than-baseline paired array: p=[0.6, 0.6], y=[1, 0], ref=0.5 => Brier=0.26, BSS=-0.04
        res = stat_mod.score_binary_predictions([0.6, 0.6], [1, 0], reference_probability=0.5)
        self.assertEqual(res["status"], "DESCRIPTIVE_COMPLETE")
        self.assertAlmostEqual(res["brier"]["value"], 0.26, delta=TOL)
        self.assertAlmostEqual(res["bss"]["value"], -0.04, delta=TOL)
        self.assertEqual(res["log_loss"]["status"], "DEFINED")
        self.assertEqual(res["log_loss"]["infinite_error_count"], 0)
        self.assertIs(res["research_only"], True)
        self.assertIs(res["ranking_permission"], False)

        # Certain-wrong boundary predictions keep INFINITE, JSON null, and exact count (no epsilon clipping).
        bad = stat_mod.score_binary_predictions([0.0, 1.0], [1, 0], reference_probability=0.5)
        self.assertAlmostEqual(bad["brier"]["value"], 1.0, delta=TOL)
        self.assertIsNone(bad["log_loss"]["value"])
        self.assertEqual(bad["log_loss"]["status"], "INFINITE")
        self.assertEqual(bad["log_loss"]["infinite_error_count"], 2)


if __name__ == "__main__":
    unittest.main()
