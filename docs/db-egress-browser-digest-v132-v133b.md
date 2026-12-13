# DB 1.3.2 / 1.3.3b — authenticated memory reuse and bounded publication verification

Browser: concurrent manual/AGENT parent refresh calls share one in-flight read.
Every actual refresh still reads the current parent and checks the session against
the hydrated owner. ECON detail is retained only across an identical valid chunked
manifest (identity, full digest, shape, version/status and research permissions).
Invalidation, logout and changed manifest discard it; the RPC checks the session
before and after. No persistent cache or new cross-session sharing. Initial full
parent hydration remains unchanged; no TTL-based bypass of freshness checks.

Backend: existing raw chunk reads for ECON/MC/AGENT consumers stay intact. Only
publication readback may opt into per-chunk digest verification. The new service-
only RPC calls the existing current-report reader and computes UTF-8 byte length
and SHA-256 inside PostgreSQL. Compare index, exact length and hash against the
expected local bytes, retain exact local detail comparison and full parent
before/after readback. Digest verification is cryptographic equality of stored
content, not an independent raw-wire retrieval; keep archive restore and raw
readback path for independent audits. No cross-job cache, shared report artifact,
or fallback on errors. Request count is unchanged for the per-chunk readback.

Rollout: merge, deploy sql/db_chunk_digest_readback_v133b.sql, verify service-only
permissions and exact digest/length parity on existing current chunks (including
inactive/null guard) in operator SQL. Keep DB_CHUNK_DIGEST_READBACK_ENABLED=false
(default) until approved production API validation of all chunks on one current
report. A flag is not an acceptance result. Do not enable merely to test by
republishing a large report. If enabled later, monitor errors and compare metered
egress; disabling flag restores original raw verification. No schema/data writes
from the new readback function. No changes to model, source CAS or research-only
permissions. Shared full-detail reads across independent workers are deferred:
current workflow boundaries require different snapshots and no private cache.

Tests: isolated projection/digest/browser regressions in Validation Gate, plus
existing performance and UI regression. Synthetic mocks are not production
acceptance. No live bytes, hashes or report identifiers in public logs.
