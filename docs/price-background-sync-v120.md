# PRICE 1.2.0 — Background Sync & Frontend Integration (candidate)

Base: `a1cddf488e16352ef1cfea85e6f1f41637f50ea7`. Owner-selected target: existing two-hour backend schedule, independent of browser activity. This candidate supersedes V113 pure demand-only operating policy **only after reviewed rollout**; existing schedule has been observed active separately, not modified by this PR.

## Contract
- Keep existing job and worker; expected schedule `0 */2 * * *` (12 runs/day, about 360/30 days). No new scheduled job, token, provider or retry loop.
- First hydrated signed-in owner session defaults display ON. OFF affects display only; manual stored-price update/edit still turns it OFF for the session. New page/sign-in enables display again after hydration. Clear snapshot on source/session changes. No persistent preferences.
- Visible page reads the existing owner-scoped RPC at most once per five minutes (30-second timer checks). No automatic invocation of the demand Edge Function. Hidden/closed browser does not initiate reads. Manual "立即同步報價" may call existing V113 demand endpoint subject to local and existing global five-minute throttle; no change to existing legacy manual update.
- Both owner RLS and client require snapshot age 0–135 minutes inclusive (120-minute schedule + 15-minute grace), matching source hash, complete holding coverage and validated prices. Fall back to saved marks on failure, missing data, expiry or auth/source change. Sheet fetch time is not verified exchange quote time. Schedule label is expected configuration, not an authenticated Cron health check. Do not infer provider availability from a successful database job.
- No automatic write to manual price map, ledger, NAV history, FX, reports, research or trade authority. No additional grants. Snapshot age change deliberately permits older display-only marks than V105; not an authorization for certified historical calculations. A failed scheduled update may leave a gap until next success; manual sync is optional.

## Gates and rollout
1. CI: exact candidate validation, source/runtime parity via existing builder, V105 overlay regression updated for V120, V113 demand and V100 parser regressions. Red/green execution unavailable in authoring environment; CI must execute actual tests. No claim of integration or production acceptance.
2. In disposable PostgreSQL verify owner/non-owner/anon, future/135-minute/expired/source-mismatch and grants before separately authorized production migration `sql/price_background_read_v120.sql`. Existing V105 policy is altered only in the age bound. No scheduler change.
3. Separately review static frontend publication and migration ordering. Deploy SQL before relying on new client; old client continues enforcing 15 minutes, new client against old SQL safely falls back. Verify actual signed-in page opens ON, reads existing 15–135-minute snapshot, OFF/manual saved prices, session/source isolation, explicit refresh, no provider calls from page polling, and two consecutive scheduled publications while browser closed. Use redacted proof, no private payloads in public logs.
4. Rollback: revert frontend candidate and restore same policy predicate with interval '15 minutes'; preserve snapshot, job, credentials and history. Scheduler remains active unless separately authorized. No production changes by this PR.

## USD-TWD display overlay addendum (owner-approved)
- Reuses existing `price_snapshot_v100.prices['USD-TWD']` (`^[A-Z0-9][A-Z0-9.:-]{0,31}$`; no SQL or Edge Function changes required).
- Read-only `autoFxOverlay` / `effectiveExchangeRate` is active when `autoPriceEnabled`, authenticated, hydrated, snapshot fresh (0–135 minutes), and `USD-TWD` is finite within `[0.01, 1e9]`. Missing/invalid/expired/OFF falls back to stored `settings.exchangeRate` without blocking the stock-price overlay.
- Applied to `#terminal-fx` display, `groupedHoldings`, `browserLiveMarks`, charts, and CSV/PDF/AI JSON exports. **Never** auto-persisted to `portfolio_db.settings.exchangeRate`, `localforage`, ledger, or history.
- Manual edits in `#terminal-fx` call `stopPriceAuto()` and persist the new `exchangeRate` (even if equal to the prior stored value while an overlay was active).
- Explicit legacy manual `fetchPrices()` updates `exchangeRate` from `USD-TWD` (`[0.01, 1e9]`) and calls `saveData()`, without adding `USD-TWD` into `priceMap`.
- Existing `QUOTE_COVERAGE_SHRANK` guard still applies: once `USD-TWD` is published for a Sheet URL, removing it from that same Sheet blocks subsequent publications.

