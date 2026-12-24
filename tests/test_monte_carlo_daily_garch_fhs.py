import math
import random
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from monte_carlo_daily_garch_fhs import (
    GARCH_CAP,
    LEVELS,
    christoffersen_independence,
    empirical_tail_metrics,
    fit_garch11_qml,
    forecast_garch11_fhs,
    forecast_historical_simulation,
    kupiec_pof,
    score_forecast,
    walk_forward_backtest,
)


def _simulate_garch_returns(n, *, omega=0.00001, alpha=0.09, beta=0.86, mu=0.0003, seed=7):
    rng = random.Random(seed)
    h = omega / (1.0 - alpha - beta)
    out = []
    for _ in range(n):
        z = rng.gauss(0.0, 1.0)
        shock = math.sqrt(h) * z
        out.append(mu + shock)
        h = omega + alpha * shock * shock + beta * h
    return out


class DailyTailAndScoringTests(unittest.TestCase):
    def test_empirical_tail_metrics_matches_repo_inverted_cdf_and_es_identity(self):
        # 100 evenly spaced simple returns -> losses = [0.00, 0.01, ..., 0.99]
        returns = [-i / 100.0 for i in range(100)]
        metrics = empirical_tail_metrics(returns)
        self.assertEqual(set(metrics), {str(l) for l in LEVELS})
        # At 0.95: n=100, mass=5, top-5 losses = [0.99, 0.98, 0.97, 0.96, 0.95] -> ES = 0.97, VaR (inverted_cdf) = 0.94
        m95 = metrics["0.95"]
        self.assertAlmostEqual(m95["var_loss"], 0.94, places=12)
        self.assertAlmostEqual(m95["es_loss"], 0.97, places=12)
        self.assertAlmostEqual(m95["expected_tail_count"], 5.0, places=12)
        # At 0.975: mass=2.5, k=2 -> (0.99 + 0.98 + 0.5*0.97) / 2.5 = 2.455 / 2.5 = 0.982
        m975 = metrics["0.975"]
        self.assertAlmostEqual(m975["es_loss"], 0.982, places=12)
        for row in metrics.values():
            self.assertGreaterEqual(row["es_loss"], row["var_loss"] - 1e-12)

    def test_score_forecast_pinball_and_fz0_identities(self):
        # Hand calculation: loss=0.05, q=0.03, e=0.04, level=0.95
        # pinball = (0.95 - 0) * (0.05 - 0.03) = 0.019
        # fz0 = (0.02 / (0.05 * 0.04)) + (0.03 / 0.04) + log(0.04) - 1
        #     = 10.0 + 0.75 + math.log(0.04) - 1.0
        pin, fz = score_forecast(0.05, 0.03, 0.04, 0.95)
        self.assertAlmostEqual(pin, 0.019, places=12)
        self.assertAlmostEqual(fz, 9.75 + math.log(0.04), places=12)

        # Non-exceedance: loss=0.01 < q=0.03 -> pinball = (0.95 - 1)*(0.01 - 0.03) = +0.001
        pin2, fz2 = score_forecast(0.01, 0.03, 0.04, 0.95)
        self.assertAlmostEqual(pin2, 0.001, places=12)
        self.assertAlmostEqual(fz2, 0.03 / 0.04 + math.log(0.04) - 1.0, places=12)

        # Non-positive ES returns None for FZ0 domain
        _, fz_none = score_forecast(0.01, -0.02, -0.01, 0.95)
        self.assertIsNone(fz_none)

        # ES < VaR rejected
        with self.assertRaises(ValueError):
            score_forecast(0.02, 0.05, 0.03, 0.95)

    def test_kupiec_and_christoffersen_exact_gates(self):
        # Small expected tail (< 5) -> asymptotic Kupiec gated off
        small = kupiec_pof([0] * 19 + [1], 0.95)
        self.assertEqual(small["exceptions"], 1)
        self.assertEqual(small["kupiec_status"], "INSUFFICIENT_EXPECTED_TAIL")
        self.assertIsNone(small["kupiec_p"])
        self.assertAlmostEqual(small["exact_binomial_p"], 1.0, places=10)

        # Exactly expected hits (5 out of 100 at 95%) -> LR = 0, p = 1.0
        hits_exact = [1 if i % 20 == 0 else 0 for i in range(100)]
        k_exact = kupiec_pof(hits_exact, 0.95)
        self.assertEqual(k_exact["kupiec_status"], "RESEARCH_ONLY")
        self.assertAlmostEqual(k_exact["kupiec_lr"], 0.0, places=12)
        self.assertAlmostEqual(k_exact["kupiec_p"], 1.0, places=12)

        # Independence with sparse transitions (< 5 expected in cell) -> INSUFFICIENT_TRANSITIONS
        ind = christoffersen_independence(hits_exact)
        self.assertEqual(ind["independence_status"], "INSUFFICIENT_TRANSITIONS")
        self.assertIsNone(ind["independence_p"])

        # Balanced transitions with all expected cell counts >= 5 -> RESEARCH_ONLY
        hits_bal = [0, 0, 1, 1] * 25
        ind_bal = christoffersen_independence(hits_bal)
        self.assertEqual(ind_bal["independence_status"], "RESEARCH_ONLY")
        self.assertIsNotNone(ind_bal["independence_p"])


class DailyGarchFhsTests(unittest.TestCase):
    def test_fit_garch11_stationary_deterministic_and_input_guards(self):
        rets = _simulate_garch_returns(600, seed=11)
        fit1 = fit_garch11_qml(rets)
        fit2 = fit_garch11_qml(rets)
        self.assertEqual(fit1["omega"], fit2["omega"])
        self.assertEqual(fit1["alpha"], fit2["alpha"])
        self.assertEqual(fit1["beta"], fit2["beta"])
        self.assertGreater(fit1["omega"], 0.0)
        self.assertGreaterEqual(fit1["alpha"], 0.0)
        self.assertGreaterEqual(fit1["beta"], 0.0)
        self.assertLessEqual(fit1["persistence"], GARCH_CAP + 1e-12)
        self.assertGreater(fit1["next_variance"], 0.0)
        self.assertTrue(fit1["variance_targeting"])

        # Rejects insufficient sample, non-finite, bool, constant series
        with self.assertRaises(ValueError):
            fit_garch11_qml(rets[:50])
        with self.assertRaises(ValueError):
            fit_garch11_qml([0.0] * 200)
        bad = list(rets)
        bad[10] = float("nan")
        with self.assertRaises(ValueError):
            fit_garch11_qml(bad)
        bad_bool = list(rets)
        bad_bool[10] = True
        with self.assertRaises(ValueError):
            fit_garch11_qml(bad_bool)

    def test_garch_fhs_responds_to_volatility_shock_above_calm_regime(self):
        calm = _simulate_garch_returns(520, omega=0.00001, alpha=0.10, beta=0.85, seed=21)
        shocked = list(calm[:-5]) + [0.06, -0.07, 0.05, -0.06, -0.08]
        fc_calm = forecast_garch11_fhs(calm)
        fc_shock = forecast_garch11_fhs(shocked)
        fc_hs = forecast_historical_simulation(calm)
        for level in LEVELS:
            key = str(level)
            self.assertGreaterEqual(fc_calm["tail"][key]["es_loss"], fc_calm["tail"][key]["var_loss"])
            self.assertGreaterEqual(fc_shock["tail"][key]["es_loss"], fc_shock["tail"][key]["var_loss"])
            self.assertGreaterEqual(fc_hs["tail"][key]["es_loss"], fc_hs["tail"][key]["var_loss"])
        # Volatility clustering: recent large shock burst elevates next-day 95% VaR & ES.
        self.assertGreater(fc_shock["tail"]["0.95"]["var_loss"], fc_calm["tail"]["0.95"]["var_loss"])
        self.assertGreater(fc_shock["tail"]["0.95"]["es_loss"], fc_calm["tail"]["0.95"]["es_loss"])

    def test_walk_forward_backtest_no_lookahead_and_matched_summary(self):
        n = 560
        rets = _simulate_garch_returns(n, seed=33)
        start = date(2025, 1, 1)
        dates = [(start + timedelta(days=i)).isoformat() for i in range(n)]

        base = walk_forward_backtest(dates, rets, min_train=500, window=500)
        self.assertEqual(base["matched_origins"], 60)  # origins 499..558 -> targets 500..559
        self.assertEqual(base["matched_status"], "DESCRIPTIVE_ONLY")
        self.assertTrue(base["research_only"])
        self.assertFalse(base["execution_permission"])
        self.assertFalse(base["trade_signal_enabled"])
        self.assertIn("HISTORICAL_SIMULATION", base["models"])
        self.assertIn("GARCH11_FHS", base["models"])
        for model_name in ("HISTORICAL_SIMULATION", "GARCH11_FHS"):
            lvl95 = base["models"][model_name]["levels"]["0.95"]
            self.assertIsNotNone(lvl95["matched_pinball"])
            self.assertIsNotNone(lvl95["coverage"])

        # Future perturbation invariance: mutating last 10 returns MUST NOT alter earlier forecasts.
        perturbed = list(rets)
        for i in range(n - 10, n):
            perturbed[i] = 0.25 if i % 2 == 0 else -0.25
        pert = walk_forward_backtest(dates, perturbed, min_train=500, window=500)
        for orig_a, orig_b in zip(base["folds"][: n - 500 - 11], pert["folds"][: n - 500 - 11]):
            self.assertEqual(orig_a["origin_date"], orig_b["origin_date"])
            self.assertEqual(orig_a["forecasts"], orig_b["forecasts"])

        # Unsorted or duplicate dates rejected
        bad_dates = list(dates)
        bad_dates[10] = bad_dates[9]
        with self.assertRaises(ValueError):
            walk_forward_backtest(bad_dates, rets, min_train=500, window=500)

        # Fewer than 26 matched origins -> INSUFFICIENT_SCORE_SAMPLE
        short = walk_forward_backtest(dates[:515], rets[:515], min_train=500, window=500)
        self.assertEqual(short["matched_origins"], 15)
        self.assertEqual(short["matched_status"], "INSUFFICIENT_SCORE_SAMPLE")


if __name__ == "__main__":
    unittest.main()
