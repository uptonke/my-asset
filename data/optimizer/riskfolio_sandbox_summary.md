# Riskfolio-Lib Sandbox v1.2

- Status: `OK`
- Mode: `sandbox_only`
- Strict sample: `559`
- Period: `2025-05-28 → 2026-12-07`
- Asset count: `15`

| Portfolio | Status | Ann Vol | VaR95 | ES95 | MDD | Turnover vs Current |
|---|---:|---:|---:|---:|---:|---:|
| current_weight | OK | 11.84% | 1.016% | 1.875% | -14.47% | 0.0% |
| inverse_vol_baseline | OK | 9.34% | 0.875% | 1.504% | -9.73% | 26.61% |
| scipy_min_variance_fallback | OK | 4.67% | 0.378% | 0.72% | -3.0% | 79.94% |
| riskfolio_min_variance | OK | 4.67% | 0.361% | 0.719% | -2.99% | 80.15% |
| riskfolio_cvar_minimize | OK | 4.77% | 0.351% | 0.709% | -2.82% | 79.21% |
| riskfolio_risk_parity_mv | OK | 8.18% | 0.759% | 1.337% | -8.84% | 33.81% |
| riskfolio_hrp_mv | OK | 6.41% | 0.602% | 1.017% | -5.06% | 45.62% |