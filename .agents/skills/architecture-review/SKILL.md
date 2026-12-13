---
name: architecture-review
description: Review module boundaries, dependencies, duplicate code and technical debt before changing my-asset architecture.
---

# Architecture review

Read [repository instructions](../../../AGENTS.md), [architecture](../../../docs/development/ARCHITECTURE.md), [technical debt](../../../docs/development/TECHNICAL_DEBT_V110.md), relevant contracts and actual entry points.

1. Inventory tracked paths, explicit workflow calls, static imports, runtime assets and source/runtime pairs. Distinguish observed references from inferred dependencies. Dynamic imports, shell indirection, external callers, database triggers and operational configuration require separate investigation.
2. Identify the seam where complexity is concentrated. Compare incremental extraction, adapter and no-change alternatives. Preserve canonical data, units, public interfaces, source identities, frozen protocols and authorization.
3. Rank debt by consequence and evidence, not line count alone. Exact duplicate blobs or same basenames are candidates, not deletion permission; generated source/runtime mirrors may be deliberate. No-reference findings are not proof of dead code.
4. Use a small reviewed PR with characterization tests, dependency checks, explicit rollback and relevant [verification](../verification-before-completion/SKILL.md). Do not broadly rename or delete files, modify financial formulas or change operational schedules to satisfy architecture metrics.
5. Run the [offline inventory](../../../scripts/dev_architecture_v110.py). It reports static observations, not a complete graph or live security audit. Keep output local or review before publication.

Design reference: [Matt Pocock skills](https://github.com/mattpocock/skills), adapted for the existing system.
