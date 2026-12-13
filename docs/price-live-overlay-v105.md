# PRICE 1.0.5 — owner-bound read-only display overlay

The price table is owned by the server worker. This migration creates a separate
fixed owner record only if one confirmed nondeleted Auth account exists and
all existing AGENT telemetry rows corroborate that owner. No UID in source code
or public output. An additional account cannot become owner automatically.
Authenticated readers have SELECT only; RLS filters by the stored owner,
current Sheet source hash and a 15-minute fetch-age window. RPC is invoker.
Legacy portfolio_db's existing broad authenticated policy is NOT changed;
this migration is not a general fix for legacy authorization.

The UI starts with automatic display prices OFF on each page load. Click
自動報價 ON to opt in for that page session. Fetch at most every five minutes
while visible, with one request in flight. The stored source URL hash, current
session, hydration, snapshot schema, fetch age and complete holding coverage
must match. A failure, account/session change, logout, Sheet change or manual
price action cannot silently carry old overlay values into a new context.
Fallback is the original stored price map/cost behavior. Manual price edits
or legacy Update disable the overlay. No auto price value is persisted to
settings, local storage, ledger or history; no automatic NAV write. Derived
live holdings, market value and browser LIVE NAV use the same effective map.
Server reports and certified historical NAV are unchanged. Display explicitly
says Sheet sync time, not exchange quote time. Existing saved manual prices
are temporarily superseded only while the user has enabled the complete
fresh overlay; they are restored upon disabling.

Rollout: merge; apply sql/price_owner_read_v105.sql; verify owner vs synthetic
other UID, anonymous denial, no authenticated writes, stale/source mismatch
denial, and current quote count without printing values. Check real logged-in
browser with ON/OFF, hidden tab, manual update, logout and 15-minute expiry.
If owner/source prerequisites fail, do not weaken RLS. Check Cron run history
(two successful actual automatic invocations required for PRICE 1.0.4).
Production scheduler uses private synchronous pgsql-http rather than pg_net
because the installed pg_net queue permissions could not be restricted by
postgres. The unused pg_net extension was removed; no tokens in cron commands.
Operator can pause exact job by cron.alter_job(job_id, active := false) after
checking name and ID. No scheduler, legacy RLS or financial model change in
this PR. No guaranteed exchange quote freshness or metered savings claim.
