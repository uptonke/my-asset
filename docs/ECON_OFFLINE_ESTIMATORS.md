# Offline ECON estimators

## Private report integration

Open 金融計量 → 金融計量研究 → 計量工具. The private report builder attaches an optional estimator_workspace v1 to the authenticated ECON detail on a full rebuild. Older reports need a new full build. MC-only refreshes reuse the original vintage. No new RPC, browser computation of estimates, public data file, trading authority or change to the frozen panel protocol is involved.

The projection uses the last 104 Saturday anchors (minimum 52), preserving gaps. Pricing subtracts the configured cash proxy from global equity and each of Taiwan equity, gold and crypto. The TWD cash proxy includes FX risk. The intercept setting affects only the second pass. Diagnostics and VAR use weekly TWD total-return proxies. Johansen uses log adjusted prices converted to TWD. Changing the direction of a shock retains global equity first in the Cholesky ordering. Missing series block dependent calculations independently.

Rollback the UI and producer change together. Existing clients ignore the optional field. The estimator library remains usable offline.

## Global weekly alignment

On a full rebuild the private workspace checks both endpoints of every displayed weekly return, including the preceding Saturday. The US session must match the XNYS calendar through Friday. The canonical FX observation must be dated Friday or up to four calendar days earlier. The primary TWD=X path normalizes UTC dates, while the fallback uses the provider timezone. Date labels cannot establish simultaneous closes or historical availability.

Reconcile TWD returns against consecutive adjusted price × FX levels with absolute tolerance 1e-12 and relative tolerance 1e-10. Report failed weeks without deleting them. Different equity and FX dates can be legitimate around holidays. When all weeks reconcile, compare lag 1 and 4 ACF for USD, FX and TWD on identical dates. This comparison cannot identify causality. No change to panel construction, original Holm families or the frozen protocol.

## Using the synthetic panel

Run Python from the repository root with `PYTHONPATH=scripts` and the existing project requirements.

```python
import pandas as pd
import offline_econ as econ

d = pd.read_csv("tests/fixtures/econ/sample.csv")
d.attrs["source"] = "synthetic-100"
r, f = d[["r1", "r2", "r3"]], d[["f"]]
gmm = econ.fit_factor_gmm(r, f)
two_pass = econ.fit_two_pass(r, f, intercept=True)
acf = econ.diagnose_dependence(d.x, kind="returns")
unit_root = econ.test_stationarity(d.a, deterministic="ct")
levels, stationary = d[["a", "b"]], d[["x", "y"]]
rank = econ.johansen_rank(levels)
vecm = econ.fit_vecm(levels)
var = econ.fit_var(stationary)
irf = econ.impulse_response(stationary, order=["x", "y"])
```

Use pandas Series or DataFrames with unique columns and ascending regular DatetimeIndex, PeriodIndex or consecutive integer observations. All inputs must have exactly the same index. Supply a source identifier via `attrs["source"]` or the result records “caller”. Use actual calendars before assigning integer periods. The library cannot detect omissions hidden by reindexing. No imputation, row dropping or automatic currency conversion. The caller must establish a common currency, frequency, vintage and point-in-time availability. Inspect `status` before reading results. `UNAVAILABLE` has a reason. `OK` indicates computation only. Warnings and diagnostics can still preclude interpretation.

## Conventions

- Pricing inputs are decimal excess returns and factor returns, in columns. The caller supplies excess returns directly. Explicit non-decimal units are rejected. The time-series OLS intercept is always included. Two-pass estimates use fixed full-sample betas and equal-weight period regressions. The optional cross-sectional intercept goes first. For standalone `shanken_covariance(premiums, factors, intercept=False)`, supply period premiums in factor order. Both sample covariances use T−1. With c equal to the squared factor-premium Mahalanobis norm, the corrected covariance is ((1+c) Cov(premiums) − c Cov(factors))/T. Pad factor covariance with a zero intercept row and column when applicable. Classical Shanken (1992) assumptions exclude overlapping-period HAC inference.
- GMM imposes the pricing restriction through e = R − B(f + δ). Parameters are asset-major B followed by δ and factor mean μ. The implied time-series intercept is Bδ and the risk premium is μ+δ. This avoids duplicating moments for unrestricted intercepts and pricing errors. For N assets and K factors stack each asset's e and e×f followed by f−μ. The N(K+1)+K moments and NK+2K parameters yield N−K degrees of freedom. Exactly identified models omit the p-value. Step one uses identity weighting. Step two uses the inverse uncentered Bartlett long-run second moment with denominator T, default lag 4. J uses this fixed second-step weight. Standard errors use the optimal-weight asymptotic covariance and delta method. Weak identification can invalidate interpretation even with full numerical rank.
- Dependence diagnostics square the supplied **unsquared** observations for `squared_returns` or `squared_residual`. For fitted GARCH use the standardized residual series with `residual` and `squared_residual`. ACF uses divisor n, PACF uses Yule–Walker MLE. Bartlett 95% intervals and zero-centered bands are separate from Holm-adjusted approximate white-noise tests. Specify lags below half the sample and a nonnegative model_df. Ljung–Box p-values are absent at nonpositive effective degrees of freedom.
- ADF uses AIC by default, BIC or a fixed integer lag. KPSS uses auto or a fixed integer bandwidth. Choose c for intercept or ct for intercept and trend. Joint decisions use 5%. Check KPSS table bounds. The system diagnostic checks both level specifications and first differences with an intercept.
- VAR includes a constant. The private workspace uses an unrestricted constant outside the cointegration relation (Johansen case 3, deterministic="co") for BIC selection, residualization, critical values and VECM fitting. The prior specification (deterministic="n", still the library default) is rerun on identical dates with its own BIC lag. Run gretlcli -b johansen_co.inp from tests/fixtures/econ for the case 3 reference. Select level lag p via bic (default), aic, hqic or a positive integer. Criteria compare 1 through at most 12 on a common sample. VECM uses p−1 lagged differences. Johansen uses squared canonical correlations of residualized changes and prior levels with statsmodels critical tables in 90/95/99% order. Explicit alignment is important at p=1 where statsmodels 0.14.6 coint_johansen gives trace 305.68 on this fixture versus gretl 303.88. Sequential 5% trace governs rank. Max-eigenvalue disagreement and uncertain I(1) evidence are warnings. Rank zero or full rank returns a VAR recommendation.
- Impulse arrays have axes horizon, response, shock in the explicit variable order. Ordinary responses use unit innovations. Recursive responses use a lower Cholesky factor of residual covariance with residual degrees of freedom. A stable VAR is required. Resample whole centered residual vectors, preserve the first p observations and refit at fixed lag. Defaults are horizons 0–20, seed 42 and 1,000 draws. Pointwise percentile intervals are withheld below 95% valid draws. Ordering is a modeling assumption and does not establish causality.

## Independent checks

Run `python -m unittest discover -s tests -p 'test_econometrics*.py'`. The frozen 400-row sample uses NumPy default_rng(100), nine independent standard-normal sequences, a one-factor panel, a stationary VAR(1), two random walks and a noisy multiple of the first walk. SHA-256 is checked in the test. These data establish numerical behavior only.

From `tests/fixtures/econ`, run `gretlcli -b oracle.inp` with gretl 2025a. Compare the resulting golden.csv in the gretl working directory with the committed file. Review differences before replacing any reference. The hansl script uses native tests and system fits, matrix OLS, a separate Gauss–Newton GMM solver, and Cholesky response recursion. The file stacks ADF/KPSS statistics, Johansen tests, normalized beta and alpha, VAR coefficients, responses at 0–2, two-pass betas, mean and corrected variance, GMM parameters and J in column-major order. Analytic comparisons use relative/absolute tolerances 1e-8/1e-10 for floating-point differences. Iterative GMM uses 1e-5/1e-7 for independent solver stopping rules. Bootstrap reproducibility is tested in Python. CI reads the frozen values without invoking gretl.
