# ADR 0038 — Owner-requested cloud research queue

Proposed · 2026-12-29 · Base 56afebe899a7ba8eefa70278979c283f3585483c

Local history (#501) ends with the owner session. Scheduled delivery (ADR 0037) has its own windows and monitor permissions. Reusing its slots for manual requests could consume an automatic attempt or widen existing consent. Keep both paths unchanged.

Use a private PostgreSQL queue with independent, default-empty owner and task-kind policy. The owner-authenticated Portfolio Terminal can submit and read. HQ keeps its offline CSP. No owner JWT, original wording, portfolio inputs or model calls belong in a workflow dispatch. A future worker must resolve only a request UUID, check authority again before each private input and publish through a single-use ticket. This stage provides no worker credentials, input RPC, external trigger or production activation.

Reports are private database plaintext accessible to database administrators. Revocation stops queued and running work, while the current mapped owner can still retrieve their previous reports. History is limited to 20 records per response. Storage has no automatic expiry. Review retention before activation. Expiry is derived at read time, so an interrupted job has no fabricated finish timestamp. Idempotency does not guarantee delivery. A lost response requires lookup by the original UUID.

See [contract and CI](../development/AOS_CLOUD_TASKS_V1.zh-TW.md). Roll back the inactive change by reverting the PR. If later activated, stop dispatch and revoke policy first, then revoke RPC access and preserve prior records. No existing grants are migrated.
