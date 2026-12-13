# Constraint-Aware Rebalance Sandbox v2.3

Generated at: `2026-12-13T11:37:33+00:00`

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
| `v2_3_v2_1_inverse_vol_baseline` | v2.1_rebalance_candidate_generator | `constraint_pass_candidate_review` | 13.809% | 17.204% | 9.034% | 11.475% | 5.0% | BOXX UP 6.162pp; QQQ DOWN -3.176pp; BTC-USD DOWN -2.719pp; 00981A DOWN -2.484pp; VOO DOWN -2.352pp |
| `v2_3_v2_1_riskfolio_risk_parity_mv` | v2.1_rebalance_candidate_generator | `turnover_too_high_review_only` | 16.528% | 22.71% | 8.966% | 13.088% | 5.0% | BOXX UP 11.668pp; QQQ DOWN -4.0pp; VOO DOWN -3.62pp; BTC-USD DOWN -2.742pp; AVUV DOWN -2.533pp |
| `v2_3_v2_1_riskfolio_hrp_mv` | v2.1_rebalance_candidate_generator | `turnover_too_high_review_only` | 11.403% | 20.046% | 10.204% | 11.088% | 5.0% | BOXX UP 9.004pp; VOO DOWN -2.428pp; QQQ DOWN -2.0pp; BTC-USD DOWN -1.831pp; 00981A DOWN -1.57pp |
| `v2_3_from_v2_2_trim_BTC_USD_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `turnover_too_high_review_only` | 9.008% | 19.422% | 4.702% | 13.126% | 5.0% | BOXX UP 8.381pp; BTC-USD DOWN -8.381pp; GLDM UP 0.627pp; VOO DOWN -0.627pp |
| `v2_3_from_v2_2_trim_QQQ_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `turnover_too_high_review_only` | 13.318% | 23.732% | 13.083% | 13.126% | 5.0% | BOXX UP 12.691pp; QQQ DOWN -12.691pp; GLDM UP 0.627pp; VOO DOWN -0.627pp |
| `v2_3_from_v2_2_trim_ETH_USD_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 5.329% | 15.743% | 8.381% | 13.126% | 5.0% | BOXX UP 4.702pp; ETH-USD DOWN -4.702pp; GLDM UP 0.627pp; VOO DOWN -0.627pp |
| `v2_3_from_v2_2_trim_BTC_USD_50pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 4.818% | 15.232% | 8.892% | 13.126% | 5.0% | BOXX UP 4.191pp; BTC-USD DOWN -4.191pp; GLDM UP 0.627pp; VOO DOWN -0.627pp |
| `v2_3_from_v2_2_trim_00981A_100pct_to_BOXX` | v2.2_risk_reduction_simulator | `turnover_too_high_review_only` | 8.648% | 19.062% | 13.083% | 5.105% | 5.0% | 00981A DOWN -8.021pp; BOXX UP 8.021pp; GLDM UP 0.627pp; VOO DOWN -0.627pp |
| `v2_3_from_v2_2_trim_QQQ_50pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 6.973% | 17.387% | 13.083% | 13.126% | 5.0% | BOXX UP 6.346pp; QQQ DOWN -6.346pp; GLDM UP 0.627pp; VOO DOWN -0.627pp |
| `v2_3_from_v2_2_trim_ETH_USD_50pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 2.978% | 13.392% | 10.732% | 13.126% | 5.0% | BOXX UP 2.351pp; ETH-USD DOWN -2.351pp; GLDM UP 0.627pp; VOO DOWN -0.627pp |
| `v2_3_from_v2_2_trim_BTC_USD_25pct_to_BOXX` | v2.2_risk_reduction_simulator | `constraint_pass_watch_only` | 2.722% | 13.136% | 10.988% | 13.126% | 5.0% | BOXX UP 2.095pp; BTC-USD DOWN -2.095pp; GLDM UP 0.627pp; VOO DOWN -0.627pp |
