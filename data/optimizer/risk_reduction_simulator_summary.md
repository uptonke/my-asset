# Risk Reduction Simulator v2.2

Generated at: `2026-12-07T09:26:09+00:00`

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
| `v2_2_trim_BTC_USD_100pct_to_BOXX` | `risk_reduction_candidate` | 8.248% | 4.552pp | 2.683pp | -0.178pp | -1.127pp | 11.275 |
| `v2_2_trim_QQQ_100pct_to_BOXX` | `risk_reduction_candidate` | 12.553% | 4.042pp | 1.364pp | -0.195pp | -1.232pp | 8.998 |
| `v2_2_trim_ETH_USD_100pct_to_BOXX` | `risk_reduction_candidate` | 4.664% | 2.574pp | 1.517pp | -0.054pp | -0.341pp | 6.16 |
| `v2_2_trim_BTC_USD_50pct_to_BOXX` | `risk_reduction_candidate` | 4.124% | 2.276pp | 1.341pp | -0.134pp | -0.848pp | 5.844 |
| `v2_2_trim_00981A_100pct_to_BOXX` | `risk_reduction_candidate` | 8.449% | 2.382pp | 1.059pp | -0.092pp | -0.58pp | 5.304 |
| `v2_2_trim_QQQ_50pct_to_BOXX` | `risk_reduction_candidate` | 6.277% | 2.021pp | 0.682pp | -0.148pp | -0.937pp | 4.732 |
| `v2_2_trim_ETH_USD_50pct_to_BOXX` | `risk_reduction_candidate` | 2.332% | 1.287pp | 0.758pp | -0.041pp | -0.261pp | 3.145 |
| `v2_2_trim_BTC_USD_25pct_to_BOXX` | `risk_reduction_candidate` | 2.062% | 1.138pp | 0.671pp | -0.077pp | -0.489pp | 2.969 |
| `v2_2_trim_00981A_50pct_to_BOXX` | `risk_reduction_candidate` | 4.224% | 1.191pp | 0.529pp | -0.071pp | -0.446pp | 2.765 |
| `v2_2_trim_QQQ_25pct_to_BOXX` | `risk_reduction_candidate` | 3.138% | 1.01pp | 0.341pp | -0.086pp | -0.541pp | 2.418 |
| `v2_2_trim_ETH_USD_25pct_to_BOXX` | `tradeoff_review` | 1.166% | 0.643pp | 0.379pp | -0.024pp | -0.152pp | 1.587 |
| `v2_2_trim_00981A_25pct_to_BOXX` | `tradeoff_review` | 2.112% | 0.595pp | 0.264pp | -0.041pp | -0.261pp | 1.408 |

## Method Notes

- Each simulation trims a fraction of one focus position and reallocates the trimmed weight to BOXX / cash equivalent.
- Stress improvements are deterministic scenario deltas, not forecasts.
- ES / volatility / MDD changes are proxy estimates, not a full covariance recomputation.
