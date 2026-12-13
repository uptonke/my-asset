# Optimizer Stress Test v1.7

- Status: `OK`
- Candidate count: `9`

| Candidate | Source | Worst scenario | Average scenario | Turnover vs current |
|---|---:|---:|---:|---:|
| current_weight | skfolio/baseline | -25.345% | -17.358% | 0.0% |
| inverse_vol_baseline | skfolio/baseline | -19.218% | -13.084% | 26.45% |
| riskfolio_risk_parity_mv | Riskfolio-Lib | -16.436% | -11.318% | 33.8% |
| riskfolio_hrp_mv | Riskfolio-Lib | -11.571% | -7.674% | 45.78% |
| skfolio_cvar_minimize | skfolio/baseline | -3.083% | -2.421% | 79.07% |
| riskfolio_cvar_minimize | Riskfolio-Lib | -3.083% | -2.421% | 79.07% |
| riskfolio_min_variance | Riskfolio-Lib | -2.442% | -1.876% | 79.76% |
| scipy_min_variance_fallback | skfolio/baseline | -2.441% | -1.864% | 79.63% |
| skfolio_min_variance | skfolio/baseline | -2.439% | -1.873% | 79.77% |