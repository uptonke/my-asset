# DB 1.3.4 — atomic source identity and bounded consistency recheck

One service-only security-invoker RPC returns the four required source fields
and their SHA-256 in a single statement snapshot when explicitly requested.
Identity-only mode returns report ID, engine version, generated time, original
publisher source fingerprint, ECON detail SHA-256 and a separate SHA-256 of the
four-field PostgreSQL JSONB text. The identity is not the Python publisher
fingerprint; do not compare across the two serialization conventions.

The identity binds the initial actual source, not a separate metadata query.
Both rechecks (after raw ECON detail read and after both MC/CRO audits) compare
the full-source identity. The existing raw detail hash, CRO source fingerprint,
MC eligibility and numerical replay remain unchanged. The client also checks
local source mutation. A mismatch, invalid packet or RPC failure blocks the
workflow; there is no silent fallback. Hashing still reads the full four-field
source inside PostgreSQL; this reduces network traffic, not necessarily CPU.
JSONB numeric formatting changes may conservatively invalidate a token.

Rollout:
1. Merge, deploy sql/db_research_source_identity_v134.sql, verify service-role
   permissions, exact initial/source-only identity parity, row scope rejection
   and absence of report bodies in the lightweight response.
2. Run DB Shared Private Source Acceptance with mode=source and
   source_check=compare. Both original full rechecks and the new digest
   rechecks must agree; expected DB_SOURCE_IDENTITY_FULL_PARITY_PASS.
3. Only after comparison acceptance, use source_check=digest in a subsequent
   otherwise-needed shared acceptance. Expect DB_SOURCE_IDENTITY_LIGHT_RECHECK_PASS.
   Full remains the default; no live scheduler, standalone MC or AGENT
   publication is switched automatically.
4. Compare observed response sizes, latency and metered usage separately.
   The full initial snapshot is still required. No claim of overall Egress
   reduction from response-size estimates; compare mode intentionally incurs
   both checks. All raw ECON readers and independent audits remain available.

DB 1.3.4 does not grant browser access, write source data, change model
thresholds, enable trades, cache private data or replace model acceptance.
Public workflow logs use fixed status markers; no source hashes or data.
