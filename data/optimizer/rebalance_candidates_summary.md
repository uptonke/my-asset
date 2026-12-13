# Rebalance Candidate Generator v2.1

Generated at: `2026-12-13T06:26:06+00:00`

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
| `v2_1_inverse_vol_baseline` | `approved_candidate` | inverse_vol_baseline | 12.568% | BOXX UP 4.0pp; QQQ DOWN -3.163pp; BTC-USD DOWN -2.787pp; 00981A DOWN -2.477pp; IFRA UP 2.266pp |
| `v2_1_riskfolio_risk_parity_mv` | `approved_candidate` | riskfolio_risk_parity_mv | 12.975% | BOXX UP 4.0pp; QQQ DOWN -4.0pp; VOO DOWN -3.606pp; BTC-USD DOWN -2.809pp; AVUV DOWN -2.522pp |

## Watchlist Drafts

| Proposal | Gate | Source model | Proposed turnover | Top material changes |
|---|---|---|---:|---|
| `v2_1_riskfolio_hrp_mv` | `watch_review_only` | riskfolio_hrp_mv | 7.442% | BOXX UP 2.0pp; QQQ DOWN -2.0pp; BTC-USD DOWN -1.865pp; VOO DOWN -1.795pp; 00981A DOWN -1.567pp |

## Rejected Sources

| Source | Reason |
|---|---|
| `scipy_min_variance_fallback` | ES95 較目前改善 1.187 個百分點。；年化波動較目前降低 7.32 個百分點。；最差壓力情境較目前改善 22.90 個百分點。；跨樣本穩健性標記為穩定。；需要 79.63% 換手率。 |
| `skfolio_min_variance` | ES95 較目前改善 1.187 個百分點。；年化波動較目前降低 7.32 個百分點。；最差壓力情境較目前改善 22.91 個百分點。；跨樣本穩健性標記為穩定。；需要 79.77% 換手率。 |
| `skfolio_cvar_minimize` | ES95 較目前改善 1.197 個百分點。；年化波動較目前降低 7.22 個百分點。；最差壓力情境較目前改善 22.26 個百分點。；跨樣本穩健性僅為可觀察。；需要 79.07% 換手率。 |
| `riskfolio_min_variance` | ES95 較目前改善 1.187 個百分點。；年化波動較目前降低 7.32 個百分點。；最差壓力情境較目前改善 22.90 個百分點。；跨樣本穩健性標記為穩定。；需要 79.76% 換手率。 |
| `riskfolio_cvar_minimize` | ES95 較目前改善 1.197 個百分點。；年化波動較目前降低 7.22 個百分點。；最差壓力情境較目前改善 22.26 個百分點。；跨樣本穩健性僅為可觀察。；需要 79.07% 換手率。 |
