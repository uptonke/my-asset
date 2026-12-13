# DB 1.3.3c — one-process shared-source acceptance

The standalone Monte Carlo Research Acceptance and MC Optimizer CRO Source
Audit remain available and unchanged in scope. If both audits are needed on
the same current report, use DB Shared Private Source Acceptance instead.
It is a manual main-only workflow with the existing publisher concurrency group.

The existing MC freshness checks and CRO parent source fingerprint, full raw
chunk hash, and post-download source recheck are retained. Both original
numerical suites execute against separate in-memory copies of the verified
parent/detail. After both suites finish, compare ledger, history, benchmark
policy and parent again. Fail closed on source change or either audit failure.
No persistent cache, Actions artifact, new database permissions or publication.
Output is fixed status labels; no private report contents.

This avoids one complete detail download when the two formerly separate
manual audits would otherwise both be run on the same report. It does not
deduplicate independent scheduled jobs, change live Shadow execution, or
guarantee billed Egress savings. Do not run the combined workflow in addition
to both standalone workflows merely to save traffic. Extra in-memory copies
may increase peak memory. The isolated tests do not establish production
numerical or memory parity; live acceptance is required. The feature flag
for publication digest verification remains independently controlled.

## DB 1.3.3c.1 — separate data reuse and sample eligibility

Default strict mode retains the full standalone MC gate. Explicit source mode
may accept successful short-history research only when the existing engine
reports SHORT_HISTORY_RESEARCH_ONLY, simulation and unclipped tail succeeded,
research permissions remain closed, and sample counts are within the configured
short-history range. Both modes still require CRO and source stability. A source
mode pass is explicitly not a full MC pass; the full MC acceptance marker is
never emitted for partial research. Fixed allowlisted MC reason labels distinguish
other failures without exposing report values. No changes to model thresholds,
financial calculations, or trading permissions.
