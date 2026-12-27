# ADR 0023 — Offline AOS task and review contract for HQ

2026-12-26 · Proposed · Base 44d8a97f831ee93097adeaf7d6988d98eb471473

## Context and decision

HQ 0.3.0 has three draft research tasks. The public AOS_RUN_EVENT_V1 log ends at its terminal event. Appending reviews would invalidate its pin and replay rules. The private grant mailbox intentionally excludes financial results. Neither channel is suitable for this contract.

Introduce a separate synthetic task log and a browser-compatible reader. Bind a decision to a pending run, sequence, exact log prefix, result and evidence. Read-only replay validates history within the supplied set. Keep both existing transports, the simulation in ADR 0011 and the private terminal boundary in ADR 0022 unchanged.

## Limits, evidence and reversal

The Python producer is an in-memory reference with a fixed clock. Co-delivered hashes cannot authenticate an owner or prevent rollback. It cannot assign live work, change grants, authorize writes or invoke providers. A future live transport needs its own identity, durable sequencing and replay controls, redaction review and owner authorization. No live review event is enabled.

See the [HQ handoff](../development/AOS_HQ_TASK_CONTRACT_V1.zh-TW.md) for test targets and examples. CI evidence pending. Revert the contract change before consumers depend on it, or remove the consumer imports first. No deployment or migration.
