# Portfolio Optimizer Decision Center v2.0

- Status: `OK`
- Generated: `2026-12-07T09:26:09+00:00`
- Verdict: `候選觀察`
- Candidate for v2.1: `inverse_vol_baseline, riskfolio_risk_parity_mv`
- Safety: no Supabase write, no holdings change, no execution instruction.

## Decision table

| Candidate | Source | Decision | Score | ES95 | Vol | Worst stress | Turnover | Robustness | Key reason |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| current_weight | skfolio/baseline | baseline | 0.0 | 1.875% | 11.84% | -25.332% | 0.0% | 穩定 | 目前投組，只作為比較基準。 |
| inverse_vol_baseline | skfolio/baseline | candidate | 23.37 | 1.504% | 9.34% | -19.256% | 26.61% | 穩定 | ES95 較目前改善 0.371 個百分點。；年化波動較目前降低 2.50 個百分點。；最差壓力情境較目前改善 6.08 個百分點。；跨樣本穩健性標記為穩定。；需要 26.61% 換手率。 |
| scipy_min_variance_fallback | skfolio/baseline | reject | 4.58 | 0.72% | 4.67% | -2.488% | 79.94% | 穩定 | ES95 較目前改善 1.155 個百分點。；年化波動較目前降低 7.17 個百分點。；最差壓力情境較目前改善 22.84 個百分點。；跨樣本穩健性標記為穩定。；需要 79.94% 換手率。 |
| skfolio_min_variance | skfolio/baseline | reject | 4.61 | 0.719% | 4.67% | -2.427% | 80.16% | 穩定 | ES95 較目前改善 1.156 個百分點。；年化波動較目前降低 7.17 個百分點。；最差壓力情境較目前改善 22.91 個百分點。；跨樣本穩健性標記為穩定。；需要 80.16% 換手率。 |
| skfolio_cvar_minimize | skfolio/baseline | reject | -3.34 | 0.709% | 4.77% | -3.122% | 79.21% | 可觀察 | ES95 較目前改善 1.166 個百分點。；年化波動較目前降低 7.07 個百分點。；最差壓力情境較目前改善 22.21 個百分點。；跨樣本穩健性僅為可觀察。；需要 79.21% 換手率。 |
| riskfolio_min_variance | Riskfolio-Lib | reject | 4.61 | 0.719% | 4.67% | -2.429% | 80.15% | 穩定 | ES95 較目前改善 1.156 個百分點。；年化波動較目前降低 7.17 個百分點。；最差壓力情境較目前改善 22.90 個百分點。；跨樣本穩健性標記為穩定。；需要 80.15% 換手率。 |
| riskfolio_cvar_minimize | Riskfolio-Lib | reject | -3.34 | 0.709% | 4.77% | -3.122% | 79.21% | 可觀察 | ES95 較目前改善 1.166 個百分點。；年化波動較目前降低 7.07 個百分點。；最差壓力情境較目前改善 22.21 個百分點。；跨樣本穩健性僅為可觀察。；需要 79.21% 換手率。 |
| riskfolio_risk_parity_mv | Riskfolio-Lib | candidate | 22.81 | 1.337% | 8.18% | -16.648% | 33.81% | 可觀察 | ES95 較目前改善 0.538 個百分點。；年化波動較目前降低 3.66 個百分點。；最差壓力情境較目前改善 8.68 個百分點。；跨樣本穩健性僅為可觀察。；需要 33.81% 換手率。 |
| riskfolio_hrp_mv | Riskfolio-Lib | watch | 5.81 | 1.017% | 6.41% | -11.746% | 45.62% | 不穩定 | ES95 較目前改善 0.858 個百分點。；年化波動較目前降低 5.43 個百分點。；最差壓力情境較目前改善 13.59 個百分點。；穩健性資料不足或不穩定。；需要 45.62% 換手率。 |

## Governance guardrails

- v2.0 is a decision-support aggregation layer only.
- Candidates marked `candidate` only mean eligible for v2.1 candidate generation review.
- `watch` means useful information but not executable enough.
- `reject` means the model failed turnover, concentration, robustness, or constraint checks.
