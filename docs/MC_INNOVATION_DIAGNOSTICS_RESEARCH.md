# MC Innovation Distribution Diagnostics & OFAT Comparison (RESEARCH_ONLY)

**Status:** PROPOSED · RESEARCH_ONLY · NO MODEL PROMOTION · Version unallocated (extends MC 2.8.x / weekly MC 2.7.x without changing existing protocols).

## Scope and boundaries

This offline research extension addresses verified gaps identified against `main` (`b4c0e65636df38d41a678364a4500c801a5cc31c`) without duplicating existing FHS, EVT, GARCH, DCC, or scoring code:

- **Reused canonical engines (unchanged):**
  - Daily conditional dynamics & scoring: `scripts/monte_carlo_daily_garch_fhs.py`, `scripts/monte_carlo_daily_span_eval.py`, `scripts/monte_carlo_daily_contract.py`, `scripts/monte_carlo_daily_coverage.py`.
  - Weekly conditional dynamics, PSD checks, scoring & MCS: `scripts/monte_carlo_research.py`, `scripts/monte_carlo_garch_benchmarks.py`, `scripts/monte_carlo_backtest.py`, `scripts/monte_carlo_model_risk.py`.
  - Raw daily POT/GPD (`scripts/evt_robustness.py`), legacy `main.py` / `chaos_meta`, frozen ECON 1.7.13 fingerprinted files, weekly prospective tables (`mc_prospective_v2616`, `mc_dcc_prospective_v2712`), UI bundles, and operational workflows remain **untouched**.
- **Dependencies:** Uses only pinned repository dependencies (`numpy`, `scipy`, `statsmodels`, `jsonschema`). `distfit` is intentionally excluded (broad RSS-based search conflicts with bounded candidate governance and likelihood comparability).
- **Opt-in flag:** Candidate models and walk-forward runners require `research_innovation_candidates=True` (default `False`). No silent fallback to Normal on optimization or domain failures.

## Modules and schemas

| Artifact | Purpose |
| --- | --- |
| `scripts/monte_carlo_innovation_diagnostics.py` | Training-only diagnostics on standardized conditional innovations `z[t] = (r[t] - mu[t]) / sigma[t]`: moments, `Ljung-Box(z)`, `Ljung-Box(z^2)`, `ARCH-LM(z)` with `iid_assumption_warning`, exact zero-mean unit-variance MLE fits for `NORMAL`, `STUDENT_T` (`nu > 2`), Hansen (1994) `SKEWED_T` (`nu > 2, |lam| < 1`), `GED` (`beta > 0`), plus nonparametric `EMPIRICAL` and conditional left-tail `GPD_TAIL` (`likelihood_comparable=false`), ECDF/Q-Q grids, and KS/AD statistics (`DESCRIPTIVE_ONLY` by default; optional training-only parametric bootstrap calibration). |
| `scripts/monte_carlo_innovation_models.py` | Opt-in OFAT innovation comparators holding conditional `(mu[t], sigma[t])` fixed: daily 1-day (`GARCH11_NORMAL`, `GARCH11_T`, `GARCH11_SKEWT`, `GARCH11_GED`, `GARCH11_EVT`, `GARCH11_FHS`, `HISTORICAL_SIMULATION`) and weekly multivariate (`GARCH_CONSTRAINED_NORMAL`, `GARCH_CONSTRAINED_{T,SKEWT,GED}_COPULA_GAUSS` with paired CRN and PSD Cholesky factor, plus `GARCH_CONSTRAINED_FHS_BLOCK` with jointly aligned residual-vector block resampling). |
| `scripts/monte_carlo_innovation_eval.py` | Chronological train-only OFAT walk-forward harness reusing canonical Pinball, FZ0 (strict positive-ES common domain), Kupiec POF, Christoffersen independence (forbidden on non-contiguous span strata), span stratification (`all`, `span_eq_1`, `span_gt_1`), MCS (`n >= 100`, `expected_tail >= 5`, contiguous), and JSON Schema validation. |
| `schemas/monte_carlo/innovation_diagnostics.schema.json` | Typed schema (`MC_INNOVATION_DIAGNOSTICS_V1`) enforcing `research_only=true`, `execution_permission=false`, `promotion_authorized=false`. |
| `schemas/monte_carlo/innovation_walkforward.schema.json` | Typed schema (`MC_INNOVATION_WALKFORWARD_V1`) enforcing `winner_selected=false`, positive fractional loss convention, and explicit completion/exclusion accounting. |

## CLI and read-only acceptance usage

Both entry points default off, perform zero database writes, print only non-sensitive status codes to stdout, and write detailed JSON exclusively to a new mode-`0600` local file (refusing overwrite):

```bash
# Local CSV (zero network, zero Supabase)
PYTHONPATH=.:scripts python scripts/monte_carlo_innovation_eval.py \
  --mode daily --csv /private/daily_returns.csv --output /private/daily_innovation.json

PYTHONPATH=.:scripts python scripts/monte_carlo_innovation_eval.py \
  --mode weekly --csv /private/weekly_returns.csv \
  --weights '{"A":0.55,"B":0.35}' --output /private/weekly_innovation.json

# Opt-in read-only hook on existing private acceptance loader
PYTHONPATH=.:scripts python scripts/monte_carlo_acceptance.py \
  --innovation-diagnostics --output /private/mc_acceptance_innovations.json
```

## Verification and rollback

- Unit tests: `python -m unittest discover -s tests -p 'test_monte_carlo_innovation_*.py' -v` and `tests/test_monte_carlo_acceptance.py` (automatically included in `.github/workflows/monte-carlo-acceptance.yml` via `test_monte_carlo_*.py`).
- Offline synthetic correctness does **not** certify out-of-sample live performance, PIT vendor availability, statistical power, or model promotion eligibility.
- **Rollback:** Keep `research_innovation_candidates=False` / omit `--innovation-diagnostics`, or revert the isolated commits without touching immutable baselines, frozen ECON 1.7.13 files, or prospective archives.
