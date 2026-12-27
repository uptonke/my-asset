# ADR 0031 — Muse summary-only delivery

Proposed · Base e62c8576b030677b6e2f47b8cea9433c5fd83b07

Muse owns the 08:30 Taipei briefing. Replace ADR 0030's full-text SQL generator before activation. Muse submits a fixed summary over HTTPS and has no database credential. A separate recovery token can check existence or fill an empty slot after 09:15. Neither token can select reports, change financial data or issue SQL. An isolated Edge handler calls a fixed database function with a dedicated role. The database enforces a single Taipei date key and prevents older or recovery writes from replacing a newer record. Failed requests have redacted audit evidence at the client, gateway or database.

Only the owner may request the current summary or a prior date through the read RPC. The HQ batch indicator is independent of live operations. See the [contract and rollout gates](../development/MUSE_MORNING_DELIVERY.zh-TW.md). No deployment, credentials, production migration or schedule activation accompanies this PR.
