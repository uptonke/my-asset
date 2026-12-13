# DEV 1.0.6 — Verification protocol

This is developer governance only. The existing [AGENT release gate](../AGENT_V2_RELEASE_GATE.md), [conditional release](../AGENT_V200_CONDITIONAL_RELEASE.md), [ECON frozen protocol](../ECON_PROSPECTIVE_REGISTRY_V1713.md) and other reviewed contracts remain authoritative.

## Status vocabulary

| Status | Meaning |
| --- | --- |
| PLANNED | Scope and acceptance criteria recorded; no implementation claim. |
| IMPLEMENTED | Actual diff reviewed; tests not implied. |
| CI_PASS | Required code/CI checks for this candidate have reviewed passing evidence. |
| INTEGRATION_PASS | Required integration checks for this candidate also passed. |
| PRODUCTION_PASS | Required live checks for this candidate also passed; not a trade or release approval. |
| PENDING | Applicable evidence absent, stale, skipped or not reviewed. |
| BLOCKED | Known required failure or invalid evidence contract. |
| ACCEPTED_EXCEPTION | Scoped owner-approved exception, separate from strict pass; not a release authorization. |

Select required gates before checking outcomes; each plan includes a CI gate, and integration/production gates are added when applicable. Production requires an integration gate in this generic protocol. Document why excluded levels do not apply. A docs-only change need not run production pipelines. Do not lower required coverage after a failure.

## Offline evaluator

[dev_verification_v106.mjs](../../scripts/dev_verification_v106.mjs) exports evaluateVerification(plan, observations). Plan: target (40-character lowercase commit SHA), gates (unique id and level CI, INTEGRATION or PRODUCTION). Observations: one row per gate at most, with id, target, status PASS/FAIL/PENDING/SKIPPED, reference (sanitized opaque string), reviewed boolean, and optional exception (target, gate, approval_ref, owner_approved). A known current-target FAIL blocks even if unreviewed. A PASS requires matching target, nonempty reference and reviewed=true. Missing, skipped, stale or unreviewed observations remain pending. Exceptions apply only to current-target PENDING/SKIPPED rows with explicit matching approval attestation; known failures cannot be waived by this evaluator. Other pending gates prevent aggregate exception acceptance.

The evaluator returns strict_status and conditional_status, per-gate outcomes and verified_level; release_authorized and execution_permission are always false. Strict status never becomes PASS from exceptions. Invalid plans/observations throw; callers must treat them as blocked, not successful. An approval string or reviewed flag is an attestation, not proof of identity or authentic evidence. This helper has no network, storage, release action or production permissions. It is not used to promote runtime reports or modify the AGENT release gate.

Run `node tests/test_dev_verification_v106.mjs` to exercise synthetic scenarios. Actual CI and production evidence must be independently inspected. Later DEV enforcement may add stronger evidence acquisition and policy controls.
