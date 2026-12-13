# Riskfolio-Lib Sandbox v1.2

- Status: `OK`
- Mode: `sandbox_only`
- Strict sample: `564`
- Period: `2025-05-28 → 2026-12-13`
- Asset count: `15`

| Portfolio | Status | Ann Vol | VaR95 | ES95 | MDD | Turnover vs Current |
|---|---:|---:|---:|---:|---:|---:|
| current_weight | OK | 11.97% | 1.048% | 1.894% | -14.36% | 0.0% |
| inverse_vol_baseline | OK | 9.43% | 0.895% | 1.526% | -9.71% | 26.45% |
| scipy_min_variance_fallback | OK | 4.65% | 0.359% | 0.707% | -2.99% | 79.63% |
| riskfolio_min_variance | OK | 4.65% | 0.358% | 0.707% | -2.99% | 79.76% |
| riskfolio_cvar_minimize | OK | 4.75% | 0.345% | 0.697% | -2.8% | 79.07% |
| riskfolio_risk_parity_mv | OK | 8.18% | 0.822% | 1.337% | -8.74% | 33.8% |
| riskfolio_hrp_mv | OK | 6.39% | 0.599% | 1.018% | -4.98% | 45.78% |