# MC OPT 2.0.1–2.0.5 — parallel allocation research

## 2.0.1 legacy audit (source inspection; no change to legacy behavior)
Reviewed index.html, assets/js/src/00-bootstrap-and-cro.js (mcAvailableAssets), 40-actions-history-buffer.js (openMonteCarlo), 50-montecarlo-kelly.js (runMonteCarlo). The legacy button samples 5,000 portfolio weights using Math.random, not 5,000 return paths. Eligible holdings require positive beta and standard deviation. Hard buffer is excluded from the risky sleeve. Black–Litterman expected returns and regime assumptions feed a single-factor variance approximation, interpolated with the weighted sum of volatilities under stress. The calculation does not read ECON MC research/forecast results.

Findings (research risks, not runtime failure claims):
- The cap redistribution is limited to six passes and followed by normalization without rechecking bounds; if the number of risky assets times cap is below the risky budget, caps are infeasible by construction. No seed reproducibility.
- Clipping negative idiosyncratic variance to zero changes the assumed covariance model; volatility interpolation is not a fitted covariance matrix.
- Missing return inputs can become zero; zero-valued risk parameters can be replaced by defaults via JavaScript truthiness.
- Macro scenario moments and jump adjustments are assumptions, not observed calibrated return paths.
- Current-weight denominator uses stock value, not necessarily the same full-NAV basis as target weights.
- PSR/DSR are calculated from modeled optimal Sharpe and historical portfolio count; not realized candidate return-series significance. Number of random candidates does not establish independent trials.
- Kelly output and heuristic buffer ranges are not calibrated forecasts.
- Existing legacy optimizer is unchanged. These issues must be addressed before promoting any replacement.

## 2.0.2–5 research contract
New independent module uses the existing verified-identity full current holding cohort and matched latest contiguous weekly TWD simple total-return proxy sample. Select the longer valid canonical/extended panel using the existing overlap gate. Use 104 weeks if available, otherwise an explicitly descriptive 52-week lane; block if unavailable. No excluded risky asset frozen, no renormalizing missing assets; hold current cash fixed at zero assumed return (not RCTL target liquidity buffer). Historical vendor vintages are not certified PIT.

Sample covariance S with 20% diagonal shrinkage: C=0.8S+0.2diag(S). Positive definiteness checked; no matrix repair. Annualization is arithmetic mean times 52 and volatility times sqrt(52). All candidates share same data, objective-specific constraints and evaluation basis:
- Current weights as reference.
- Minimum variance: constrained SLSQP convex quadratic objective.
- Maximum Sharpe candidate: deterministic SLSQP from current/min-variance starts, zero cash return and weekly mean, no global optimality claim.
- Minimum empirical weekly ES95 plus one-off cost: Rockafellar–Uryasev LP with fractional tail mass. This is historical scenarios, not a 13-week Monte Carlo CVaR forecast.
- Long only, fixed risky budget, single asset cap max(20%, current weight) to avoid increasing preexisting concentration, one-way turnover <=10% (half L1), 25bp per side on gross traded notional. These are research choices, not user-approved investment policy. Cost is an upfront fraction of NAV, not annualized or charged each week. Only ES objective explicitly includes cost; others report cost and obey turnover cap.
- Compare weekly mean, annualized volatility, Sharpe at zero cash return, weekly historical ES, ES plus cost and weights on same sample; not a live or validated recommendation. 52/104 weeks imply only 2.6/5.2 tail observations. No synthetic data, no DCC production input, no CRO/legacy optimizer integration.

Deployment: merge after CI; manually run Update Private Performance Attribution with monte_carlo_research=true, then view RCTL -> MC Optimizer 2.0 parallel research. No new SQL/secrets; no ledger or forecast registry changes. Missing/failed research remains blocked; report is replaced by subsequent runs without the research opt-in, not automatically carried forward.

## Deferred
2.0.6 robust multi-specification optimization, 2.0.7 cost-aware walk-forward allocation evaluation with common sample and chronology, 2.0.8 governance and CRO shadow integration. No auto-promotion. Do not interpret in-sample optimization as allocation value.


## MC OPT 2.0.6a–e — predeclared robustness research

The v205 default solve is unchanged. All additional lanes use the same full current holding cohort and selected 52/104-week sample. Candidate weights are research-only. No DCC production input, no changes to execution or CRO.

- 2.0.6a: diagonal covariance shrinkage .1/.2/.4; same sample mean and 10% one-way cap. Compare min variance and maximum Sharpe candidate, eigenvalue/condition number, weights, distance from the same-name v205 baseline and risk under both own covariance and common .2 covariance.
- 2.0.6b: sample mean, 50% shrinkage toward the cross-sectional mean, last 26 weekly observations' mean; same .2 covariance. Compare maximum Sharpe candidates. Fit-specific expected returns/Sharpe are distinct from the common full-sample realized mean and baseline covariance metrics. These are research estimators, not forecasts with calibrated probability.
- 2.0.6c: convex epigraph minimax variance over three positive definite covariance specifications, with original fixed cash, long-only caps and 10% one-way turnover. SLSQP numerical solution, independently check feasibility and epigraph consistency and reject if worse than a known feasible baseline. No independent optimality certificate, no minimum-return constraint, not minimax ES or DCC. Compare all five candidates under three covariance by three mean specifications (nine descriptive combinations). Worst modeled Sharpe and lowest modeled return are diagnostics, not the robust objective.
- 2.0.6d: one-factor-at-a-time turnover caps 0/5/10/15/20% at 25bp each side; costs 0/25/50/100bp at 10% cap; shared baseline counted once, eight configurations × three objectives. Zero cap preserves exact current weights. Only ES objective optimizes cost; min variance and max Sharpe merely report it. No additional policy authorization, no dynamic execution slippage, no annualization of one-off cost.
- 2.0.6e: risk/return scatter using common evaluation basis, shortened ticker labels, signed weight delta and bars, robust candidate column, heatmap and raw covariance, binding turnover and short sample warnings.
- All reported metrics remain in-sample. The current 52-week case remains PARTIAL_RESEARCH even when every additional lane solves. Diagnostic failure does not remove the baseline; unavailable lanes are labeled. No ex-post model selection, no 2.0.7 walk-forward or 2.0.8 governance/CRO integration.
- Deploy via Update Private Performance Attribution with mc_optimizer_research=true, monte_carlo_research=false and the already enabled PUB_V135_ENABLED; no new SQL/variables. Validate v205 exact baseline with unchanged inputs, 6 covariance sensitivity rows, 3 mean sensitivity rows, 24 friction rows and five cross-spec candidates; confirm robust worst variance no higher than the known feasible candidates. Browser and production validation are separate from CI.
