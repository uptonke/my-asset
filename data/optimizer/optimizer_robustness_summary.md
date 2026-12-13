# Optimizer Robustness v1.4

- Status: `OK`
- Strict sample: `564`
- Period: `2025-05-28 → 2026-12-13`
- Asset count: `15`

## Windows

| Window | Status | Sample | Period / Reason |
|---|---:|---:|---|
| 6M | OK | 126 | 2026-08-09 → 2026-12-13 |
| 1Y | OK | 252 | 2026-04-05 → 2026-12-13 |
| FULL_STRICT | OK | 564 | 2025-05-28 → 2026-12-13 |
| 2Y | OK | 504 | 2025-07-27 → 2026-12-13 |
| 3Y | OK | 564 | 2025-05-28 → 2026-12-13 |

## Method stability

| Method | Verdict | Available windows | Avg pairwise turnover | Max weight range | ES95 range | Ann vol range |
|---|---:|---:|---:|---:|---:|---:|
| current_weight | 穩定 | 5 | 0.0% | 0.0% | 0.821% | 2.47% |
| inverse_vol_baseline | 穩定 | 5 | 5.13% | 7.14% | 0.307% | 1.26% |
| riskfolio_cvar_minimize | 可觀察 | 5 | 9.95% | 16.27% | 0.263% | 1.46% |
| riskfolio_hrp_mv | 不穩定 | 5 | 19.63% | 32.24% | 0.536% | 2.99% |
| riskfolio_min_variance | 穩定 | 5 | 4.22% | 4.91% | 0.247% | 1.55% |
| riskfolio_risk_parity_mv | 可觀察 | 5 | 13.61% | 23.15% | 0.354% | 2.81% |
| scipy_min_variance_fallback | 穩定 | 5 | 4.37% | 4.5% | 0.246% | 1.55% |
| skfolio_cvar_minimize | 可觀察 | 5 | 9.95% | 16.27% | 0.263% | 1.46% |
| skfolio_min_variance | 穩定 | 5 | 4.21% | 4.91% | 0.247% | 1.55% |