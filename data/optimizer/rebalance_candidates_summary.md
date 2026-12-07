# Rebalance Candidate Generator v2.1

Generated at: `2026-12-07T09:26:09+00:00`

## Safety Boundary

- This is not a BUY / SELL list.
- execution_permission is always false in v2.1.
- No Supabase write.
- No official portfolio weight update.
- Human approval is mandatory before any real-world action.

## Summary

- Approved candidate count: `2`
- Watchlist draft count: `1`
- Rejected source count: `5`
- Verdict: 已有候選草案，但仍需人工批准。

## Approved Candidates

| Proposal | Gate | Source model | Proposed turnover | Top material changes |
|---|---|---|---:|---|
| `v2_1_inverse_vol_baseline` | `approved_candidate` | inverse_vol_baseline | 12.607% | BOXX UP 4.0pp; QQQ DOWN -3.104pp; 00981A DOWN -2.688pp; BTC-USD DOWN -2.646pp; IFRA UP 2.252pp |
| `v2_1_riskfolio_risk_parity_mv` | `approved_candidate` | riskfolio_risk_parity_mv | 13.147% | BOXX UP 4.0pp; QQQ DOWN -4.0pp; VOO DOWN -3.589pp; BTC-USD DOWN -2.645pp; AVUV DOWN -2.581pp |

## Watchlist Drafts

| Proposal | Gate | Source model | Proposed turnover | Top material changes |
|---|---|---|---:|---|
| `v2_1_riskfolio_hrp_mv` | `watch_review_only` | riskfolio_hrp_mv | 7.479% | BOXX UP 2.0pp; QQQ DOWN -2.0pp; BTC-USD DOWN -1.791pp; VOO DOWN -1.765pp; 00981A DOWN -1.671pp |

## Rejected Sources

| Source | Reason |
|---|---|
| `scipy_min_variance_fallback` | ES95 較目前改善 1.155 個百分點。；年化波動較目前降低 7.17 個百分點。；最差壓力情境較目前改善 22.84 個百分點。；跨樣本穩健性標記為穩定。；需要 79.94% 換手率。 |
| `skfolio_min_variance` | ES95 較目前改善 1.156 個百分點。；年化波動較目前降低 7.17 個百分點。；最差壓力情境較目前改善 22.91 個百分點。；跨樣本穩健性標記為穩定。；需要 80.16% 換手率。 |
| `skfolio_cvar_minimize` | ES95 較目前改善 1.166 個百分點。；年化波動較目前降低 7.07 個百分點。；最差壓力情境較目前改善 22.21 個百分點。；跨樣本穩健性僅為可觀察。；需要 79.21% 換手率。 |
| `riskfolio_min_variance` | ES95 較目前改善 1.156 個百分點。；年化波動較目前降低 7.17 個百分點。；最差壓力情境較目前改善 22.90 個百分點。；跨樣本穩健性標記為穩定。；需要 80.15% 換手率。 |
| `riskfolio_cvar_minimize` | ES95 較目前改善 1.166 個百分點。；年化波動較目前降低 7.07 個百分點。；最差壓力情境較目前改善 22.21 個百分點。；跨樣本穩健性僅為可觀察。；需要 79.21% 換手率。 |
