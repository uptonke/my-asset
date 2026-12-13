# AGENT 2.0.0 Research Only — conditional release decision

Owner approved the research-only conditional release on 2026-12-13 after disclosure of the unverified Cron fallback and recommendation to end feature development. This is an explicit, narrow policy exception, not certification of Cron.

Target (immutable historical candidate): 4db99d12284cf84bd45d75420140fc4e35420e0b.
Do not tag the moving main branch by default. This governance record is intentionally a later commit; it applies only to the exact target above, not to itself or subsequent ECON/DB/MC changes.

## Evidence
- Final candidate Validation Gate: https://github.com/uptonke/my-asset/actions/runs/49093189622
- Final candidate private dry run: https://github.com/uptonke/my-asset/actions/runs/49093301291 (43 Python tests passed, complete research receipt).
- Independent read-only production database lookup, 2026-12-13: run 49093301291 attempt 1; PASS, DRY_RUN, COMPLETE_RESEARCH_RECEIPT; exact target commit; execution_permission=false, ledger_write_permission=false.
- Production NAV-triggered automatic research: run 49000627189.
- Production duplicate guard: run 49091199822; actual production slot, simulated automatic event under select-only adapter, no insert or worker invocation. Real second automatic event remains UNVERIFIED.
- Isolated failure injection and local RC2 merge revert: run 49059938709. This is not a production outage or database disaster recovery exercise.
- RC2 regression: run 49058952130.
- Prior desktop private UI and database role/RLS audit: reviewed during RC1; not proof of every mobile interaction or future deployments.
- Statistical maturity remains insufficient; prospective outcomes are not proven investment performance.

## Exception
Only the missing genuine second automatic event/Cron evidence may be accepted as an exception. The duplicate_event strict gate remains PENDING; a separate conditional evaluation may report ACCEPTED_EXCEPTION only if every other gate is reviewed PASS, no failed gate exists, the exact target matches, and the approved production guard evidence is recorded. No automatic release authorization; owner review remains required. Do not change the original strict evaluator or report a strict PASS.

Primary NAV trigger and Sunday 11:15 Taipei fallback remain configured. If weekly research is missing, inspect the actual receipt/NAV date and use an authorized manual dry run when appropriate. Do not infer a successful weekly update from a green unrelated workflow. Cron reliability remains UNVERIFIED and its root cause unknown; obtain real evidence later, without rewriting history.

Research only: no ranking, execution, ledger writes, PIT promotion, or provider calls are authorized by this release decision. Existing separately authorized features are not altered by this document. No new models, data changes, or operational permission changes.

Tag name proposed: agent-v2.0.0. Tag the exact target only after conditional gate output and review of this policy PR. Never move or overwrite an existing tag. This document itself does not create a tag or publish a release.
