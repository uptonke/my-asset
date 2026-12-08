# AGENT 1.3.1–1.3.5 — review audit
- Equal-interval PSR uses arithmetic excess returns and sample standard deviation; mixed or invalid intervals return unavailable, not zero. Existing annual Dietz return remains elapsed-time annualized; mixed-interval volatility/Sharpe/Sortino are approximate and explicitly marked in CRO. Independent Jensen Alpha cache is not certified by this check.
- Provenance displays original UTC and Taipei time, NAV alignment, optional source ID/commit (never fabricated), and a review-only 7-day freshness threshold.
- RULE_V1 selected evidence and heuristic scores are displayed, not model explanations or trading signals.
- Cross-metric checks use displayed rounding tolerance 0.05 pp, return UNKNOWN for missing inputs; cash bridge excludes costs, and cash alone is not the full eligible hard-buffer sleeve.
- MWR sign ambiguity is not proof of multiple roots; EVT sign wording refers to xi estimates.
- No model promotion, schema migration, paid calls, or trade approval. Full duration-aware risk estimation, independent regression frequency verification, report producer ID/commit propagation and verified cost model are follow-ups.
