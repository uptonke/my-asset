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
