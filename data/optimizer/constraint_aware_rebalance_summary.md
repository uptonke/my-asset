# Constraint-Aware Rebalance Sandbox v2.3

Generated at: `2026-12-13T12:12:27+00:00`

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
| `v2_3_v2_1_inverse_vol_baseline` | v2.1_rebalance_candidate_generator | `constraint_pass_candidate_review` | 13.805% | 17.201% | 9.032% | 11.475% | 5.0% | BOXX UP 6.159pp; QQQ DOWN -3.176pp; BTC-USD DOWN -2.722pp; 00981A DOWN -2.485pp; VOO DOWN -2.351pp |
| `v2_3_v2_1_riskfolio_risk_parity_mv` | v2.1_rebalance_candidate_generator | `turnover_too_high_review_only` | 16.524% | 22.706% | 8.964% | 13.089% | 5.0% | BOXX UP 11.664pp; QQQ DOWN -4.0pp; VOO DOWN -3.62pp; BTC-USD DOWN -2.745pp; AVUV DOWN -2.533pp |
| `v2_3_v2_1_riskfolio_hrp_mv` | v2.1_rebalance_candidate_generator | `turnover_too_high_review_only` | 11.4% | 20.044% | 10.202% | 11.089% | 5.0% | BOXX UP 9.002pp; VOO DOWN -2.428pp; QQQ DOWN -2.0pp; BTC-USD DOWN -1.832pp; 00981A DOWN -1.57pp |
| `v2_3_from_v2_2_trim_BTC_USD_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `turnover_too_high_review_only` | 9.013% | 19.429% | 4.693% | 13.127% | 5.0% | BOXX UP 8.387pp; BTC-USD DOWN -8.387pp; GLDM UP 0.626pp; VOO DOWN -0.626pp |
| `v2_3_from_v2_2_trim_QQQ_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `turnover_too_high_review_only` | 13.318% | 23.734% | 13.08% | 13.127% | 5.0% | BOXX UP 12.692pp; QQQ DOWN -12.692pp; GLDM UP 0.626pp; VOO DOWN -0.626pp |
| `v2_3_from_v2_2_trim_ETH_USD_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 5.319% | 15.735% | 8.387% | 13.127% | 5.0% | BOXX UP 4.693pp; ETH-USD DOWN -4.693pp; GLDM UP 0.626pp; VOO DOWN -0.626pp |
| `v2_3_from_v2_2_trim_BTC_USD_50pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 4.819% | 15.235% | 8.887% | 13.127% | 5.0% | BOXX UP 4.193pp; BTC-USD DOWN -4.193pp; GLDM UP 0.626pp; VOO DOWN -0.626pp |
| `v2_3_from_v2_2_trim_00981A_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `turnover_too_high_review_only` | 8.648% | 19.064% | 13.08% | 5.105% | 5.0% | 00981A DOWN -8.022pp; BOXX UP 8.022pp; GLDM UP 0.626pp; VOO DOWN -0.626pp |
| `v2_3_from_v2_2_trim_QQQ_50pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 6.972% | 17.388% | 13.08% | 13.127% | 5.0% | BOXX UP 6.346pp; QQQ DOWN -6.346pp; GLDM UP 0.626pp; VOO DOWN -0.626pp |
| `v2_3_from_v2_2_trim_ETH_USD_50pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 2.972% | 13.388% | 10.734% | 13.127% | 5.0% | BOXX UP 2.346pp; ETH-USD DOWN -2.346pp; GLDM UP 0.626pp; VOO DOWN -0.626pp |
| `v2_3_from_v2_2_trim_BTC_USD_25pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 2.723% | 13.139% | 10.983% | 13.127% | 5.0% | BOXX UP 2.097pp; BTC-USD DOWN -2.097pp; GLDM UP 0.626pp; VOO DOWN -0.626pp |
