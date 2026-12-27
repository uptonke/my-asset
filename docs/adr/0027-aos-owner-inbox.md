# ADR 0027 — Latest local research item in HQ

Proposed · Base 7a527c8517b317ed4f8366023742830ab51290c1

The owner needs to distinguish a report ready to read from a blocked run without exposing the report to HQ. The existing terminal service publishes a replaceable AOS_OWNER_INBOX_V1 snapshot in its private directory before each department phase update. HQ requires a live department heartbeat and matching stream, run, transition time and status. Missing or inconsistent snapshots yield unknown. No history, report content or credentials enter this snapshot.

The chair indicator is read-only. Reading does not acknowledge a report. The next run or revocation replaces the item. Local files do not authenticate the owner or convey approval. Simulation remains separate.

See [stage K](../development/HQ_AOS_LITE_ACCEPTANCE.zh-TW.md) for verification and rollback.
