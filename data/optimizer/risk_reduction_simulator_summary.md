# Risk Reduction Simulator v2.2

Generated at: `2026-12-13T11:37:33+00:00`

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
| `v2_2_trim_BTC_USD_100pct_to_BOXX` | `risk_reduction_candidate` | 8.381% | 4.626pp | 2.727pp | -0.187pp | -1.178pp | 11.483 |
| `v2_2_trim_QQQ_100pct_to_BOXX` | `risk_reduction_candidate` | 12.691% | 4.087pp | 1.379pp | -0.202pp | -1.275pp | 9.12 |
| `v2_2_trim_ETH_USD_100pct_to_BOXX` | `risk_reduction_candidate` | 4.702% | 2.595pp | 1.529pp | -0.055pp | -0.35pp | 6.215 |
| `v2_2_trim_BTC_USD_50pct_to_BOXX` | `risk_reduction_candidate` | 4.191% | 2.313pp | 1.364pp | -0.14pp | -0.887pp | 5.958 |
| `v2_2_trim_00981A_100pct_to_BOXX` | `risk_reduction_candidate` | 8.021% | 2.262pp | 1.005pp | -0.083pp | -0.525pp | 5.017 |
| `v2_2_trim_QQQ_50pct_to_BOXX` | `risk_reduction_candidate` | 6.346% | 2.043pp | 0.689pp | -0.154pp | -0.969pp | 4.8 |
| `v2_2_trim_ETH_USD_50pct_to_BOXX` | `risk_reduction_candidate` | 2.351% | 1.298pp | 0.765pp | -0.042pp | -0.268pp | 3.176 |
| `v2_2_trim_BTC_USD_25pct_to_BOXX` | `risk_reduction_candidate` | 2.095% | 1.157pp | 0.681pp | -0.081pp | -0.511pp | 3.029 |
| `v2_2_trim_00981A_50pct_to_BOXX` | `risk_reduction_candidate` | 4.011% | 1.131pp | 0.503pp | -0.064pp | -0.405pp | 2.613 |
| `v2_2_trim_QQQ_25pct_to_BOXX` | `risk_reduction_candidate` | 3.173% | 1.022pp | 0.345pp | -0.089pp | -0.56pp | 2.456 |
| `v2_2_trim_ETH_USD_25pct_to_BOXX` | `tradeoff_review` | 1.176% | 0.649pp | 0.382pp | -0.025pp | -0.157pp | 1.605 |
| `v2_2_trim_00981A_25pct_to_BOXX` | `tradeoff_review` | 2.005% | 0.565pp | 0.251pp | -0.037pp | -0.237pp | 1.33 |

## Method Notes

- Each simulation trims a fraction of one focus position and reallocates the trimmed weight to BOXX / cash equivalent.
- Stress improvements are deterministic scenario deltas, not forecasts.
- ES / volatility / MDD changes are proxy estimates, not a full covariance recomputation.
