# DEV 1.0 release checklist

Proposed development-governance release only. No trade, deployment, data, provider or statistical promotion permission.

| Scope | Evidence already observed or required |
| --- | --- |
| DEV 1.0.1–1.0.2 | PR 259 merged; Validation Gate run 49117141090. |
| DEV 1.0.3–1.0.4 | PR 260 merged; runs 49117593140 and 49117593232. |
| DEV 1.0.5–1.0.6 | PR 261 merged; runs 49118003601 and 49118003620. |
| DEV 1.0.7 | PR 262 merged; manual runs 49118605607 and 49118740283; actual report-only commits a7cc1b6 and c1cc089. |
| DEV 1.0.8–1.0.9 | PR 263 merged; runs 49119132806 and 49119132832. |
| DEV 1.0.10 | Pending candidate CI, exact diff, merge and final target review. |

Before release: verify all applicable DEV regression steps on exact candidate; verify final merged target, relevant post-merge evidence or document its absence, actual cache guard and inventory; record residual risks, review the handoff and owner approval. If publishing tag dev-v1.0.0, pin exact approved immutable commit, never moving main by default. No tag created by this document. Do not claim branch protection, complete secret scanning, automatic skill compliance, full dependency resolution or live stale-main failure injection. No new production job required for developer-only features; existing module gates remain separate.

See [verification protocol](VERIFICATION_PROTOCOL.md) and [security policy](../../SECURITY.md). Rollback through reviewed revert; preserve original evidence.
