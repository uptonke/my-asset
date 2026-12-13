# Risk Reduction Simulator v2.2

Generated at: `2026-12-13T06:26:06+00:00`

## Safety Boundary

- This is not a BUY / SELL list.
- execution_permission is always false in v2.2.
- No Supabase write.
- No official portfolio weight update.
- Human approval is mandatory before any real-world action.

## Summary

- Simulation count: `15`
- Risk reduction candidates: `5`
- Tradeoff reviews: `3`
- Best simulation: `v2_2_trim_BTC_USD_100pct_to_BOXX`
- Verdict: 有風險降低候選可進入 v2.3 約束檢查。

## Top Simulations

| Simulation | Verdict | Trim | Worst stress improvement | Avg stress improvement | ES proxy change | Vol proxy change | Score |
|---|---|---:|---:|---:|---:|---:|---:|
| `v2_2_trim_BTC_USD_100pct_to_BOXX` | `risk_reduction_candidate` | 8.513% | 4.699pp | 2.769pp | -0.193pp | -1.217pp | 11.678 |
| `v2_2_trim_QQQ_100pct_to_BOXX` | `risk_reduction_candidate` | 12.667% | 4.079pp | 1.376pp | -0.201pp | -1.268pp | 9.098 |
| `v2_2_trim_ETH_USD_100pct_to_BOXX` | `risk_reduction_candidate` | 4.738% | 2.615pp | 1.541pp | -0.056pp | -0.355pp | 6.265 |
| `v2_2_trim_BTC_USD_50pct_to_BOXX` | `risk_reduction_candidate` | 4.256% | 2.349pp | 1.384pp | -0.145pp | -0.915pp | 6.061 |
| `v2_2_trim_00981A_100pct_to_BOXX` | `risk_reduction_candidate` | 8.006% | 2.257pp | 1.003pp | -0.083pp | -0.523pp | 5.006 |
| `v2_2_trim_QQQ_50pct_to_BOXX` | `risk_reduction_candidate` | 6.333% | 2.039pp | 0.688pp | -0.153pp | -0.964pp | 4.788 |
| `v2_2_trim_ETH_USD_50pct_to_BOXX` | `risk_reduction_candidate` | 2.369% | 1.307pp | 0.77pp | -0.043pp | -0.272pp | 3.2 |
| `v2_2_trim_BTC_USD_25pct_to_BOXX` | `risk_reduction_candidate` | 2.128% | 1.175pp | 0.692pp | -0.083pp | -0.527pp | 3.081 |
| `v2_2_trim_00981A_50pct_to_BOXX` | `risk_reduction_candidate` | 4.003% | 1.129pp | 0.501pp | -0.064pp | -0.403pp | 2.607 |
| `v2_2_trim_QQQ_25pct_to_BOXX` | `risk_reduction_candidate` | 3.167% | 1.019pp | 0.343pp | -0.088pp | -0.557pp | 2.446 |
| `v2_2_trim_ETH_USD_25pct_to_BOXX` | `tradeoff_review` | 1.185% | 0.654pp | 0.385pp | -0.025pp | -0.159pp | 1.617 |
| `v2_2_trim_00981A_25pct_to_BOXX` | `tradeoff_review` | 2.002% | 0.564pp | 0.251pp | -0.037pp | -0.235pp | 1.327 |

## Method Notes

- Each simulation trims a fraction of one focus position and reallocates the trimmed weight to BOXX / cash equivalent.
- Stress improvements are deterministic scenario deltas, not forecasts.
- ES / volatility / MDD changes are proxy estimates, not a full covariance recomputation.
