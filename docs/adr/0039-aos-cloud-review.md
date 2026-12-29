# ADR 0039 — Owner review of delivered cloud research

Proposed · 2026-12-29 · Base 2bbd26c23abbf40109014e35ea6eedd3d63c5c5a

[ADR 0038](0038-aos-cloud-tasks.md) records delivery. A successful delivery cannot show whether the owner accepted the evidence. The synthetic HQ reviewer has no live authority. Use the authenticated private Terminal to confirm a decision on one exact report. Keep HQ offline and export only a task reference and state. Reusing the worker key would let the producer review its own output.

Use a separate insert-only RPC path with one receipt per job and a unique request UUID. Lock the mapped owner, policy generation and job before deciding. No policy match means no new decision. Existing receipts remain readable to their original, currently mapped owner. An exact retry returns the original receipt even after expiry. Reject a different payload or another decision. The report fingerprint identifies the text reviewed, not its truth or independent provenance.

[Integration and rollback](../development/AOS_CLOUD_REVIEW_V1.zh-TW.md). No activation, approval of transactions, publication, AI spend or automatic reruns. Retention must account for the receipt foreign key before installation.
