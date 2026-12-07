# Constraint-Aware Rebalance Sandbox v2.3

Generated at: `2026-12-07T09:26:09+00:00`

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
| `v2_3_v2_1_inverse_vol_baseline` | v2.1_rebalance_candidate_generator | `constraint_pass_candidate_review` | 13.994% | 16.986% | 8.945% | 11.61% | 5.0% | BOXX UP 6.305pp; QQQ DOWN -3.103pp; 00981A DOWN -2.688pp; BTC-USD DOWN -2.647pp; VOO DOWN -2.389pp |
| `v2_3_v2_1_riskfolio_risk_parity_mv` | v2.1_rebalance_candidate_generator | `turnover_too_high_review_only` | 16.598% | 22.261% | 8.911% | 13.285% | 5.0% | BOXX UP 11.58pp; QQQ DOWN -4.0pp; VOO DOWN -3.589pp; BTC-USD DOWN -2.645pp; AVUV DOWN -2.581pp |
| `v2_3_v2_1_riskfolio_hrp_mv` | v2.1_rebalance_candidate_generator | `turnover_too_high_review_only` | 11.499% | 19.683% | 10.081% | 11.363% | 5.0% | BOXX UP 9.002pp; VOO DOWN -2.456pp; QQQ DOWN -2.0pp; BTC-USD DOWN -1.792pp; 00981A DOWN -1.671pp |
| `v2_3_from_v2_2_trim_BTC_USD_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `turnover_too_high_review_only` | 8.939% | 18.929% | 4.664% | 13.484% | 5.0% | BOXX UP 8.248pp; BTC-USD DOWN -8.248pp; GLDM UP 0.691pp; VOO DOWN -0.691pp |
| `v2_3_from_v2_2_trim_QQQ_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `turnover_too_high_review_only` | 13.244% | 23.234% | 12.912% | 13.484% | 5.0% | BOXX UP 12.553pp; QQQ DOWN -12.553pp; GLDM UP 0.691pp; VOO DOWN -0.691pp |
| `v2_3_from_v2_2_trim_ETH_USD_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 5.355% | 15.345% | 8.248% | 13.484% | 5.0% | BOXX UP 4.664pp; ETH-USD DOWN -4.664pp; GLDM UP 0.691pp; VOO DOWN -0.691pp |
| `v2_3_from_v2_2_trim_BTC_USD_50pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 4.815% | 14.805% | 8.788% | 13.484% | 5.0% | BOXX UP 4.124pp; BTC-USD DOWN -4.124pp; GLDM UP 0.691pp; VOO DOWN -0.691pp |
| `v2_3_from_v2_2_trim_00981A_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `turnover_too_high_review_only` | 9.14% | 19.13% | 12.912% | 5.035% | 5.0% | 00981A DOWN -8.449pp; BOXX UP 8.449pp; GLDM UP 0.691pp; VOO DOWN -0.691pp |
| `v2_3_from_v2_2_trim_QQQ_50pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 6.968% | 16.958% | 12.912% | 13.484% | 5.0% | BOXX UP 6.277pp; QQQ DOWN -6.277pp; GLDM UP 0.691pp; VOO DOWN -0.691pp |
| `v2_3_from_v2_2_trim_ETH_USD_50pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 3.023% | 13.013% | 10.58% | 13.484% | 5.0% | BOXX UP 2.332pp; ETH-USD DOWN -2.332pp; GLDM UP 0.691pp; VOO DOWN -0.691pp |
| `v2_3_from_v2_2_trim_BTC_USD_25pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 2.753% | 12.743% | 10.85% | 13.484% | 5.0% | BOXX UP 2.062pp; BTC-USD DOWN -2.062pp; GLDM UP 0.691pp; VOO DOWN -0.691pp |
