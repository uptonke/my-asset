# AGENT 2.0.0 RC2 — final safety certification

RC2 freezes research functionality; it does not authorize release or trades. The release evaluator is an offline completeness check of reviewed evidence, not an independent verifier of that evidence.

Run from a clean checkout of the intended release commit:
`python scripts/agent_release_gate_v200_rc2.py /private/path/to/reviewed-manifest.json`

The manifest must contain version AGENT_2.0.0_RC2, exact 40-character commit, research_only=true, and false execution_permission, ranking_permission, ledger_write_permission, pit_permission, provider_permission. The gates object must contain ui, authorization, receipt_integrity, automation, duplicate_event, provider_fault, database_fault, quantitative_governance, deployment, rollback. Each has status (PASS/PENDING/FAIL), reference (a short non-sensitive evidence locator), reviewed (boolean). Keep private evidence outside this public repo. Missing review or reference cannot pass. A mismatch exits 2; pending/failed gates exit 1; all reviewed PASS exits 0 with READY_FOR_MANUAL_REVIEW, never release_authorized=true.

For same-week automatic deduplication: inspect a naturally occurring second workflow_run or enabled schedule for AUTO_SLOT_ALREADY_CLAIMED_NO_RETRY, then confirm one slot and no second research receipt using owner-scoped read-only checks. Do not delete a slot or intentionally modify live NAV. A manual dry run or an offline mocked event is insufficient.

For fault certification: existing tests plus RC2 mock the actual telemetry entrypoint and saved-provider lookup. They do not simulate a real Gemini outage; dry research does not invoke Gemini. Live-mode provider failure remains a separate isolated test, with no paid call or live trade authorized by this PR. Never disable production database connectivity or credentials for a test. Database outages and ambiguous claims must stop without retry. Record unresolved evidence as PENDING.

Pin the reviewed commit before tagging; re-evaluate if the target changes. Rollback via reviewed revert PR, no history rewrites, no schema drops, no deletion of immutable receipts or slots. Validate rollback on an isolated checkout with the existing regression suite, then obtain explicit approval before release/tag or production rollback. This PR does not perform either operation.


## Finalization record — 2026-12-13

- Main RC2 regression and isolated fault/rollback evidence: Actions runs 49058952130 and 49059938709. The rollback rehearsal covers the RC2 merge and selected regressions only; provider/database faults are synthetic.
- Production NAV-triggered dry research: run 49000627189.
- Production duplicate probe: run 49091199822, commit e1e1baf10df79e031e239b383b17356112452049, event workflow_dispatch. The existing owner-scoped production slot was read and the original guard returned AUTO_SLOT_ALREADY_CLAIMED_NO_RETRY with no worker invocation or insert. The event context was simulated under a select-only adapter. This is production duplicate-guard evidence, not a naturally occurring second automatic event.
- GitHub Cron fallback: UNVERIFIED. The diagnostic explicitly emitted REAL_SCHEDULE_NOT_VERIFIED_BY_MANUAL_PROBE. No root cause is established. Retire the temporary diagnostic workflow; retain the original NAV trigger and Sunday 11:15 Taipei backup in Private AI Shadow Research unchanged.
- Final candidate must be the exact reviewed commit after cleanup. Obtain a matching private dry receipt and main CI, keep the reviewed manifest private, and run the evaluator from that checkout. Do not confuse older commit receipts with exact deployment evidence.

The existing strict duplicate_event release gate remains PENDING absent genuine second automatic-event evidence. This record does not waive that gate, change the evaluator, authorize a tag, or certify the scheduler. Any proposed research-only conditional release with an explicit Cron/automatic-event exception requires separate owner approval and a reviewed change to the release policy before tagging. Do not mark unobserved behavior PASS.
