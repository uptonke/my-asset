"""Synthetic tests for offline MC standardized innovation diagnostics (RESEARCH_ONLY)."""
import math
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from scipy import integrate
from scipy.stats import gennorm, norm, t as student_t

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import monte_carlo_innovation_diagnostics as diag  # noqa: E402


def _source_meta(**overrides):
    base = {
        "series_id": "SYNTH_PORTFOLIO_TWD",
        "frequency": "daily",
        "currency": "TWD",
        "return_basis": "ADJUSTED_TOTAL_RETURN_PROXY",
        "pit_certified": False,
    }
    base.update(overrides)
    return base


def _cond_meta(**overrides):
    base = {
        "mean_model": "SAMPLE_MEAN",
        "variance_model": "GARCH11_QML_VT",
        "burn_in": 26,
        "variance_params": {"alpha": 0.08, "beta": 0.88},
    }
    base.update(overrides)
    return base


class MathematicalIdentityTests(unittest.TestCase):
    def test_student_t_unit_variance_and_three_sigma_tail_probability(self):
        # Independent analytical check: unit-variance t(5) left tail beyond 3 sigma
        # P(sqrt(3/5) * T_5 < -3) = F_{t_5}(-sqrt(15)) ~= 0.0058599 (~0.586%) vs Normal ~0.135%
        p_t5 = diag.candidate_cdf("STUDENT_T", np.array([-3.0]), {"nu": 5.0})[0]
        p_norm = diag.candidate_cdf("NORMAL", np.array([-3.0]), {})[0]
        expected_t5 = float(student_t.cdf(-math.sqrt(15.0), df=5.0))
        expected_norm = float(norm.cdf(-3.0))
        self.assertAlmostEqual(p_t5, expected_t5, places=10)
        self.assertAlmostEqual(p_t5, 0.00586, places=4)
        self.assertAlmostEqual(p_norm, expected_norm, places=10)
        self.assertAlmostEqual(p_norm, 0.00135, places=4)
        self.assertGreater(p_t5, 4.0 * p_norm)

    def test_skewed_t_and_ged_zero_mean_unit_variance_and_closed_form_es(self):
        # Independent numerical quadrature verification of density, mean=0, var=1, CDF/PPF inverse, and ES
        for nu, lam in ((5.0, -0.35), (8.0, 0.25), (6.0, 0.0)):
            params = {"nu": nu, "lam": lam}
            pdf = lambda z: float(np.exp(diag.candidate_logpdf("SKEWED_T", np.array([z]), params)[0]))
            m0, _ = integrate.quad(pdf, -np.inf, np.inf, limit=120)
            m1, _ = integrate.quad(lambda z: z * pdf(z), -np.inf, np.inf, limit=120)
            m2, _ = integrate.quad(lambda z: z * z * pdf(z), -np.inf, np.inf, limit=120)
            self.assertAlmostEqual(m0, 1.0, places=7)
            self.assertAlmostEqual(m1, 0.0, places=7)
            self.assertAlmostEqual(m2, 1.0, places=6)
            for p in (0.01, 0.025, 0.05):
                q = float(diag.candidate_ppf("SKEWED_T", np.array([p]), params)[0])
                c = float(diag.candidate_cdf("SKEWED_T", np.array([q]), params)[0])
                self.assertAlmostEqual(c, p, places=8)
                es_analytic = diag.candidate_lower_tail_expectation("SKEWED_T", p, params)
                num_tail, _ = integrate.quad(lambda z: z * pdf(z), -np.inf, q, limit=120)
                self.assertAlmostEqual(es_analytic, num_tail / p, places=6)
                self.assertLessEqual(es_analytic, q)

        for beta in (1.0, 1.3, 2.0, 3.0):
            params = {"beta": beta}
            pdf = lambda z: float(np.exp(diag.candidate_logpdf("GED", np.array([z]), params)[0]))
            m0, _ = integrate.quad(pdf, -40, 40, limit=120)
            m1, _ = integrate.quad(lambda z: z * pdf(z), -40, 40, limit=120)
            m2, _ = integrate.quad(lambda z: z * z * pdf(z), -40, 40, limit=120)
            self.assertAlmostEqual(m0, 1.0, places=6)
            self.assertAlmostEqual(m1, 0.0, places=6)
            self.assertAlmostEqual(m2, 1.0, places=5)
            for p in (0.01, 0.025, 0.05):
                q = float(diag.candidate_ppf("GED", np.array([p]), params)[0])
                c = float(diag.candidate_cdf("GED", np.array([q]), params)[0])
                self.assertAlmostEqual(c, p, places=8)
                es_analytic = diag.candidate_lower_tail_expectation("GED", p, params)
                num_tail, _ = integrate.quad(lambda z: z * pdf(z), -40, q, limit=120)
                self.assertAlmostEqual(es_analytic, num_tail / p, places=5)
                self.assertLessEqual(es_analytic, q)

        # GED(beta=2.0) must match standard Normal exactly
        q_ged2 = float(diag.candidate_ppf("GED", np.array([0.05]), {"beta": 2.0})[0])
        q_norm = float(norm.ppf(0.05))
        self.assertAlmostEqual(q_ged2, q_norm, places=10)
        self.assertAlmostEqual(
            diag.candidate_lower_tail_expectation("GED", 0.05, {"beta": 2.0}),
            diag.candidate_lower_tail_expectation("NORMAL", 0.05, {}),
            places=10,
        )

    def test_skewed_t_matches_arch_library_reference(self):
        from arch.univariate.distribution import SkewStudent

        ref = SkewStudent()
        grid = np.linspace(-4.0, 4.0, 17)
        for nu, lam in ((5.0, -0.3), (8.0, 0.25)):
            ours_ll = diag.candidate_logpdf("SKEWED_T", grid, {"nu": nu, "lam": lam})
            arch_ll = ref.loglikelihood(np.array([nu, lam]), grid, np.ones_like(grid), individual=True)
            np.testing.assert_allclose(ours_ll, arch_ll, rtol=1e-7, atol=1e-7)
            ours_ppf = diag.candidate_ppf("SKEWED_T", np.array([0.01, 0.05, 0.95]), {"nu": nu, "lam": lam})
            arch_ppf = ref.ppf(np.array([0.01, 0.05, 0.95]), np.array([nu, lam]))
            np.testing.assert_allclose(ours_ppf, arch_ppf, rtol=1e-7, atol=1e-7)


class KnownDistributionRecoveryAndDiagnosticsTests(unittest.TestCase):
    def test_recovers_heavy_tail_student_t_and_beats_normal_aic(self):
        rng = np.random.default_rng(1201)
        z = student_t.rvs(df=5.0, size=2000, random_state=rng) * math.sqrt(3.0 / 5.0)
        res = diag.diagnose_innovations(
            z,
            as_of="2026-12-22",
            train_start="2020-01-01",
            train_end="2026-12-22",
            n_raw=2026,
            source_identity=_source_meta(),
            conditional_spec=_cond_meta(),
        )
        self.assertEqual(res["status"], "RESEARCH_ONLY")
        self.assertTrue(res["research_only"])
        self.assertFalse(res["execution_permission"])
        self.assertFalse(res["promotion_authorized"])
        cand_t = res["candidates"]["STUDENT_T"]
        cand_n = res["candidates"]["NORMAL"]
        self.assertEqual(cand_t["fit_status"], "FIT_OK")
        self.assertTrue(cand_t["unit_variance_verified"])
        self.assertTrue(cand_t["likelihood_comparable"])
        self.assertAlmostEqual(cand_t["params"]["nu"], 5.0, delta=0.8)
        self.assertLess(cand_t["aic"], cand_n["aic"] - 20.0)
        # Default GoF must be DESCRIPTIVE_ONLY with p-values withheld
        self.assertEqual(cand_t["gof"]["calibration_mode"], "DESCRIPTIVE_ONLY")
        self.assertIsNone(cand_t["gof"]["ks_p"])
        self.assertIsNone(cand_t["gof"]["ad_p"])
        # Nonparametric & GPD tail must not claim comparable full-support likelihood
        self.assertFalse(res["candidates"]["EMPIRICAL"]["likelihood_comparable"])
        self.assertFalse(res["candidates"]["GPD_TAIL"]["likelihood_comparable"])
        self.assertEqual(len(res["empirical_qq"]), len(res["qq_grid_probs"]))
        self.assertEqual(len(cand_t["qq_theoretical"]), len(res["qq_grid_probs"]))

    def test_recovers_skewed_t_asymmetry_and_ged_shape(self):
        rng = np.random.default_rng(1202)
        u = rng.uniform(1e-6, 1.0 - 1e-6, size=2500)
        z_skew = diag.candidate_ppf("SKEWED_T", u, {"nu": 6.0, "lam": -0.35})
        res_skew = diag.diagnose_innovations(
            z_skew,
            as_of="2026-12-22",
            train_start="2019-01-01",
            train_end="2026-12-22",
            n_raw=2526,
            source_identity=_source_meta(),
            conditional_spec=_cond_meta(),
        )
        sk = res_skew["candidates"]["SKEWED_T"]
        self.assertEqual(sk["fit_status"], "FIT_OK")
        self.assertAlmostEqual(sk["params"]["nu"], 6.0, delta=1.2)
        self.assertAlmostEqual(sk["params"]["lam"], -0.35, delta=0.10)
        self.assertLess(sk["aic"], res_skew["candidates"]["STUDENT_T"]["aic"] - 10.0)

        rng2 = np.random.default_rng(1203)
        beta_true = 1.25
        scale_true = math.sqrt(math.gamma(1.0 / beta_true) / math.gamma(3.0 / beta_true))
        z_ged = gennorm.rvs(beta=beta_true, scale=scale_true, size=2500, random_state=rng2)
        res_ged = diag.diagnose_innovations(
            z_ged,
            as_of="2026-12-22",
            train_start="2019-01-01",
            train_end="2026-12-22",
            n_raw=2526,
            source_identity=_source_meta(),
            conditional_spec=_cond_meta(),
        )
        gd = res_ged["candidates"]["GED"]
        self.assertEqual(gd["fit_status"], "FIT_OK")
        self.assertAlmostEqual(gd["params"]["beta"], beta_true, delta=0.15)
        self.assertLess(gd["aic"], res_ged["candidates"]["NORMAL"]["aic"] - 15.0)

    def test_detects_residual_dependence_on_unfiltered_garch_series(self):
        rng = np.random.default_rng(1204)
        n = 600
        h = np.empty(n)
        r = np.empty(n)
        h[0] = 1.0
        for i in range(n):
            r[i] = math.sqrt(h[i]) * rng.normal()
            if i + 1 < n:
                h[i + 1] = 0.05 + 0.18 * (r[i] ** 2) + 0.77 * h[i]
        # Pass raw clustered series pretending it is standardized z
        z_bad = (r - r.mean()) / r.std(ddof=1)
        res = diag.diagnose_innovations(
            z_bad,
            as_of="2026-12-22",
            train_start="2024-01-01",
            train_end="2026-12-22",
            n_raw=600,
            source_identity=_source_meta(),
            conditional_spec=_cond_meta(variance_model="UNFILTERED_RAW_TEST"),
        )
        self.assertTrue(res["residual_dependence"]["iid_assumption_warning"])

    def test_bootstrap_calibrated_gof_is_deterministic_and_explicit(self):
        rng = np.random.default_rng(1205)
        z = rng.normal(size=400)
        r1 = diag.diagnose_innovations(
            z,
            as_of="2026-12-22",
            train_start="2025-01-01",
            train_end="2026-12-22",
            n_raw=426,
            source_identity=_source_meta(),
            conditional_spec=_cond_meta(),
            candidates=("NORMAL", "STUDENT_T"),
            calibrate_bootstrap=True,
            bootstrap_reps=199,
            bootstrap_seed=777,
        )
        r2 = diag.diagnose_innovations(
            z,
            as_of="2026-12-22",
            train_start="2025-01-01",
            train_end="2026-12-22",
            n_raw=426,
            source_identity=_source_meta(),
            conditional_spec=_cond_meta(),
            candidates=("NORMAL", "STUDENT_T"),
            calibrate_bootstrap=True,
            bootstrap_reps=199,
            bootstrap_seed=777,
        )
        self.assertEqual(r1, r2)
        gof_t = r1["candidates"]["STUDENT_T"]["gof"]
        self.assertEqual(gof_t["calibration_mode"], "PARAMETRIC_BOOTSTRAP_CALIBRATED")
        self.assertIsNotNone(gof_t["ks_p"])
        self.assertGreater(gof_t["ks_p"], 0.05)


class DiagnosticsNegativeControlsTests(unittest.TestCase):
    def test_rejects_invalid_parameters_and_domains_without_silent_normal_fallback(self):
        with self.assertRaisesRegex(ValueError, "INVALID_STUDENT_DF"):
            diag.candidate_logpdf("STUDENT_T", np.array([0.0]), {"nu": 2.0})
        with self.assertRaisesRegex(ValueError, "INVALID_STUDENT_DF"):
            diag.candidate_logpdf("STUDENT_T", np.array([0.0]), {"nu": 1.5})
        with self.assertRaisesRegex(ValueError, "INVALID_SKEW_PARAMETER"):
            diag.candidate_logpdf("SKEWED_T", np.array([0.0]), {"nu": 5.0, "lam": 1.0})
        with self.assertRaisesRegex(ValueError, "INVALID_SKEW_PARAMETER"):
            diag.candidate_logpdf("SKEWED_T", np.array([0.0]), {"nu": 5.0, "lam": -1.05})
        with self.assertRaisesRegex(ValueError, "INVALID_GED_SHAPE"):
            diag.candidate_logpdf("GED", np.array([0.0]), {"beta": 0.0})

    def test_rejects_nonfinite_constant_short_and_nonconverged_inputs(self):
        # Nonfinite
        bad_nan = np.array([0.1, float("nan"), -0.2] * 30)
        res_nan = diag.diagnose_innovations(
            bad_nan,
            as_of="2026-12-22",
            train_start="2025-01-01",
            train_end="2026-12-22",
            n_raw=90,
            source_identity=_source_meta(),
            conditional_spec=_cond_meta(),
        )
        self.assertEqual(res_nan["status"], "BLOCKED")
        self.assertEqual(res_nan["reason"], "NONFINITE_INPUT")

        # Constant series
        res_const = diag.diagnose_innovations(
            np.ones(120),
            as_of="2026-12-22",
            train_start="2025-01-01",
            train_end="2026-12-22",
            n_raw=120,
            source_identity=_source_meta(),
            conditional_spec=_cond_meta(),
        )
        self.assertEqual(res_const["status"], "BLOCKED")
        self.assertEqual(res_const["reason"], "ZERO_VARIANCE")

        # Too short
        res_short = diag.diagnose_innovations(
            np.linspace(-1.0, 1.0, 20),
            as_of="2026-12-22",
            train_start="2025-01-01",
            train_end="2026-12-22",
            n_raw=20,
            source_identity=_source_meta(),
            conditional_spec=_cond_meta(),
        )
        self.assertEqual(res_short["status"], "BLOCKED")
        self.assertEqual(res_short["reason"], "INSUFFICIENT_SAMPLE")

        # Non-converged optimizer must report FIT_FAILED, never silently fall back to Normal
        rng = np.random.default_rng(1206)
        z = rng.normal(size=250)
        fake_fail = type("Res", (), {"success": False, "x": np.array([8.0]), "fun": 1e100})()
        with patch.object(diag, "minimize", return_value=fake_fail):
            res_nc = diag.diagnose_innovations(
                z,
                as_of="2026-12-22",
                train_start="2025-01-01",
                train_end="2026-12-22",
                n_raw=276,
                source_identity=_source_meta(),
                conditional_spec=_cond_meta(),
                candidates=("NORMAL", "STUDENT_T"),
            )
        self.assertEqual(res_nc["status"], "PARTIAL_RESEARCH")
        self.assertEqual(res_nc["candidates"]["STUDENT_T"]["fit_status"], "FIT_FAILED")
        self.assertEqual(res_nc["candidates"]["STUDENT_T"]["failure_code"], "FIT_NOT_CONVERGED")
        self.assertIsNone(res_nc["candidates"]["STUDENT_T"]["params"])

    def test_gpd_infinite_mean_withholds_es_and_reports_support(self):
        # Construct heavy-tailed residuals whose GPD fit has xi >= 1 or verify helper directly
        gpd_inf = diag.gpd_tail_from_params(threshold=1.5, fu=0.10, xi=1.15, beta=0.6)
        for level in ("0.95", "0.975", "0.99"):
            self.assertIsNotNone(gpd_inf["levels"][level]["var_z_loss"])
            self.assertIsNone(gpd_inf["levels"][level]["es_z_loss"])
            self.assertEqual(gpd_inf["levels"][level]["es_status"], "INFINITE_MEAN_XI_GE_1")

        # Negative xi must disclose finite upper loss endpoint
        gpd_fin = diag.gpd_tail_from_params(threshold=1.5, fu=0.10, xi=-0.25, beta=0.5)
        self.assertAlmostEqual(gpd_fin["finite_upper_endpoint_z_loss"], 1.5 - 0.5 / (-0.25), places=10)
        self.assertLess(
            gpd_fin["levels"]["0.99"]["var_z_loss"],
            gpd_fin["finite_upper_endpoint_z_loss"],
        )


if __name__ == "__main__":
    unittest.main()
