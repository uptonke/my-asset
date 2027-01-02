# ADR 0057 — Retrospective Taiwan market sensitivity

Proposed on c9027c0910485a164f3387afc45a14b96c16294e for R-8.5.1. ADR 0046 requires same-day capture. A new installation can have recent reports and no eligible triples. Preserve that series exactly and offer a separate diagnostic from published history. No simulated historical receipts, prospective scores, causal inference, intraday claims or changes to spending.

## Inputs and timing

Opt in with AOS_TW_HISTORY_ENABLED=true alongside the existing close, market context and macro switches. The primary and retry slots use the existing capture without credentials. For the preceding 90 complete Taipei days fetch TWSE TAIEX MI_5MINS_HIST monthly OHLC and CBC pages 2–4. Reuse CBC page 1 and the existing FRED DGS2, DGS10 and DCOILWTICO CSVs. Failures leave gaps. An empty month can occur before the first session. The restricted close writer stores only validated levels, observation dates, capture time and the source response SHA-256 in a separate table. The first accepted observation wins. Corrections require separate review. The digest identifies the response and cannot recover its contents.

## Observation-date diagnostic

The owner-only v4 read calls v3 and adds recovered. Restrict the outcome to the latest verified Taiwan report day or yesterday, whichever is earlier. Use consecutive Monday–Friday triples a,b,c in the prior 90 calendar days. Missing Taiwan prices including holidays break triples. Each factor needs observations on a and b. No carry-forward. The US observation date may precede the actual publication by days, and the underlying series may have revisions. This retrospective alignment cannot establish what a trader knew.

Use the ADR 0046 intercept OLS formula independently per series. The outcome is 100 × (TAIEX c / TAIEX b − 1) in percentage points. The input is 10 × (b − a) for yields quoted in percent, or 100 × (b / a − 1) for NTD per USD and WTI USD per barrel. Require positive prices, at least 30 valid triples, nonzero input variance and an outcome within 14 days to display a slope. Report n and latest date. No pooling with point-in-time observations, model fitting for forecasts, portfolio exposure, or trading rule. Overlapping samples, missing sessions and confounding limit interpretation.

## Validation and release

Run tests/test_aos_tw_history.py, tests/aos_close_read.sql on disposable PostgreSQL 16 and 17, and tests/test_aos_panel.mjs. Synthetic alternating values give slopes −1 and −9.5455. A missing middle close reduces 30 triples to 27. Check owner ACL, immutable replay, zero variance and the preview fingerprint.

After separate authorization install sql/aos_tw_history_v1.sql after v3, deploy aos-panel with its shared public.mjs and JWT verification, then enable the switch. Verify recovered counts in an unpaid EVENT or CLOSE preview. US-only schedules retain their inputs. Roll back by disabling the switch and restoring the prior panel bundle. Retain the isolated history. No change to the single-model deployment.
