# Risk Reduction Simulator v2.2

Generated at: `2026-12-13T12:12:27+00:00`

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
| `v2_2_trim_BTC_USD_100pct_to_BOXX` | `risk_reduction_candidate` | 8.387% | 4.63pp | 2.729pp | -0.187pp | -1.18pp | 11.493 |
| `v2_2_trim_QQQ_100pct_to_BOXX` | `risk_reduction_candidate` | 12.692% | 4.087pp | 1.379pp | -0.202pp | -1.275pp | 9.119 |
| `v2_2_trim_ETH_USD_100pct_to_BOXX` | `risk_reduction_candidate` | 4.693% | 2.591pp | 1.527pp | -0.055pp | -0.349pp | 6.205 |
| `v2_2_trim_BTC_USD_50pct_to_BOXX` | `risk_reduction_candidate` | 4.193% | 2.315pp | 1.365pp | -0.141pp | -0.888pp | 5.964 |
| `v2_2_trim_00981A_100pct_to_BOXX` | `risk_reduction_candidate` | 8.022% | 2.263pp | 1.006pp | -0.083pp | -0.525pp | 5.02 |
| `v2_2_trim_QQQ_50pct_to_BOXX` | `risk_reduction_candidate` | 6.346% | 2.044pp | 0.69pp | -0.154pp | -0.969pp | 4.802 |
| `v2_2_trim_ETH_USD_50pct_to_BOXX` | `risk_reduction_candidate` | 2.346% | 1.296pp | 0.764pp | -0.042pp | -0.267pp | 3.171 |
| `v2_2_trim_BTC_USD_25pct_to_BOXX` | `risk_reduction_candidate` | 2.097% | 1.158pp | 0.682pp | -0.081pp | -0.512pp | 3.032 |
| `v2_2_trim_00981A_50pct_to_BOXX` | `risk_reduction_candidate` | 4.011% | 1.131pp | 0.503pp | -0.064pp | -0.405pp | 2.613 |
| `v2_2_trim_QQQ_25pct_to_BOXX` | `risk_reduction_candidate` | 3.173% | 1.022pp | 0.345pp | -0.089pp | -0.56pp | 2.456 |
| `v2_2_trim_ETH_USD_25pct_to_BOXX` | `tradeoff_review` | 1.173% | 0.648pp | 0.382pp | -0.025pp | -0.156pp | 1.602 |
| `v2_2_trim_00981A_25pct_to_BOXX` | `tradeoff_review` | 2.005% | 0.566pp | 0.252pp | -0.037pp | -0.237pp | 1.332 |

## Method Notes

- Each simulation trims a fraction of one focus position and reallocates the trimmed weight to BOXX / cash equivalent.
- Stress improvements are deterministic scenario deltas, not forecasts.
- ES / volatility / MDD changes are proxy estimates, not a full covariance recomputation.
