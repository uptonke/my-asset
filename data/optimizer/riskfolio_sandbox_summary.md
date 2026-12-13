# Riskfolio-Lib Sandbox v1.2

- Status: `OK`
- Mode: `sandbox_only`
- Strict sample: `565`
- Period: `2025-05-28 → 2026-12-13`
- Asset count: `15`

| Portfolio | Status | Ann Vol | VaR95 | ES95 | MDD | Turnover vs Current |
|---|---:|---:|---:|---:|---:|---:|
| current_weight | OK | 11.93% | 1.041% | 1.89% | -14.32% | 0.0% |
| inverse_vol_baseline | OK | 9.42% | 0.893% | 1.526% | -9.72% | 26.36% |
| scipy_min_variance_fallback | OK | 4.64% | 0.359% | 0.707% | -2.99% | 79.62% |
| riskfolio_min_variance | OK | 4.64% | 0.357% | 0.707% | -2.99% | 79.74% |
| riskfolio_cvar_minimize | OK | 4.75% | 0.345% | 0.697% | -2.8% | 79.05% |
| riskfolio_risk_parity_mv | OK | 8.18% | 0.82% | 1.337% | -8.74% | 33.72% |
| riskfolio_hrp_mv | OK | 6.38% | 0.599% | 1.018% | -4.98% | 45.72% |