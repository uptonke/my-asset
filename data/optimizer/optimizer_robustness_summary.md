# Optimizer Robustness v1.4

- Status: `OK`
- Strict sample: `559`
- Period: `2025-05-28 → 2026-12-07`
- Asset count: `15`

## Windows

| Window | Status | Sample | Period / Reason |
|---|---:|---:|---|
| 6M | OK | 126 | 2026-08-04 → 2026-12-07 |
| 1Y | OK | 252 | 2026-03-31 → 2026-12-07 |
| FULL_STRICT | OK | 559 | 2025-05-28 → 2026-12-07 |
| 2Y | OK | 504 | 2025-07-22 → 2026-12-07 |
| 3Y | OK | 559 | 2025-05-28 → 2026-12-07 |

## Method stability

| Method | Verdict | Available windows | Avg pairwise turnover | Max weight range | ES95 range | Ann vol range |
|---|---:|---:|---:|---:|---:|---:|
| current_weight | 穩定 | 5 | 0.0% | 0.0% | 0.668% | 2.25% |
| inverse_vol_baseline | 穩定 | 5 | 5.25% | 7.16% | 0.244% | 1.07% |
| riskfolio_cvar_minimize | 可觀察 | 5 | 11.31% | 17.94% | 0.275% | 1.46% |
| riskfolio_hrp_mv | 不穩定 | 5 | 19.58% | 32.35% | 0.537% | 3.0% |
| riskfolio_min_variance | 穩定 | 5 | 4.95% | 5.64% | 0.259% | 1.55% |
| riskfolio_risk_parity_mv | 可觀察 | 5 | 13.12% | 22.47% | 0.376% | 2.74% |
| scipy_min_variance_fallback | 穩定 | 5 | 4.98% | 5.26% | 0.261% | 1.54% |
| skfolio_cvar_minimize | 可觀察 | 5 | 11.31% | 17.94% | 0.275% | 1.46% |
| skfolio_min_variance | 穩定 | 5 | 4.94% | 5.64% | 0.259% | 1.55% |