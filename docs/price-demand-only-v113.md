# PRICE 1.1.3 — browser demand-only sync

Historical operating policy; see [PRICE 1.2.0 candidate](price-background-sync-v120.md). Supersession requires reviewed rollout.

Selected operating policy: no background schedule once cutover is accepted.
Only a signed-in owner with automatic quotes enabled and a visible page
requests a refresh. The existing UI switch remains off on a new page load
until explicitly enabled; remembering preferences is a separate change.
Opening a page or turning the switch on requests the current snapshot.
The demand endpoint first verifies the real bearer token through Supabase
Auth, then invokes a service-only atomic owner/rate claim. A successful
snapshot younger than five minutes is reused. Otherwise a single global
attempt per five minutes is allowed, including failed attempts. Multiple
tabs and repeated toggles cannot bypass the database gate. No client-side
service key or Vault token. The existing strict parser and guarded
publication are reused; the browser reads through the existing owner RLS.
No background retries. A request already started may finish after hiding
or closing the tab. Five minutes is a minimum interval between demand
attempts, not a guarantee of exchange quote freshness.

## Staged cutover
1. Merge and pass CI. Deploy sql/price_demand_claim_v113.sql, verify owner
   matching, fresh-cache reuse, atomic throttle, non-owner denial and grants
   using synthetic/rolled-back tests. Deploy price-demand-v113 Edge
   Function with verify_jwt=true; handler additionally verifies Auth user.
2. In the actual signed-in browser enable automatic quotes. Confirm demand
   response and current snapshot. Verify absent/invalid bearer rejected,
   and a repeat request within five minutes does not fetch Google Sheets.
3. Only after browser acceptance, pause the existing job
   price-sync-v100-every-5m by exact job ID/name, using cron.alter_job with
   active := false. Do not drop the old function, Vault token, or extensions.
   Confirm no new scheduled runs and that opening the browser after the
   previous snapshot becomes stale triggers a fresh sync. The original
   Cron may be reactivated for rollback, but must not run concurrently
   in the final demand-only operating policy.
4. Verify background/closed page, multiple tabs, expiry, manual prices
   and unchanged financial history. Do not force repeated live refreshes.

At 2 hours of continuous daily use and a five-minute cadence, about 24
demand calls/day or 720/30 days versus 8,640 scheduled calls. Exact counts
depend on session length, page opening boundaries and repeated tabs.
The rate gate caps actual Sheet attempts, not Edge invocations.
No scheduled work while closed after cutover, except an already started
request. Existing research and manual update workflows are independent.
No change to FX, historical NAV, manual settings, portfolio authorization,
or research calculations. Actual billed resource savings are unmeasured.
