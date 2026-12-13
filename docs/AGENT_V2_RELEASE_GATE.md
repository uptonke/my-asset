# AGENT 2.0.0 release gate (research only)

Do not label the release PASS solely from a green workflow. Record the exact main commit and evidence for each gate; missing evidence is PENDING, not PASS.

| Gate | Required evidence |
| --- | --- |
| UI | Desktop/mobile acceptance of 1.9.11 overview, links, missing/invalid receipts, no writes; private screenshot |
| Authorization | Disposable PostgreSQL owner/other-owner/anonymous and append-only tests; read-only production privilege/RLS audit |
| Receipt integrity | Browser tamper regressions and SQL identity/permission constraints |
| Automation | Actual successful NAV-triggered dry receipt; same-week second automatic event blocked by slot claim; no provider call or source refresh |
| Fault handling | Missing/stale modules, worker failure, claim conflict, unconfirmed insert and provider/source failure; no automatic retries |
| Quantitative governance | Existing ECON/MC/CRO regressions; no model promotion, no trading, no fabricated engine-level OOS returns |
| Deployment | Main CI, matching private receipt commit, rollback procedure and unresolved exceptions documented |

A prospective cohort registration is not a mature out-of-sample result. Future 4/13-week observations are research-only. Do not require artificial observations for release.

## Safe verification

Use disposable databases and synthetic fixtures for destructive tests; never mutate live telemetry, claims, NAV or ledger to simulate a fault. Inspect live role grants and policies read-only. For duplicate-event verification use a naturally occurring or explicitly approved repeat NAV event; do not delete an existing slot. Manual dry runs do not test automatic deduplication. Optional schedule enablement is not presumed.

Rollback: revert the affected code commit through a reviewed PR; preserve all existing immutable receipts and claims. Do not drop columns/tables or replay claims. Revalidate CI and private dry receipts on the resulting main commit.

## Status at introduction

This is a checklist, not a certification. Actual automatic success was observed in run 49000627189; live duplicate-event, live role audit, private overview display and provider failure evidence are not established by this document. No change to production permissions or schema is authorized.
