# R-7.7 and R-7.8 — Historical evidence and prospective sector checks

Proposed 2027-01-01 against 5848eb221b06e4d63d9d87900631f251d10bd782. Extends ADR 0048 for three-model US and cross-market debates. Retains the manual evidence register, separate Gemini control, owner boundary, six-step budget and approved continuation.

## Decision

Separate the historical text and future hypothesis on each news turn. Require citations for mentioned evidence IDs in the statement, replies, challenge and future field, and for adopted news. Keep the existing second-round counterexample or fresh citation check. The exchange calendar supplies the US close in UTC including short sessions. At or after that instant the supplied publication is excluded from the US historical review even if a model votes otherwise. The interface identifies this system rule. The publication time need not be the first disclosure. No free-text parser can enforce every semantic distinction.

The paid preview discloses registration, with a separate policy identifier in the confirmed request. Register only the structured second-round CIO proposals after all six turns validate. Keep dissenting and subsequently challenged proposals to avoid selection by final vote. Each of up to three distinct sectors names one news ID and a direction relative to SPX across all three horizons. Other speakers can critique. A missing direction is represented by an empty array. No inference from votes, narrative, or retrospective review codes. Taiwan-only tasks remain manual because the available frozen 1/5/20 session calendar covers US instruments. No backfill of old debates, automatic paid calls, private portfolio reads or trade permissions.

## Measurement and tracking

The service-only batch checks owner, frozen quotes, dates and the first subsequent New York opening cutoff. It pins the public title, CIO turn, news identifier, case digest, both baseline observations and source digests. One row per case, sector and horizon. Identical replay is idempotent and conflicting terms fail atomically. The existing US settlement job compares same-session unadjusted ETF and SPX price returns from the snapshot close through each target close. For initial levels E0,S0 and target levels E1,S1, score the exact sign of E1*S0-S1*E0. Report 100*(E1/E0-S1/S0) percentage points rounded to eight decimals. A tie is FLAT. Missing either same-day observation after New York midnight yields MISSING. Later recovered prices never settle earlier outcomes. Existing absolute checks are unchanged.

History exposes the most recent 100 combined tasks. A full case can survive a failed registration. Unknown write status requires checking history, never another paid run as a recovery mechanism. Passive descriptive tracking only. The interval can include overnight movement before registration. No dividend, split, cost or FX adjustments, causal proof, independent trials, out-of-sample strategy results or changes to frozen ECON protocols.

## Operations

After merge and separate authorization install sql/aos_panel_forecasts_v1.sql on the existing US market and recovery schema. Deploy JWT-verified aos-panel including shared gateway and public topic modules. Publish matching HQ files. Existing Cron and secrets remain unchanged. Reopen HQ and prepare again. Verify an owner-confirmed case and a subsequent scheduled result before accepting production behavior. Disposable SQL and synthetic provider/UI fixtures cover boundaries but do not establish live provider reliability.

Roll back the client and Edge to #600, revoke the new registration RPC and keep the extended settlement function for pending relative tasks. Never revert those rows to absolute scoring. Preserve task history and both source receipts.
