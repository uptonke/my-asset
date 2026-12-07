# Optimizer Stress Test v1.7

- Status: `OK`
- Candidate count: `9`

| Candidate | Source | Worst scenario | Average scenario | Turnover vs current |
|---|---:|---:|---:|---:|
| current_weight | skfolio/baseline | -25.332% | -17.351% | 0.0% |
| inverse_vol_baseline | skfolio/baseline | -19.256% | -13.108% | 26.61% |
| riskfolio_risk_parity_mv | Riskfolio-Lib | -16.648% | -11.461% | 33.81% |
| riskfolio_hrp_mv | Riskfolio-Lib | -11.746% | -7.788% | 45.62% |
| skfolio_cvar_minimize | skfolio/baseline | -3.122% | -2.458% | 79.21% |
| riskfolio_cvar_minimize | Riskfolio-Lib | -3.122% | -2.458% | 79.21% |
| scipy_min_variance_fallback | skfolio/baseline | -2.488% | -1.907% | 79.94% |
| riskfolio_min_variance | Riskfolio-Lib | -2.429% | -1.872% | 80.15% |
| skfolio_min_variance | skfolio/baseline | -2.427% | -1.87% | 80.16% |