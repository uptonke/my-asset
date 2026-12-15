# STAT 1.0.0 — Offline Research release gate

Status: **GO for the audited offline research target; publication PENDING owner approval and finalization PR acceptance.** This document is a later governance record, not a release, live integration, or authorization.

## Immutable target

- Proposed tag: `stat-v1.0.0`
- Exact audited commit: `7f229f5d359db82cc3e487597cdf676d6f7a651b`
- Audited tree: `ce88a029805f6f408ccf7052bafb1d6ddea7ce69`
- PR #322 actual base: `fb9b8784de2ecb6ad7141176eceaa5449cfb11d8`
- Tested PR head: `26e33ebf027e14d2392f34232b19d6b2659448bf`
- CI merge object: `513088567a9574e58603790b9fe316cf5944103d`

The PR head, CI merge object and audited merged target have identical trees. The finalization PR changes documentation and handoff only. Do not tag moving main or the later governance commit as a substitute for the audited target. Publish only after explicit owner approval of this exact target, review and merge of the finalization PR, and verified applicable CI including the PR-mode two-base handoff gate. If the candidate or scope changes, re-evaluate applicable evidence. Do not create, move or overwrite a tag as part of finalization.

## Scope and release notes

STAT provides offline descriptive statistical integrity checks: strict arithmetic comparison and aggregation reversal, paired-window coverage and missingness bounds, typed claim restrictions, chart source integrity, captured financial producer adapters and AGENT/AOS evidence sidecars. Existing formulas, canonical producers and frozen protocols remain authoritative. No new model, operational caller, provider or permissions are introduced. Version 1.0.0 is an offline research milestone, not a production performance or statistical inference certification.

## Evidence and independent disposition

Owner-supplied independent V096 report dated 2026-12-16 (Taipei) reviewed the exact target above, reported GO within scope and closed V094 F01 (unique weekly panel at STAT V070), F02 (GitHub PR handoff retention), and PRICE test synchronization. No new findings in the reviewed scope. Earlier 16 findings and FIRE regression remained closed. Only sanitized conclusions are recorded here; the complete independent report is not published.

- [Validation Gate 49674994029](https://github.com/uptonke/my-asset/actions/runs/49674994029), job 153008907617: all eight STAT steps passed, DEV 15 tests, STAT remediation 21 tests, PRICE overlay regression PASS, preservation_bases=2, PostgreSQL 16/17 passed.
- [Performance Attribution 49674994034](https://github.com/uptonke/my-asset/actions/runs/49674994034), job 153008907967: canonical producer boundary and NAV/policy PostgreSQL jobs passed.
- Independent report: 81 STAT, 15 DEV, 26 disposable CLI cases, 105 related module tests, 15 chart cases, four PRICE injection outcomes matched expectations. These are report-derived independent results, not a new local run by the finalization author.
- Historical V094 UI/browser evidence and unchanged canonical/served blob `bef182e6f553d56caca3b83227d67e4340faae0d`; no new full browser run at V096.
- Two workflows triggered at the audited head, not nine. AOS full inventory/rehearsal and publication steps skipped; three live price/NAV probes skipped. UI Acceptance, Quant & Risk, Agent Reliability, Agent Static Baseline and three CRO workflows did not trigger at that head. Not counted as new PASS evidence.

## Boundaries and residual limitations

| Gate | Disposition |
| --- | --- |
| Offline research and descriptive integrity | GO on the pinned audited target |
| Production integration and private financial source verification | NOT_AUTHORIZED / NOT_VERIFIED |
| Statistical inference, trade execution, ledger mutation, model promotion, provider spending | NOT_AUTHORIZED |
| Historical seals and actual source authenticity | External trust boundary, not established by synthetic tests |
| V199 calls outside STAT | Existing upstream uniqueness dependency; direct V199 duplicate behavior unchanged |
| Cross-basis comparison | Denied without verified provenance; no new authority |
| Handoff retention | Actual GitHub PR two-base gate required; local or workflow_dispatch only covers cumulative minimum |
| Archive capacity | Existing per-file 50-row and 64 KiB limits remain; future growth needs reviewed archival migration |
| Production PRICE service | Not verified by test synchronization |

No exception is requested. Existing separately authorized features are not altered.

## Publication checklist (pending)

1. Confirm finalization PR documentation-only diff and no lost records. Verify actual PR CI and dual-base retention log, not a manual-only substitute.
2. Merge only after owner authorization; confirm actual merged documentation commit and compare its non-document paths with the audited target. Record any drift; do not infer acceptance of later runtime changes.
3. Obtain explicit owner approval to publish `stat-v1.0.0` at the exact audited SHA above. Confirm tag/release do not already exist; if they exist, stop and inspect rather than overwrite.
4. Create release pointing at the audited commit, include the exact SHA, evidence, limitations and link to the merged governance document (which is deliberately later than the tag). Read back tag and release and verify exact target. No deployment, migration or scheduled operation.
5. Preserve evidence and immutable tag. If a defect is discovered, document withdrawal/superseding release and use reviewed corrective PRs; do not rewrite release history or delete handoff records.

## Handoff capacity

Finalization moves three already CI-passing, unchanged early STAT milestone records (STAT-000, STAT-010-020, STAT-030-040) to the existing archive, retaining every field and evidence reference. All known issues and ongoing work remain in the active snapshot. No validator or limit change.
