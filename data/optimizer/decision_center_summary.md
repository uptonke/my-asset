# Portfolio Optimizer Decision Center v2.0

- Status: `OK`
- Generated: `2026-12-13T12:12:27+00:00`
- Verdict: `候選觀察`
- Candidate for v2.1: `inverse_vol_baseline, riskfolio_risk_parity_mv`
- Safety: no Supabase write, no holdings change, no execution instruction.

## Decision table

| Candidate | Source | Decision | Score | ES95 | Vol | Worst stress | Turnover | Robustness | Key reason |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| current_weight | skfolio/baseline | baseline | 0.0 | 1.89% | 11.93% | -25.287% | 0.0% | 穩定 | 目前投組，只作為比較基準。 |
| inverse_vol_baseline | skfolio/baseline | candidate | 23.3 | 1.526% | 9.42% | -19.22% | 26.36% | 穩定 | ES95 較目前改善 0.364 個百分點。；年化波動較目前降低 2.51 個百分點。；最差壓力情境較目前改善 6.07 個百分點。；跨樣本穩健性標記為穩定。；需要 26.36% 換手率。 |
| scipy_min_variance_fallback | skfolio/baseline | reject | 5.22 | 0.707% | 4.64% | -2.44% | 79.62% | 穩定 | ES95 較目前改善 1.183 個百分點。；年化波動較目前降低 7.29 個百分點。；最差壓力情境較目前改善 22.85 個百分點。；跨樣本穩健性標記為穩定。；需要 79.62% 換手率。 |
| skfolio_min_variance | skfolio/baseline | reject | 5.22 | 0.707% | 4.64% | -2.439% | 79.75% | 穩定 | ES95 較目前改善 1.183 個百分點。；年化波動較目前降低 7.29 個百分點。；最差壓力情境較目前改善 22.85 個百分點。；跨樣本穩健性標記為穩定。；需要 79.75% 換手率。 |
| skfolio_cvar_minimize | skfolio/baseline | reject | -3.05 | 0.697% | 4.75% | -3.083% | 79.05% | 可觀察 | ES95 較目前改善 1.193 個百分點。；年化波動較目前降低 7.18 個百分點。；最差壓力情境較目前改善 22.20 個百分點。；跨樣本穩健性僅為可觀察。；需要 79.05% 換手率。 |
| riskfolio_min_variance | Riskfolio-Lib | reject | 5.22 | 0.707% | 4.64% | -2.442% | 79.74% | 穩定 | ES95 較目前改善 1.183 個百分點。；年化波動較目前降低 7.29 個百分點。；最差壓力情境較目前改善 22.84 個百分點。；跨樣本穩健性標記為穩定。；需要 79.74% 換手率。 |
| riskfolio_cvar_minimize | Riskfolio-Lib | reject | -3.05 | 0.697% | 4.75% | -3.083% | 79.05% | 可觀察 | ES95 較目前改善 1.193 個百分點。；年化波動較目前降低 7.18 個百分點。；最差壓力情境較目前改善 22.20 個百分點。；跨樣本穩健性僅為可觀察。；需要 79.05% 換手率。 |
| riskfolio_risk_parity_mv | Riskfolio-Lib | candidate | 23.72 | 1.337% | 8.18% | -16.438% | 33.72% | 可觀察 | ES95 較目前改善 0.553 個百分點。；年化波動較目前降低 3.75 個百分點。；最差壓力情境較目前改善 8.85 個百分點。；跨樣本穩健性僅為可觀察。；需要 33.72% 換手率。 |
| riskfolio_hrp_mv | Riskfolio-Lib | watch | 6.63 | 1.018% | 6.38% | -11.572% | 45.72% | 不穩定 | ES95 較目前改善 0.872 個百分點。；年化波動較目前降低 5.55 個百分點。；最差壓力情境較目前改善 13.71 個百分點。；穩健性資料不足或不穩定。；需要 45.72% 換手率。 |

## Governance guardrails

- v2.0 is a decision-support aggregation layer only.
- Candidates marked `candidate` only mean eligible for v2.1 candidate generation review.
- `watch` means useful information but not executable enough.
- `reject` means the model failed turnover, concentration, robustness, or constraint checks.
