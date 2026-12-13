# PRICE 1.0 — isolated Google Sheet price sync pilot

## Scope and safety
PRICE 1.0.1–1.0.3: a single bounded latest-good snapshot, a service-only
source/publish RPC and token-authenticated Edge Function. Source is the
existing row 1 settings.sheetUrl only, not the separate ticker whitelist.
First two CSV columns are ticker and price. Fail closed on invalid price,
duplicate/ambiguous alias, HTML/login response, excessive input, unexpected
redirect, stale or changed source, and missing prior keys for the same sheet.
No third-party CORS proxy, no full portfolio row transfer, no change to
settings.priceMap, ledger, NAV, FX, research models or certified marks.
The snapshot stores fetch-start time, not exchange quote timestamp.
Google Finance may be delayed or unchanged, including holidays.
The source timestamp is explicitly unverified. Do not claim real-time prices.

## Rollout gates (not automatically executed)
1. Merge and pass CI. Deploy sql/price_snapshot_v100.sql and test service
   grants, RLS, bounded payload, stale and changed-source rejection.
2. Set an independently generated random PRICE_SYNC_TOKEN (at least 32
   characters) as an Edge Function secret in dashboard. Never log or commit
   it, and do not reuse the Supabase service key. Deploy price-sync-v100
   with verify_jwt=false because the handler validates its separate token
   before performing any read. Request POST with x-price-sync-token.
3. Run one authorized manual sync, verify status, quote coverage compared
   to actual held tickers, timestamps, and unchanged legacy data; verify
   invalid token cannot perform a read or write. No forced publication of
   incomplete/invalid sheets. Review alias collisions and missing quotes
   privately; no identifiers or price values in public CI.
4. PRICE 1.0.4: enable pg_cron and pg_net separately only after pilot passes.
   Store token in Vault under a dedicated name. Schedule POST every five
   minutes using net.http_post with x-price-sync-token from Vault and
   timeout_milliseconds=45000. Use fixed project URL, no user-supplied
   endpoint. Check that there is only one job, verify two consecutive
   invocations, and provide a pause/unschedule operator procedure. No
   extension or schedule is installed by this PR.
5. PRICE 1.0.5: establish explicit owner UID first. Existing portfolio_db
   authenticated policy is broad, not an ownership proof. New snapshot
   remains service-only until a separate owner-bound read policy/RPC is
   reviewed. Integrate in-memory live display cache without automatically
   persisting sheet values over manual prices or altering certified NAV.
   Check session changes/logout, polling visibility, expiry and fallback.
6. PRICE 1.0.6: actual source acceptance, owner browser, expiry and
   operational telemetry. Do not promote pilot to production without
   these gates. Old snapshot retained on failure; a same-source decrease
   in coverage requires explicit owner review (including intentional
   removal of a ticker). No automatic cleanup of existing financial data.

At one invocation per five minutes there are about 8,640 runs per 30 days.
Actual Egress and CPU must be measured; no full report download is needed.
The initial sync is isolated and does not activate frontend or cron.
