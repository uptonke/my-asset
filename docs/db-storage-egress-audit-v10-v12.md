# DB 1.0 / DB 1.2 — Read-only storage and egress audit

## Scope and safety
Run the SQL in `sql/db_storage_audit_v10.sql` using the authorized Supabase SQL Editor. It does not mutate data, install extensions, execute cleanup, create schedules, or download report bodies. Run once per investigation rather than in a high-frequency job. Keep results private (the repository is public). Do not attach database logs, identifiers, credentials, financial records or live diagnostic output to public issues, CI artifacts or commits.

## DB 1.0 acceptance
- Record database bytes, relation bytes, heap/index/TOAST components, live body bytes, current report count and expired inactive batch count.
- Confirm active pointer(s) resolve to complete batches and do not infer that all inactive reports are disposable. The query counts active matches but does not check completeness, sealing, checksum or historical consumer dependencies.
- Inspect existing stage/finalize/seal/cleanup functions and workflow logs before designing retention. Presence of an RPC does not demonstrate it ran successfully.
- The expired count uses the existing v133 rule: latest chunk older than 24 hours, parent exists, report is not current. This is diagnostic only; v135 seals and consumer references require separate verification.
- Treat total relation bytes minus live body bytes as a diagnostic gap, not reclaimable bytes. TOAST overhead, free pages, compression, indexes and MVCC all matter. Compare snapshots after normal cleanup/autovacuum; no VACUUM FULL in this phase.

## DB 1.2 — Egress evidence
Use the private Supabase log query tool (ClickHouse) for a maximum 24-hour window per query. First discover available response size fields:
```sql
select arrayJoin(mapKeys(log_attributes)) as attribute, count(*) as events
from logs where source='edge_logs'
group by attribute order by events desc
```
Then aggregate endpoint categories without emitting query strings, raw headers, IPs or user agents:
```sql
select if(startsWith(log_attributes['request.path'],'/rest/v1/'),
  extract(log_attributes['request.path'],'^(/rest/v1/(?:rpc/)?[A-Za-z0-9_]+)'), '/other') as endpoint,
  count(*) as requests,
  countIf(toUInt64OrNull(log_attributes['response.headers.content_length']) is not null) as size_observed,
  sum(ifNull(toUInt64OrNull(log_attributes['response.headers.content_length']),0)) as observed_bytes
from logs where source='edge_logs'
group by endpoint order by requests desc
```
Calculate coverage = size_observed / requests, separately per endpoint and for the whole window. Missing sizes are unknown, not zero-byte responses. The summed content-length is only an observed subset, not metered egress, and must not be used to rank total traffic when coverage is low. Request counts are not byte counts. Compare with organization Usage dashboard over the same time window; capture cached and uncached separately. Other routes are grouped to avoid leaking object paths; investigate locally if needed. If response size coverage is incomplete, mark byte attribution PARTIAL and propose privacy-safe per-client aggregate byte counters in a subsequent PR, distinguishing logical payload, compressed transfer and billed egress.

## Merge and next steps
No production deployment, schema change, scheduled workflow, new service credentials or changes to AGENT/ECON/MC consumers are required. Verify the SQL returns one aggregate audit object; verify logs return endpoint counts and size coverage (or explicitly mark unavailable). Before DB 1.1/1.4, review all dependencies, active report checksums and restore procedure; do not delete or rewrite production data from this PR.
