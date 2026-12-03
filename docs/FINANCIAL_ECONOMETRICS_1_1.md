# Financial Econometrics Research Framework — 1.0 / 1.1

## Scope and overlap audit

The release is the first increment, not the complete econometrics roadmap. No trading signals, production optimizer inputs, approval changes, official NAV edits, ledger edits, or new database writes. Only the existing private attribution report publish RPC persists results. No new workflow, migration, public financial data artifact, or external market fetch is introduced.

| Existing component | Reuse / boundary |
|---|---|
| scripts/build_forecast_feature_store.py | Latest daily cross-section; feature definitions are explicitly distinct from historical weekly panel. No historical score backfill. |
| scripts/build_alpha_research_sandbox.py | Current heuristic scores stay unchanged; no historic scores are inferred. |
| scripts/run_skfolio_sandbox.py | Current-holdings strict loader has forward-fill and static FX fallback; not appropriate for this missing-value-preserving panel. |
| scripts/build_performance_attribution.py, performance_market_data.py | Already-loaded market history; canonical prices, validated symbols/currencies, shared adjusted benchmark. |
| scripts/performance_coverage.py, performance_calendar.py, performance_portfolio_risk.py | Strict quote/session/FX validation, no unsupported market calendar. |
| scripts/performance_oos_extensions.py, performance_oos_coverage.py | Strict before-signal ledger membership and verified listing evidence; membership not an investable universe. |
| scripts/performance_pit_nav.py | Only original validated automated capture can supply historical weights and archived as-observed marks. |
| scripts/performance_active_risk.py, performance_actual_reconciliation.py | Same seven-day date convention; recorded actual Dietz return linked over intermediate observations, independent of benchmark coverage. |
| scripts/cost_walk_forward.py, performance_dynamic_oos.py | Existing chronological economic validation framework; no new forecasts are admitted in 1.1. |
| scripts/build_model_governance_dashboard.py | Public optimizer governance unchanged; private report contains independent research-only admission flags and component references. |

## Phase 1.0: weekly panel

Explicit full grid with unique asset_id + timestamp, all ledger-ever asset symbols, configured asset-class proxies, FX and recorded portfolio. Supports unbalanced data as nulls; complete adjusted-return dates reported separately (not gap-compressed for tests). 208 weekly intervals / 209 Saturday anchors at most; latest completed prior-day cutoff, not future marks. USD/TWD series shared across asset and benchmark panel returns. Provider-adjusted data are distribution-adjusted proxies; raw provider closes can be split-normalized. Funds lacking adjusted data have only price-return diagnostics. Exact raw close series for benchmarks are not fetched redundantly. No current valuation or factor features backfilled; historical eligibility stays null. Distinct symbol/currency pair; ambiguous identity blocks marks. Known listing boundaries honored. Price and FX quote dates recorded, original captured prices/weights separately timestamped. 

The historical source is a CURRENT vintage, not a versioned as-published archive. Market availability is null, training admission returns no rows. As-observed captured-price view uses the actual capture timestamp and does not imply complete historical investment universe or adjusted returns. Captured holdings are not proof of investability. Original historical weights are available only on exact validated automated capture dates; no current or last weights carried forward. Ledger-held-before-signal is retrospective, not eligible-at-signal. Future PIT archive plus membership evidence needed for predictive inference. No historical data was invented.

Feature units decimal; trailing 4/13/26/52-week TWD adjusted-return momentum, 26-week sample volatility annualized by sqrt(52), 52-week maximum drawdown including starting value, 52-week beta vs fixed global-equity proxy. All require complete contiguous returns in each window. These weekly features are not a reimplementation of the daily feature store scores. 

## Phase 1.1: diagnostics

Asset raw and adjusted price levels/log levels, local and TWD price simple/log returns, TWD adjusted simple/log returns; benchmark adjusted levels and TWD returns; FX levels and returns; recorded portfolio returns only, since contributions contaminate NAV levels. Use latest contiguous observed block (disclose trailing missing, all observations and exact dates); minimum 52 weeks, configurable (lower bound 30 for synthetic experiments). No gap compression. ADF c and ct for levels, c for returns; AIC lag search max 12 with sample cap; KPSS same deterministic specification, auto bandwidth, table-bound p-value warning. ADF unit-root null and KPSS stationarity null considered jointly at 5%; no proof of stationarity/nonstationarity or automatic differencing. ACF/PACF (Yule-Walker MLE), Ljung-Box and ARCH-LM on demeaned observed return series, configurable lag window, sample cap; Holm correction per test family per series. Approximate white-noise ACF/PACF p-values, not robust to every conditional variance process. Raw ADF/KPSS decisions descriptive, not cross-sectional significance claims. No residual tests before model fitting.

## JSON, UI, CI

- Private report key financial_econometrics: panel rows encoded with ordered columns, series diagnostics, human-readable summary_markdown, phase statuses, research governance flags. JSON Schema in schemas/econometrics/private_report.schema.json plus strict semantic key/time/permission validator; no public artifact.
- Financial Econometrics module under RISK with asset selection, coverage, ADF/KPSS, ACF/PACF charts, Ljung-Box, ARCH-LM, warnings and phase statuses. Existing cards/routes remain intact.
- Existing Validate Performance Attribution and Update Private Performance Attribution run deterministic tests. Already installed numpy/pandas/scipy/statsmodels; add jsonschema for standards-based structural validation. No arch/linearmodels dependency until relevant phases.
- Production publication still requires existing private workflow after merge. Actual historical coverage, payload size, runtime and browser rendering need live verification. GitHub CI synthetic tests are not production data certification.

## Remaining phases

1.0 remains PARTIAL until independently versioned historical market and investable universe archives are available. 1.1 diagnoses retrospective observations only. 1.2 AR/MA/ARMA/ARIMA (implemented below), 1.3 GARCH and risk scoring (implemented below), 1.4 panel factor estimators, 1.5 purged chronological validation and cost-aware economic adapters, 1.6 full UI/governance integration remain outstanding. Add candidate-specific convergence/parameter tests alongside each release. Statistical, OOS and economic validation separate; no model promotion based on in-sample fit or p-values.

## Phase 1.2: fixed time-series research

Implemented under the private report key time_series_models. Use one predeclared simple-return series per unique identity as in 1.1.1, with the latest contiguous block and trailing missing disclosure. Minimum training 52 weeks; final 8 consecutive observations are historical one-step expanding-window targets. Refit each origin using only its prior observations. Fixed zero and historical simple-mean baselines, AR(1), MA(1), ARMA(1,1) on percent log returns, and ARIMA(1,1,1) on a cumulative log-return index without drift (differencing that index recovers log returns; not an independent source of information). Convert predicted log return to simple return for common MAE/RMSE in percentage points; no bias adjustment. Nonconvergence and invalid parameters block a fold; any incomplete candidate has no aggregate metric. No best-model selection, future forecast output, or automated differencing. Last-origin training-only ADF/KPSS and residual LB/ARCH are descriptive; AIC/BIC are not comparable across different transformed likelihoods. Eight targets are too few to establish predictive skill. Current-vintage retrospective results remain non-PIT; 1.4–1.5 remain unimplemented, 1.6 partial. Existing archive and publisher unchanged. No new dependencies or public output.

## Phase 1.3: conditional volatility research

Same unique identities and latest contiguous simple-return block as 1.2, but at least 104 training weeks plus eight historical expanding one-step targets. Fixed zero mean; estimate conditional second moment of simple percentage-point returns; squared weekly return is a noisy proxy, not intraweek realized variance. Baselines: last 26 squared returns averaged, EWMA weekly lambda 0.94 seeded with first 26. GARCH(1,1) Normal and standardized Student-t, GJR-GARCH(1,1,1) Student-t, EGARCH(1,1,1) Student-t via pinned arch 8.0.0. Training-only RMS normalization undone for variance. Reject nonconvergence, nonfinite/nonpositive variances, invalid parameters, nonstationary GARCH/GJR persistence or unstable EGARCH log-variance beta; t nu must exceed 2. Descriptive squared standardized residual LB4 and ARCH4. Same-target QLIKE log(v)+r²/v and variance RMSE (pp²); any failed origin blocks aggregate comparison. QLIKE improvement is baseline loss minus candidate loss, not percent. Last historical origin volatility ratio versus 26-week baseline, descriptive fixed bands <=0.75 lower, >=1.5 elevated; not live forecast, VaR, ES or portfolio covariance. Eight targets cannot establish skill. No production optimizer, execution, approval, database migration or certified PIT admission.
