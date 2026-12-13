# DB 1.4.5/6 retention policy and shared-source acceptance

Deploy sql/db_retention_policy_source_v145_v146.sql only after merge, in a controlled
window. No production SQL runs on merge. Existing v140 and v142 RPC contracts
are retained. The candidate selector now holds the current and recent reports,
unsealed and malformed batches, and refuses new candidates while an unreleased
receipt exists. The existing shared concurrency group coordinates cooperating
workflows; no guarantee against uncoordinated writers. Keep automatic release
and Storage eviction disabled. The 800 MB cap is the existing conservative
project-level cap, not a billing measurement or guarantee of disk free space.
Archive expiration is indefinite pending an explicit approved historical policy.
If cap or pending review blocks the queue, stop and review rather than delete.

After deployment check service-only RPC permissions and run DB Retention Source
Acceptance (metadata mode). It uses server-side reader and seal checks, browser
projection parity, MC permission/binding field checks, presence of AGENT telemetry,
released-source absence and receipt object presence. It does NOT validate numeric
MC replay, provider runtime, freshness, exact historical panel equivalence, all
external dependencies, or browser user sessions. Its PASS is a shared database
source-contract check, not a full AGENT/ECON/MC production acceptance.

Restore mode downloads and checks one released archive against its receipt,
requiring additional egress. It is optional; earlier successful released restore
is retained evidence. Run MC Optimizer CRO Source Audit and existing isolated
AGENT 2.0 Final Acceptance for deeper regression if needed. No extra large
report publication is required merely to run this database audit. Do not run
VACUUM FULL or pg_repack until disk and maintenance gates are independently met.

No automatic release, no automatic archive expiry, no model parameter changes,
no live data changes from this PR. Do not publish private metrics or hashes.
