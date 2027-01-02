# ADR 0058 — Dated market context for panel debates

Proposed against ef6b0b1b4d48e7d33ca2280b9f1398f543aa0d6a.

## Decision

A later import can contain an older observation. For US, cross-market, Taiwan all-day and Taiwan close panels, reconcile DGS2, DGS10, DTWEXBGS and WTI from available Taiwan and US feeds by observation date. Consider only data stored by query time, including eligible recoveries. Use the most recent observation within the preceding 14 complete Taipei calendar days per series. Suppress conflicting latest values and show the date of conflict. Mark missing series explicitly.

Show dates and calendar age once per panel. Preserve news and flag differing yields for common explicit Chinese 2-year and 10-year quotes. This heuristic cannot verify all phrasing, timing or methodology. Brent and WTI are different benchmarks. These observations may have become available after the market close. They provide background only. Historical cutoffs and frozen verification baselines remain unchanged. No intraday feed, automatic trades, new schedule or budget changes.

## Interfaces and evidence

Owner previews read aos_panel_fred_v1. Automatic runs use service-only aos_debate_inputs_v2 with the existing owner and ticket checks. Single-model and morning-only behavior stays unchanged. A synthetic regression reproduced stale preview evidence before the change. Panel tests cover dates, conflicts, news, invalid values and preview binding. Disposable PostgreSQL 16 and 17 runs exercise role boundaries, recovery and date selection.

## Release and rollback

After ADR 0057 and the debate runs schema, install sql/aos_panel_freshness_v1.sql then deploy aos-panel including its shared public.mjs with JWT verification enabled. Keep the prior RPCs. To roll back, restore the v21 panel bundle including the shared module before revoking access to both new public RPCs.
