# Constraint-Aware Rebalance Sandbox v2.3

Generated at: `2026-12-13T06:26:06+00:00`

## Safety Boundary

- This is not a BUY / SELL list.
- execution_permission is always false in v2.3.
- No Supabase write.
- No official portfolio weight update.
- Human approval is mandatory before any real-world action.

## Summary

- Total draft count: `11`
- Rebalance draft count: `3`
- Risk-reduction draft count: `8`
- Constraint pass count: `6`
- High-turnover review count: `5`
- Verdict: 有通過約束的觀察草案，但仍不得執行；下一步才是 Human Approval Layer。

## Drafts

| Draft | Source | Status | Turnover | Cash | Crypto | Taiwan | Gold | Top adjustments |
|---|---|---|---:|---:|---:|---:|---:|---|
| `v2_3_v2_1_inverse_vol_baseline` | v2.1_rebalance_candidate_generator | `constraint_pass_candidate_review` | 13.858% | 17.204% | 9.115% | 11.46% | 5.0% | BOXX UP 6.184pp; QQQ DOWN -3.164pp; BTC-USD DOWN -2.787pp; 00981A DOWN -2.476pp; VOO DOWN -2.347pp |
| `v2_3_v2_1_riskfolio_risk_parity_mv` | v2.1_rebalance_candidate_generator | `turnover_too_high_review_only` | 16.579% | 22.721% | 9.049% | 13.075% | 5.0% | BOXX UP 11.701pp; QQQ DOWN -4.0pp; VOO DOWN -3.607pp; BTC-USD DOWN -2.809pp; AVUV DOWN -2.521pp |
| `v2_3_v2_1_riskfolio_hrp_mv` | v2.1_rebalance_candidate_generator | `turnover_too_high_review_only` | 11.433% | 20.04% | 10.33% | 11.069% | 5.0% | BOXX UP 9.02pp; VOO DOWN -2.43pp; QQQ DOWN -2.0pp; BTC-USD DOWN -1.864pp; 00981A DOWN -1.566pp |
| `v2_3_from_v2_2_trim_BTC_USD_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `turnover_too_high_review_only` | 9.148% | 19.533% | 4.738% | 13.101% | 5.0% | BOXX UP 8.513pp; BTC-USD DOWN -8.513pp; GLDM UP 0.635pp; VOO DOWN -0.635pp |
| `v2_3_from_v2_2_trim_QQQ_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `turnover_too_high_review_only` | 13.302% | 23.687% | 13.251% | 13.101% | 5.0% | BOXX UP 12.667pp; QQQ DOWN -12.667pp; GLDM UP 0.635pp; VOO DOWN -0.635pp |
| `v2_3_from_v2_2_trim_ETH_USD_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 5.373% | 15.758% | 8.513% | 13.101% | 5.0% | BOXX UP 4.738pp; ETH-USD DOWN -4.738pp; GLDM UP 0.635pp; VOO DOWN -0.635pp |
| `v2_3_from_v2_2_trim_BTC_USD_50pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 4.891% | 15.276% | 8.995% | 13.101% | 5.0% | BOXX UP 4.256pp; BTC-USD DOWN -4.256pp; GLDM UP 0.635pp; VOO DOWN -0.635pp |
| `v2_3_from_v2_2_trim_00981A_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `turnover_too_high_review_only` | 8.641% | 19.026% | 13.251% | 5.095% | 5.0% | 00981A DOWN -8.006pp; BOXX UP 8.006pp; GLDM UP 0.635pp; VOO DOWN -0.635pp |
| `v2_3_from_v2_2_trim_QQQ_50pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 6.968% | 17.353% | 13.251% | 13.101% | 5.0% | BOXX UP 6.333pp; QQQ DOWN -6.333pp; GLDM UP 0.635pp; VOO DOWN -0.635pp |
| `v2_3_from_v2_2_trim_ETH_USD_50pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 3.004% | 13.389% | 10.882% | 13.101% | 5.0% | BOXX UP 2.369pp; ETH-USD DOWN -2.369pp; GLDM UP 0.635pp; VOO DOWN -0.635pp |
| `v2_3_from_v2_2_trim_BTC_USD_25pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 2.763% | 13.148% | 11.123% | 13.101% | 5.0% | BOXX UP 2.128pp; BTC-USD DOWN -2.128pp; GLDM UP 0.635pp; VOO DOWN -0.635pp |
