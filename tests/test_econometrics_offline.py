"""Synthetic, network-free acceptance checks for offline ECON."""

import json
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from offline_econ import (
    diagnose_dependence,
    fit_factor_gmm,
    fit_two_pass,
    fit_var,
    fit_vecm,
    impulse_response,
    johansen_rank,
    shanken_covariance,
)
from offline_econ import test_stationarity as stationarity

ROOT = Path(__file__).parent / "fixtures/econ"


class Offline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = pd.read_csv(ROOT / "sample.csv")
        cls.r = cls.data[["r1", "r2", "r3"]]
        cls.f = cls.data[["f"]]
        cls.v = cls.data[["x", "y"]]
        cls.levels = cls.data[["a", "b"]]

    def ok(self, result):
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["status"], "OK", result.get("reason"))
        return result

    def test_guard(self):
        for bad in (self.f.drop(3), self.f.shift(), self.f * 0, self.f + np.inf):
            self.assertNotEqual(fit_factor_gmm(self.r, bad)["status"], "OK")
        self.assertNotEqual(
            fit_two_pass(self.r, self.f.set_axis(self.f.index + 1))["status"], "OK"
        )
        self.assertNotEqual(
            fit_two_pass(self.r, self.f, unit="percent")["status"], "OK"
        )
        self.assertNotEqual(fit_var(self.v.drop(3))["status"], "OK")

    def test_pricing(self):
        g = self.ok(fit_factor_gmm(self.r, self.f))
        self.assertEqual(g["df"], 2)
        self.assertAlmostEqual(g["p_value"], np.exp(-g["j"] / 2))
        exact = self.ok(fit_factor_gmm(self.r[["r1"]], self.f))
        self.assertIsNone(exact["p_value"])
        for intercept in (False, True):
            m = self.ok(fit_two_pass(self.r, self.f, intercept=intercept))
            self.assertEqual(len(m["premium"]), 1 + intercept)
            self.assertAlmostEqual(m["c"], m["premium"][-1] ** 2 / self.f.f.var())
        z = self.ok(
            shanken_covariance(
                pd.DataFrame({"p": [-2.0, 0.0, 2.0]}),
                pd.DataFrame({"f": [-1.0, 1.0, 0.0]}),
            )
        )
        self.assertAlmostEqual(z["cov"][0][0], 4 / 3)

    def test_diagnostics(self):
        d = self.ok(
            diagnose_dependence(
                pd.Series([1.0, 2.0, 3.0, 4.0, 5.0, 6.0]), lags=[1, 2], model_df=1
            )
        )
        self.assertAlmostEqual(d["acf"][0]["coefficient"], 0.5)
        self.assertAlmostEqual(d["pacf"][0]["coefficient"], 0.5)
        self.assertIsNone(d["ljung_box"][0]["p_value"])
        self.assertAlmostEqual(
            d["ljung_box"][1]["statistic"], 48 * (0.25 / 5 + (1 / 17.5) ** 2 / 4)
        )
        for kind in ("returns", "squared_returns", "residual", "squared_residual"):
            self.ok(diagnose_dependence(self.f.f, kind=kind))
        for lag in ("AIC", "BIC", 2):
            self.assertEqual(
                self.ok(stationarity(self.v.x, adf_lag=lag))["decision"], "STATIONARY"
            )
        self.assertEqual(
            self.ok(stationarity(self.levels.a))["decision"], "NONSTATIONARY"
        )

    def test_system(self):
        m = self.ok(fit_var(self.v, lag=1))
        np.testing.assert_allclose(
            m["coefs"][0], [[0.55, 0.12], [-0.15, 0.35]], atol=0.14
        )
        a = self.ok(impulse_response(self.v, lag=1, order=["x", "y"], draws=20))
        self.assertEqual(a, impulse_response(self.v, lag=1, order=["x", "y"], draws=20))
        self.assertEqual(a["orthogonal"][0][0][1], 0)
        self.assertNotEqual(
            self.ok(impulse_response(self.v, lag=1, order=["y", "x"], draws=20))[
                "orthogonal"
            ],
            a["orthogonal"],
        )
        self.assertEqual(self.ok(johansen_rank(self.v, lag=1))["rank"], 2)
        self.assertEqual(
            self.ok(johansen_rank(self.data[["a", "w"]], lag=1))["rank"], 0
        )
        self.assertEqual(self.ok(fit_vecm(self.levels, lag=1))["rank"], 1)
        self.assertNotEqual(fit_vecm(self.v, lag=1)["status"], "OK")

    def test_gretl(self):
        import hashlib

        self.assertEqual(
            hashlib.sha256((ROOT / "sample.csv").read_bytes()).hexdigest(),
            "c511749fe32679eebf3a18d627498f85ca63cd6f6031d3312ad6056022e8f409",
        )
        golden = np.loadtxt(ROOT / "golden.csv")
        s = self.ok(stationarity(self.v.x, adf_lag=2, kpss_lag=4))
        c = self.ok(fit_vecm(self.levels, lag=1))
        v = self.ok(fit_var(self.v, lag=1))
        ir = self.ok(
            impulse_response(self.v, lag=1, order=["x", "y"], horizon=2, draws=10)
        )
        m = self.ok(fit_two_pass(self.r, self.f))
        actual = np.r_[
            s["adf"]["statistic"],
            s["kpss"]["statistic"],
            c["trace"]["statistic"],
            c["max_eigen"]["statistic"],
            np.ravel(c["beta"]),
            np.ravel(c["alpha"]),
            np.vstack([v["intercept"], np.transpose(v["coefs"][0])]).flatten("F"),
            np.vstack(ir["orthogonal"]).flatten("F"),
            np.ravel(m["beta"]),
            m["premium"],
            m["cov"][0][0],
        ]
        np.testing.assert_allclose(actual, golden[:-6], rtol=1e-8, atol=1e-10)
        g = self.ok(fit_factor_gmm(self.r, self.f))
        np.testing.assert_allclose(
            np.r_[g["parameters"], g["j"]], golden[-6:], rtol=1e-5, atol=1e-7
        )

    def test_edge_cases(self):
        self.assertEqual(
            fit_vecm(self.data[["a", "w"]], lag=1)["reason"], "USE_DIFFERENCED_VAR"
        )
        for method in ("aic", "bic", "hqic"):
            self.ok(fit_var(self.v, lag=method))
        explosive = self.v.copy()
        explosive["x"] += 1.02 ** np.arange(len(explosive))
        self.assertEqual(
            impulse_response(explosive, order=["x", "y"], lag=1)["reason"],
            "UNSTABLE_VAR",
        )
        self.assertEqual(
            impulse_response(self.v, order=["y"])["reason"], "INVALID_ORDER"
        )
        self.assertEqual(
            fit_factor_gmm(self.r, self.f, hac_lag=-1)["status"], "UNAVAILABLE"
        )
        self.assertEqual(
            fit_two_pass(self.r, self.f.assign(copy=self.f.f))["status"], "UNAVAILABLE"
        )
        self.assertEqual(
            fit_factor_gmm(self.r[["r1"]], self.v)["status"], "UNAVAILABLE"
        )
        self.assertEqual(
            johansen_rank(self.v.assign(z=self.v.x))["status"], "UNAVAILABLE"
        )
        self.ok(fit_vecm(self.levels, lag=2))
        self.ok(fit_factor_gmm(self.r, self.f.assign(second=self.v.x / 100), hac_lag=0))
        idx = pd.date_range("2000", periods=len(self.v), freq="W")
        self.assertEqual(
            fit_var(self.v.set_axis(idx).drop(idx[20]))["status"], "UNAVAILABLE"
        )

    def test_bootstrap_gate(self):
        from unittest.mock import patch

        with patch(
            "offline_econ.econometrics_multivariate._stable",
            side_effect=[True] + [False] * 10,
        ):
            blocked = self.ok(
                impulse_response(self.v, lag=1, order=["x", "y"], draws=10)
            )
        self.assertEqual(blocked["unstable"], 10)
        self.assertIsNone(blocked["intervals"])
        self.assertTrue(blocked["warnings"])

    def test_white_noise_and_volatility(self):
        from arch import arch_model

        rng = np.random.default_rng(223)
        noise = rng.normal(size=600)
        self.assertFalse(
            self.ok(diagnose_dependence(pd.Series(noise)))["ljung_box"][-1][
                "significant_holm"
            ]
        )
        var = 1
        for t in range(1, len(noise)):
            var = 0.05 + 0.15 * noise[t - 1] ** 2 + 0.8 * var
            noise[t] *= np.sqrt(var)
        fit = arch_model(pd.Series(noise), mean="Zero", rescale=False).fit(disp="off")
        self.assertEqual(fit.convergence_flag, 0)
        residual = self.ok(diagnose_dependence(fit.std_resid, kind="squared_residual"))
        from scipy.stats import chi2

        squared = fit.std_resid**2
        centered = squared - squared.mean()
        rho = [
            centered.to_numpy()[h:] @ centered.to_numpy()[:-h] / (centered @ centered)
            for h in range(1, 5)
        ]
        q = 600 * 602 * sum(r * r / (600 - h) for h, r in enumerate(rho, 1))
        self.assertAlmostEqual(residual["ljung_box"][2]["p_value"], chi2.sf(q, 4))

    def test_private_workspace(self):
        from offline_econ.workspace import project

        dates = (
            pd.date_range("2020-01-04", periods=104, freq="W-SAT")
            .strftime("%Y-%m-%d")
            .tolist()
        )
        names = ["global_equity", "taiwan_equity", "cash", "gold", "crypto"]
        panel = {
            "research_only": True,
            "execution_permission": False,
            "timestamps": dates,
            "columns": [
                "timestamp",
                "asset_id",
                "twd_total_return_proxy",
                "adjusted_price",
                "fx_rate",
            ],
            "rows": [],
        }
        for key, col in zip(names, ["f", "r1", "w", "r2", "r3"]):
            values = self.data[col].iloc[:104].to_numpy()
            if key == "cash":
                values = values / 10000
            price = 100 * np.cumprod(1 + values)
            panel["rows"].extend(
                [date, "benchmark:" + key, v, p, 1]
                for date, v, p in zip(dates, values, price)
            )
        result = project(panel)
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["end"], dates[-1])
        self.assertEqual(result["gmm"]["df"], 2)
        self.assertEqual(result["vecm"]["deterministic"], "co")
        self.assertIn("rank", result["baseline"])
        self.assertEqual(result["irf"]["status"], "OK")
        self.assertEqual(result["series"][0]["tests"]["status"], "OK")
        self.assertEqual(len(result["two_pass"]), 2)
        sample = self.data.iloc[:104]
        cash = sample.w / 10000
        market = sample.f - cash
        assets = sample[["r1", "r2", "r3"]].sub(cash, axis=0)
        beta = assets.apply(lambda series: series.cov(market)) / market.var()
        for intercept, model in enumerate(result["two_pass"]):
            fitted = beta * model["premium"][intercept]
            if intercept:
                fitted += model["premium"][0]
            np.testing.assert_allclose(
                model["pricing_error"], assets.mean() - fitted, atol=1e-12, rtol=1e-10
            )
        panel["rows"][-1][2] = None
        self.assertEqual(project(panel)["gmm"]["status"], "UNAVAILABLE")
        panel["execution_permission"] = True
        self.assertEqual(project(panel)["status"], "UNAVAILABLE")

    def test_unrestricted_constant(self):
        result = self.ok(fit_vecm(self.levels, lag=2, deterministic="co"))
        self.assertEqual(result["rank"], 1)
        actual = np.r_[result["trace"]["statistic"], result["max_eigen"]["statistic"],
                       np.ravel(result["beta"]), np.ravel(result["alpha"])]
        np.testing.assert_allclose(actual, np.loadtxt(ROOT / "johansen_co.csv"), rtol=1e-8, atol=1e-10)
        shifted = self.ok(johansen_rank(self.levels + [10, -5], lag=2, deterministic="co"))
        np.testing.assert_allclose(shifted["trace"]["statistic"], actual[:2])
        self.assertEqual(result["trace"]["critical_values"][0][1], 15.4943)

    def test_shanken_rounding(self):
        factors = pd.Series([-0.01, 0.0, 0.01])
        result = self.ok(shanken_covariance(2 * factors + 0.0001, factors))
        raw, adjusted = result["raw_se"][0], result["se"][0]
        self.assertAlmostEqual(raw**2, 0.0004 / 3, places=14)
        self.assertAlmostEqual(adjusted**2, 0.00040003 / 3, places=14)
        self.assertEqual(f"{raw:.3%}", f"{adjusted:.3%}")
        self.assertEqual(f"{raw:.4%}", f"{adjusted:.4%}")
        self.assertAlmostEqual((adjusted - raw) * 10000, 0.00433004583)

    def test_global_weekly_alignment(self):
        from econometrics_panel import panel_mark
        from offline_econ.workspace import global_alignment

        grid = pd.date_range("2024-03-23", periods=53, freq="W-SAT")
        sessions = grid - pd.Timedelta(days=1)
        sessions = sessions.where(
            sessions != pd.Timestamp("2024-03-29"), pd.Timestamp("2024-03-28")
        )
        prices = pd.Series(100 + np.arange(53) ** 2, index=sessions)
        fx = pd.Series(31 + np.arange(53) % 3, index=grid - pd.Timedelta(days=1))
        spec = {
            "kind": "benchmark",
            "bucket": "global_equity",
            "ticker": "VT",
            "currency": "USD",
            "config": {"proxies": {"global_equity": "VT"}},
        }

        def mark(day):
            return panel_mark(spec, {"fx": fx}, ({"global_equity": prices}, fx), day)

        rows = pd.DataFrame([mark(day) for day in grid])
        self.assertEqual(rows.price_date.iloc[1], "2024-03-28")
        self.assertEqual(rows.fx_date.iloc[1], "2024-03-29")
        rows["timestamp"] = grid.strftime("%Y-%m-%d")
        rows["asset_id"] = "benchmark:global_equity"
        rows["twd_total_return_proxy"] = (
            rows.adjusted_price * rows.fx_rate
        ).pct_change(fill_method=None)
        assets = [dict(spec, asset_id="benchmark:global_equity")]
        audit = global_alignment(assets, rows, grid[1:])
        self.assertEqual(audit["status"], "OK")
        self.assertEqual(audit["different_dates"], 1)
        self.assertEqual(audit["holiday_sessions"], 1)
        self.assertEqual(audit["verified"], 52)
        for name, marks in (
            ("fx", fx.values),
            ("usd", prices.values),
            ("twd", prices.values * fx.values),
        ):
            returns = np.diff(marks) / marks[:-1]
            centered = returns - returns.mean()
            expected = [
                centered[h:] @ centered[:-h] / (centered @ centered) for h in (1, 4)
            ]
            np.testing.assert_allclose(
                audit[name + "_acf"], expected, atol=1e-12, rtol=1e-10
            )
        for key, value in [
            ("fx_date", "2024-03-30"),
            ("fx_date", "2024-03-24"),
            ("price_date", "2024-03-29"),
            ("twd_total_return_proxy", 0.5),
        ]:
            changed = rows.copy()
            changed.loc[1, key] = value
            audit = global_alignment(assets, changed, grid[1:])
            self.assertEqual(audit["status"], "CHECK")
            self.assertLess(audit["verified"], 52)
        prices.drop(sessions[2], inplace=True)
        self.assertIsNone(mark(grid[2])["adjusted_price"])
