# Portfolio Optimizer Decision Center v2.0

- Status: `OK`
- Generated: `2026-12-13T06:26:06+00:00`
- Verdict: `候選觀察`
- Candidate for v2.1: `inverse_vol_baseline, riskfolio_risk_parity_mv`
- Safety: no Supabase write, no holdings change, no execution instruction.

## Decision table

| Candidate | Source | Decision | Score | ES95 | Vol | Worst stress | Turnover | Robustness | Key reason |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| current_weight | skfolio/baseline | baseline | 0.0 | 1.894% | 11.97% | -25.345% | 0.0% | 穩定 | 目前投組，只作為比較基準。 |
| inverse_vol_baseline | skfolio/baseline | candidate | 23.52 | 1.526% | 9.43% | -19.218% | 26.45% | 穩定 | ES95 較目前改善 0.368 個百分點。；年化波動較目前降低 2.54 個百分點。；最差壓力情境較目前改善 6.13 個百分點。；跨樣本穩健性標記為穩定。；需要 26.45% 換手率。 |
| scipy_min_variance_fallback | skfolio/baseline | reject | 5.3 | 0.707% | 4.65% | -2.441% | 79.63% | 穩定 | ES95 較目前改善 1.187 個百分點。；年化波動較目前降低 7.32 個百分點。；最差壓力情境較目前改善 22.90 個百分點。；跨樣本穩健性標記為穩定。；需要 79.63% 換手率。 |
| skfolio_min_variance | skfolio/baseline | reject | 5.3 | 0.707% | 4.65% | -2.439% | 79.77% | 穩定 | ES95 較目前改善 1.187 個百分點。；年化波動較目前降低 7.32 個百分點。；最差壓力情境較目前改善 22.91 個百分點。；跨樣本穩健性標記為穩定。；需要 79.77% 換手率。 |
| skfolio_cvar_minimize | skfolio/baseline | reject | -2.95 | 0.697% | 4.75% | -3.083% | 79.07% | 可觀察 | ES95 較目前改善 1.197 個百分點。；年化波動較目前降低 7.22 個百分點。；最差壓力情境較目前改善 22.26 個百分點。；跨樣本穩健性僅為可觀察。；需要 79.07% 換手率。 |
| riskfolio_min_variance | Riskfolio-Lib | reject | 5.3 | 0.707% | 4.65% | -2.442% | 79.76% | 穩定 | ES95 較目前改善 1.187 個百分點。；年化波動較目前降低 7.32 個百分點。；最差壓力情境較目前改善 22.90 個百分點。；跨樣本穩健性標記為穩定。；需要 79.76% 換手率。 |
| riskfolio_cvar_minimize | Riskfolio-Lib | reject | -2.95 | 0.697% | 4.75% | -3.083% | 79.07% | 可觀察 | ES95 較目前改善 1.197 個百分點。；年化波動較目前降低 7.22 個百分點。；最差壓力情境較目前改善 22.26 個百分點。；跨樣本穩健性僅為可觀察。；需要 79.07% 換手率。 |
| riskfolio_risk_parity_mv | Riskfolio-Lib | candidate | 23.98 | 1.337% | 8.18% | -16.436% | 33.8% | 可觀察 | ES95 較目前改善 0.557 個百分點。；年化波動較目前降低 3.79 個百分點。；最差壓力情境較目前改善 8.91 個百分點。；跨樣本穩健性僅為可觀察。；需要 33.80% 換手率。 |
| riskfolio_hrp_mv | Riskfolio-Lib | watch | 6.87 | 1.018% | 6.39% | -11.571% | 45.78% | 不穩定 | ES95 較目前改善 0.876 個百分點。；年化波動較目前降低 5.58 個百分點。；最差壓力情境較目前改善 13.77 個百分點。；穩健性資料不足或不穩定。；需要 45.78% 換手率。 |

## Governance guardrails

- v2.0 is a decision-support aggregation layer only.
- Candidates marked `candidate` only mean eligible for v2.1 candidate generation review.
- `watch` means useful information but not executable enough.
- `reject` means the model failed turnover, concentration, robustness, or constraint checks.
