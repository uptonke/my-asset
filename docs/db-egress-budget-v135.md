# DB 1.3.5 — Egress measurement and Free Plan budget

Use organization Usage page actual uncached and cached Egress independently.
Free Plan quotas: 5 GB uncached and 5 GB cached per organization per billing
cycle, 500 MB database per project, 1 GB file storage per organization.
Decimal bytes in this calculator. Verify current plan, meter units, scope
and cycle dates on the dashboard; a point-in-time database size is not a
billing average. References:
https://supabase.com/docs/guides/platform/manage-your-usage/egress
https://supabase.com/docs/guides/platform/billing-on-supabase
https://supabase.com/pricing

Run the aggregate queries in db-egress-log-audit-v135.sql in Logs Explorer
for two nonoverlapping equal-length windows, at most 24h each. Retain counts,
observed content-length coverage and observed subset bytes privately. Logs
do not measure all Egress services or all response lengths; never scale the
observed subset by coverage or equate it to billed Egress. Request changes
are descriptive, not causal (different workloads, scheduled/manual runs,
retries and missing logs). For a measured optimization comparison, use
matched operation counts and organization metered intervals before and
after; if these are unavailable, leave measurement PARTIAL.

## Private local calculator

Create a JSON file outside the repository. Example below is synthetic.

```json
{
  "scope": "ORGANIZATION_FREE_PLAN",
  "same_organization_confirmed": true,
  "cycle_start": "2026-11-20T00:00:00Z",
  "cycle_end": "2026-12-20T00:00:00Z",
  "previous": {"at": "2026-12-08T00:00:00Z", "uncached_bytes": 2400000000, "cached_bytes": 100000000},
  "current": {"at": "2026-12-10T00:00:00Z", "uncached_bytes": 3000000000, "cached_bytes": 100000000},
  "database_bytes": 400000000,
  "organization_storage_bytes": 10000000
}
```

Run locally: python scripts/db_egress_budget_v135.py /path/to/private.json

Optional previous reading, database/storage fields, and edge_before/edge_after
(each start, end, requests, size_observed, observed_bytes). Both Egress meters
must be explicitly supplied. Never enter zero for an unknown meter. A rate
requires >=24h between monotonic readings in the same billing cycle, same
organization and meter definitions. Forecast is a constant-rate scenario
not a guarantee; billing reporting lag and workload changes are not modeled.
Daily remaining budget is headroom divided by actual days remaining.
WATCH 70%, HIGH 85%, CRITICAL 95%, LIMIT_REACHED 100%; these are advisory
thresholds, not provider restrictions or automatic actions. No data is
written, no network calls, no new schedules, no automatic cleanup or
upgrade. Never upload input or output to public CI logs or artifacts.

For formal acceptance, run existing offline DB Egress unit tests, review
live dashboard numbers privately, and keep production metered savings and
cross-module replay pending until evidence exists. No full report rebuild
solely to measure Egress.
