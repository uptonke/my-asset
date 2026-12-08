# MC 2.0–2.4 | isolated path simulation (RESEARCH_ONLY)

## 2.0 Audit of existing engine

Baseline: main.py at b1c8e517854bf1c17598178d6b441608b0903590,
simulate_jump_diffusion_tail. Existing implementation uses 13 weeks, 20,000
paths and seed 42 by default; scalar portfolio diffusion; independent asset
Poisson jumps based on asset-class policy assumptions; expected jump drag
compensated; weekly simple returns clipped to [-0.95, 3.0]. Existing variance
is historical portfolio variance, not variance net of jump risk. Compensation
addresses expected drift, not double-counted variance. Missing/short data can
return null fields and nonpositive volatility can fall back to 1% weekly.
These are limitations to audit, not a claim of a calibrated stochastic model.

Do not change main.py, chaos_meta, Daily Quant, alpha, optimizer, governance
or production metrics in this PR. Quantitative clipping sensitivity against
the legacy engine is not yet implemented; no claim of numerical equivalence.

## 2.1–2.4 Core

- Normal sample and fixed diagonal-shrinkage covariance; ill-conditioned
  matrices fail explicitly. The fixed 20% shrinkage coefficient is an
  engineering benchmark, not an optimal estimator or a reuse of a fitted
  econometrics covariance artifact.
- Multivariate standardized Student-t with common chi-square mixing and
  fixed df=5; same log-return covariance as the shrinkage Normal baseline.
- Optional independent log-return Poisson jumps, requiring explicit annual
  policy parameters per asset. Compensated in log units, not simple units.
  This is a sensitivity scenario, not fitted jumps or legacy parity.
- GARCH(1,1) Normal and per-asset GARCH-t: reuse the existing fitter on
  centered log returns in percentage points, transform variance and omega
  back to decimal units. Historical log-return shrinkage correlation is
  static; the t model uses Gaussian copula with fitted marginal dfs, not a
  Student-t copula and not DCC. No fallback if fitting fails.
- Filtered Historical Simulation: weekly EWMA 0.94, 26-week initialization,
  standardized centered residual vectors with circular moving-block
  resampling (default four weeks); update variance along each simulated path.
  This is EWMA-FHS, not GARCH-FHS.

Inputs: minimum 104 contiguous equal 7-day aligned observations ending at
explicit as-of; decimal TWD asset total returns or explicitly documented
total-return proxies; positive held weights summing to at most one. Cash
remainder has zero return. Caller must verify currency, total-return basis,
availability and PIT; the tool cannot certify these. Never commit private
input or output. No forward fill, missing asset drop, clipping, or automatic
rescaling of weights. Fixed weights rebalanced weekly without costs; no
shorts/leverage at portfolio level. Leveraged instruments may be inputs.
Not actual NAV reconstruction, actual portfolio forecasts, or trading approval.

Historical log-return drift is descriptive; Student-t log increments do not
have finite exponential moments. Report finite-sample quantiles, downside
ES and maximum drawdown, not theoretical expected terminal wealth.
VaR/ES are signed loss fractions (positive = loss); ES uses fractional
empirical tail mass. Drawdown is positive depth measured from initial wealth
and weekly peaks. Failure is explicit, including numerical overflow.
No model winner is selected. 20,000 default paths, maximum 100,000; convergence
testing and model selection are not yet implemented.

Example (local inputs, no network or database writes):
    python scripts/monte_carlo_research.py --csv private_weekly.csv \
      --weights '{"A":0.55,"B":0.35}' --as-of 2026-12-05 \
      --output private_mc.json --n-sims 20000

CSV requires date,A,B; one row per week ordered ascending. Jump model is
opt-in via --models JUMP_STRESS and --jump-policy with annual intensity,
log jump mean and log jump standard deviation for every held asset.

Tests:
    python -m unittest discover -s tests -p test_monte_carlo_research.py

## Follow-up gates (not implemented here)

- MC 2.0: replay legacy with exact inputs/seeds and compare clipping counts,
  downside metrics, and variance double counting; full parity and provenance.
- MC 2.2: integrate certified existing covariance panel and explicit
  currency/return-basis gates, without silently substituting a matrix.
- MC 2.3/2.4: real GARCH fit integration tests, residual correlation, GARCH-FHS.
- MC 2.5/2.6: same-origin walk-forward comparisons; VaR coverage and ES
  joint scoring, minimum tail count, convergence over seeds and path counts,
  parameter uncertainty, resource profiling.
- MC 2.7–3.0: DCC, tail dependence, regime switching and private CRO UI only
  after validation. No model promotion or automatic execution.
