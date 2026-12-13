# Optimizer Stress Test v1.7

- Status: `OK`
- Candidate count: `9`

| Candidate | Source | Worst scenario | Average scenario | Turnover vs current |
|---|---:|---:|---:|---:|
| current_weight | skfolio/baseline | -25.287% | -17.312% | 0.0% |
| inverse_vol_baseline | skfolio/baseline | -19.22% | -13.086% | 26.36% |
| riskfolio_risk_parity_mv | Riskfolio-Lib | -16.438% | -11.32% | 33.72% |
| riskfolio_hrp_mv | Riskfolio-Lib | -11.572% | -7.675% | 45.72% |
| skfolio_cvar_minimize | skfolio/baseline | -3.083% | -2.421% | 79.05% |
| riskfolio_cvar_minimize | Riskfolio-Lib | -3.083% | -2.421% | 79.05% |
| riskfolio_min_variance | Riskfolio-Lib | -2.442% | -1.876% | 79.74% |
| scipy_min_variance_fallback | skfolio/baseline | -2.44% | -1.863% | 79.62% |
| skfolio_min_variance | skfolio/baseline | -2.439% | -1.873% | 79.75% |