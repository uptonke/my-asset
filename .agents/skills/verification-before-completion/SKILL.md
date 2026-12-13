---
name: verification-before-completion
description: Require fresh target-bound evidence before claiming implementation, integration or production success.
---

# Verification before completion

Use the [verification protocol](../../../docs/development/VERIFICATION_PROTOCOL.md) and [case template](../../../docs/development/DEBUG_CASE_TEMPLATE.md). Review the requirements and changed paths first.

For each applicable gate specify the exact claim, required level, target commit and expected evidence before running checks. Run the full relevant check, inspect its exit status and results, and record the actual reference (run/attempt, test or readback). Recheck the candidate commit if it moves. Missing, stale, skipped, unauthenticated or scope-mismatched evidence is not PASS.

A passing CI run is evidence only for that run's actual checks. Distinguish isolated tests, integration, real deployment and statistical maturity. A synthetic UI, disposable SQL test or simulated event cannot stand in for a real production observation.

Record failures and pending items; do not hide them behind aggregate green status. Exceptions require an explicit owner decision bound to the precise gate and commit, cannot override a known failure, and never become strict PASS.

The [offline evaluator](../../../scripts/dev_verification_v106.mjs) checks attestation structure, target binding and conservative aggregation. It does not fetch or authenticate evidence, infer all required gates, approve releases or replace any existing module evaluator. Independently verify actual evidence and keep sensitive references private.

Design reference: [Superpowers](https://github.com/obra/superpowers).
