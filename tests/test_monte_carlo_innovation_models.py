"""Synthetic tests for opt-in MC candidate innovation models (daily & weekly)."""
import math
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import numpy as np
from scipy.stats import norm, t as student_t

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import monte_carlo_daily_garch_fhs as daily_fhs  # noqa: E402
import monte_carlo_innovation_diagnostics as diag  # noqa: E402
import monte_carlo_innovation_models as innov  # noqa: E402


def _make_daily_garch_returns(n=600, seed=2101, df=5.0, lam=-0.25):
    rng = np.random.default_rng(seed)
    u = rng.uniform(1e-6, 1.0 - 1e-6, size=n)
    z = diag.candidate_ppf("SKEWED_T", u, {"nu": df, "lam": lam})
    h = np.empty(n)
    r = np.empty(n)
    h[0] = 0.00015
    for i in range(n):
        r[i] = 0.0003 + math.sqrt(h[i]) * z[i]
        if i + 1 < n:
            h[i + 1] = 0.00001 + 0.09 * ((r[i] - 0.0003) ** 2) + 0.87 * h[i]
    return r.tolist()


def _make_weekly_panel(n=120, seed=2102, corr_val=0.75):
    rng = np.random.default_rng(seed)
    start = date(2024, 1, 6)
    dates = [(start + timedelta(days=7 * i)).isoformat() for i in range(n)]
    cov = np.array([[1.0, corr_val], [corr_val, 1.0]])
    chol = np.linalg.cholesky(cov)
    z = rng.normal(size=(n, 2)) @ chol.T
    # Add volatility clustering
    sig = np.full((n, 2), 0.025)
    r = np.empty((n, 2))
    for i in range(n):
        r[i] = 0.001 + sig[i] * z[i]
        if i + 1 < n:
            sig[i + 1] = np.sqrt(0.00005 + 0.10 * (r[i] ** 2) + 0.82 * (sig[i] ** 2))
    r = np.clip(r, -0.5, 0.5)
    return dates, r, [0.55, 0.35]


class OptInFlagBoundaryTests(unittest.TestCase):
    def test_requires_explicit_research_only_opt_in_flag(self):
        r = _make_daily_garch_returns(n=200)
        with self.assertRaisesRegex(ValueError, "RESEARCH_INNOVATION_FLAG_DISABLED"):
            innov.forecast_daily_ofat(r)
        dates, mat, w = _make_weekly_panel(n=120)
        with self.assertRaisesRegex(ValueError, "RESEARCH_INNOVATION_FLAG_DISABLED"):
            innov.simulate_weekly_ofat(dates, mat, w, dates[-1])


class DailyOfatInnovationTests(unittest.TestCase):
    def test_daily_ofat_shares_exact_conditional_dynamics_and_preserves_fhs_hs_parity(self):
        r = _make_daily_garch_returns(n=520, seed=2201)
        out = innov.forecast_daily_ofat(
            r,
            research_innovation_candidates=True,
        )
        self.assertEqual(out["status"], "RESEARCH_ONLY")
        self.assertTrue(out["research_only"])
        self.assertFalse(out["execution_permission"])
        self.assertFalse(out["promotion_authorized"])

        # Exact parity with canonical daily HS and GARCH11_FHS
        ref_hs = daily_fhs.forecast_historical_simulation(r)
        ref_fhs = daily_fhs.forecast_garch11_fhs(r)
        self.assertEqual(out["models"]["HISTORICAL_SIMULATION"]["tail"], ref_hs["tail"])
        self.assertEqual(out["models"]["GARCH11_FHS"]["tail"], ref_fhs["tail"])

        # Exact analytic GARCH11_NORMAL VaR/ES identity from shared (mu, sigma_next)
        mu = ref_fhs["params"]["mu"]
        sigma = ref_fhs["params"]["next_sigma"]
        norm_tail = out["models"]["GARCH11_NORMAL"]["tail"]
        for level in (0.95, 0.975, 0.99):
            p = 1.0 - level
            z_q = float(norm.ppf(p))
            exp_var = -mu - sigma * z_q
            exp_es = -mu + sigma * float(norm.pdf(z_q)) / p
            self.assertAlmostEqual(norm_tail[str(level)]["var_loss"], exp_var, places=12)
            self.assertAlmostEqual(norm_tail[str(level)]["es_loss"], exp_es, places=12)
            self.assertGreaterEqual(norm_tail[str(level)]["es_loss"], norm_tail[str(level)]["var_loss"])

        # All GARCH models share identical conditional_state
        for name in ("GARCH11_NORMAL", "GARCH11_T", "GARCH11_SKEWT", "GARCH11_GED", "GARCH11_EVT", "GARCH11_FHS"):
            rec = out["models"][name]
            self.assertEqual(rec["status"], "RESEARCH_ONLY")
            self.assertEqual(rec["conditional_mu"], mu)
            self.assertEqual(rec["conditional_next_sigma"], sigma)
            for level in ("0.95", "0.975", "0.99"):
                row = rec["tail"][level]
                if row["es_loss"] is not None:
                    self.assertGreaterEqual(row["es_loss"], row["var_loss"] - 1e-12)

        # Heavy left-skewed sample must give higher 99% ES under Skewed-t than Normal
        self.assertGreater(
            out["models"]["GARCH11_SKEWT"]["tail"]["0.99"]["es_loss"],
            out["models"]["GARCH11_NORMAL"]["tail"]["0.99"]["es_loss"],
        )

    def test_daily_ofat_no_silent_fallback_when_innovation_fit_fails(self):
        r = _make_daily_garch_returns(n=300, seed=2202)
        with patch.object(
            diag,
            "fit_candidate_family",
            side_effect=lambda z, fam, **kw: (
                {
                    "family": fam,
                    "fit_status": "FIT_FAILED",
                    "failure_code": "FIT_NOT_CONVERGED",
                    "converged": False,
                    "parameterization": "test",
                    "params": None,
                    "param_count": 1,
                    "unit_variance_verified": False,
                    "likelihood_comparable": True,
                    "log_likelihood": None,
                    "aic": None,
                    "bic": None,
                    "gof": {
                        "calibration_mode": "NOT_APPLICABLE",
                        "ks_stat": None,
                        "ks_p": None,
                        "ad_stat": None,
                        "ad_p": None,
                        "bootstrap_reps": 0,
                        "bootstrap_seed": None,
                    },
                    "qq_theoretical": None,
                    "tail_quantiles": None,
                }
                if fam == "STUDENT_T"
                else diag._fit_candidate_family_impl(z, fam, **kw)
            ),
        ):
            out = innov.forecast_daily_ofat(
                r,
                models=("GARCH11_NORMAL", "GARCH11_T"),
                research_innovation_candidates=True,
            )
        self.assertEqual(out["status"], "PARTIAL_RESEARCH")
        self.assertEqual(out["models"]["GARCH11_NORMAL"]["status"], "RESEARCH_ONLY")
        self.assertEqual(out["models"]["GARCH11_T"]["status"], "UNAVAILABLE")
        self.assertEqual(out["models"]["GARCH11_T"]["reason"], "FIT_NOT_CONVERGED")


class WeeklyMultivariateOfatTests(unittest.TestCase):
    def test_weekly_ofat_deterministic_crn_and_joint_fhs_preserves_dependence(self):
        dates, r, w = _make_weekly_panel(n=120, seed=2301, corr_val=0.80)
        models = (
            "GARCH_CONSTRAINED_NORMAL",
            "GARCH_CONSTRAINED_T_COPULA_GAUSS",
            "GARCH_CONSTRAINED_SKEWT_COPULA_GAUSS",
            "GARCH_CONSTRAINED_GED_COPULA_GAUSS",
            "GARCH_CONSTRAINED_FHS_BLOCK",
        )
        out1 = innov.simulate_weekly_ofat(
            dates,
            r,
            w,
            dates[-1],
            models=models,
            horizon=4,
            n_sims=4000,
            seed=42,
            research_innovation_candidates=True,
        )
        out2 = innov.simulate_weekly_ofat(
            dates,
            r,
            w,
            dates[-1],
            models=models,
            horizon=4,
            n_sims=4000,
            seed=42,
            research_innovation_candidates=True,
        )
        self.assertEqual(out1, out2)
        self.assertEqual(out1["status"], "RESEARCH_ONLY")
        self.assertTrue(out1["paired_crn"])
        for name in models:
            rec = out1["models"][name]
            self.assertEqual(rec["status"], "RESEARCH_ONLY")
            self.assertIn("mc_se_var95", rec)
            self.assertIn("mc_se_es95", rec)
            self.assertGreaterEqual(rec["mc_se_var95"], 0.0)
            for lvl in ("0.95", "0.975", "0.99"):
                self.assertGreaterEqual(rec["tail"][lvl]["es_loss"], rec["tail"][lvl]["var_loss"] - 1e-12)

        # Verify joint FHS pool preserves cross-asset residual correlation (not independent draws)
        self.assertGreater(out1["residual_diagnostics"]["mean_offdiag_residual_corr"], 0.5)

    def test_weekly_ofat_rejects_collinear_non_psd_covariance(self):
        dates, r, w = _make_weekly_panel(n=120, seed=2302)
        # Make column 1 exact duplicate of column 0 -> singular correlation matrix
        bad = np.column_stack([r[:, 0], r[:, 0]])
        out = innov.simulate_weekly_ofat(
            dates,
            bad,
            w,
            dates[-1],
            models=("GARCH_CONSTRAINED_NORMAL", "GARCH_CONSTRAINED_FHS_BLOCK"),
            horizon=1,
            n_sims=2000,
            seed=42,
            shrink=0.0,
            research_innovation_candidates=True,
        )
        self.assertEqual(out["models"]["GARCH_CONSTRAINED_NORMAL"]["status"], "UNAVAILABLE")
        self.assertEqual(out["models"]["GARCH_CONSTRAINED_NORMAL"]["reason"], "INVALID_OR_ILL_CONDITIONED_COVARIANCE")


if __name__ == "__main__":
    unittest.main()
