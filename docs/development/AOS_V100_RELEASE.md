# AOS 1.0.0 — Offline Research Preview release candidate

Base 991af8b7fb3c4fccdb7e713a3409222a041f965b. PR 277 merged; candidate 035badbdb1ba1633c098abfca86a9d1c32a4d68c, Validation Gate 49194570389 and Performance Attribution 49194570380 both PASS, including all ten permanent AOS steps. Merged tree b595c8d3b777ef6e7f55642e6d30a5d30ae2850d equals reviewed candidate tree. No separate post-merge run asserted. This is a preview-only release preparation, not a release or authorization.

## Scope and acceptance

Run from a checkout with Python 3.11+, Node 24 and POSIX private temporary directories:
```sh
python -m aos.preview_v100 --case complete --format html > /tmp/aos-preview.html
python -m aos.preview_v100 --case missing --format json
```
Open the first local file in a browser. The command accepts only six fixed public synthetic cases, never a report file, account, credential, user-supplied prompt or URL. Actual V050 local execution, static HTML (no JavaScript, remote resource, network, server, auth or application integration). Show evidence units and source dates, execution trace and receipt hashes, known/unknown accounting, fixed safety notice, no numerical evidence for abstention. No browser automation/visual acceptance claimed; static parser checks only. No report uploaded or committed. All displayed values are synthetic, including NAV 110 TWD and cash zero. Fixed wire body is not a real LLM response. Temporary ledger removed. HTML escape all values, restrictive CSP, no external links/forms. Report integrity and flags checked, not a trusted source certificate. V050 mission ID suffix limited to 24 characters so its total 32 matches V030 step/plan ID maximum; boundary regression added. No financial formula change.

## Candidate gate

Use [fixed preview evaluator](../../scripts/aos_release_gate_v100.mjs) (DEV attestation evaluator reused, no exceptions). Required exact-target gates: candidate CI; offline security regression; full static inventory (not full security audit); synthetic E2E; static report; isolated rollback; independent review. All seven must pass for ready-for-owner-review; release_authorized always false. No self-attested promotion, no actual live or production gate admitted. CI observations must be reviewed against actual run, job, step, exact head and content-equivalent merge tree (do not claim separate merge run). Missing/skipped/stale/unreviewed evidence pending; known failure blocked. Independent review pending at authoring; no release/tag in this PR.

The existing Validation Gate retains all previous checks. New static report and gate regression steps plus candidate-branch-only full static inventory (check checkout tree equals candidate tree, report actual checkout SHA) and isolated rollback rehearsal: detached local worktree at exact single-commit PR head, reverse that commit without committing, compare resulting index tree to exact parent, remove disposable worktree. Does not change main, tags, remote, data or runtime deployment. Only V100 change rollback rehearsed, not all prior AOS or production rollback. Rehearsal and full inventory evidence pending until actual CI run. No new triggers, secret access, workflow permission, artifacts or live job. Historical RED, local test execution, local full checkout and independent review unavailable; self-review of actual diff. Existing AGENT 2.0.0, ECON preregistration, DB source and private publication unchanged.

## Stop and evaluate

Proposed tag only after exact candidate checks, independent review, merge and separate owner approval: `aos-v1.0.0` (title explicitly Offline Research Preview; immutable exact merged target, never moving main). Keep all live research and Multi-Agent development blocked pending a new scope decision. Preview lacks actual authenticated owner/source retrieval, production persistence and readback, genuine live planner, independent blind benchmark and actual cost measurement. Gemini grouped gateway not a generic planner; no workaround. MC simulation and statistical eligibility unbound. Static UI is not production Portfolio Terminal. Before any actual finance-agent release, separately review private data egress/transport, live model budget and credentials, owner isolation/retention, real source verification/PIT, real comparative evaluation including single-agent versus existing AGENT, fault handling and independent review. Do not extrapolate CI or synthetic scoring to investment performance. Prefer first close these gaps and measure incremental value before multi-agent architecture. No owner-approved exception asserted.

## Post-merge evidence review — 2026-12-14

Immutable proposed preview release target: `3421e27dcb36e87825c434b64b66bb3deb615753` (PR 278 merge, 02:03:26 UTC). Exact tested PR head `eadbc8bde3562748b502ed28d5c843cc3022750b` and merged target have identical tree `d50fb30dd72e9b4b0fcfaacd8dbbf9ab81d264f0`. This later documentation update records evidence for that target, not a new release target. No separate post-merge workflow run was returned for the merged target. [Validation Gate 49195410288](https://github.com/uptonke/my-asset/actions/runs/49195410288), attempt 1, validate job 151340079636, and [Performance Attribution 49195410287](https://github.com/uptonke/my-asset/actions/runs/49195410287), attempt 1, succeeded on the exact PR head. Publish job skipped as intended.

| Fixed gate | Reviewed status | Evidence |
| --- | --- | --- |
| candidate_ci | PASS | Both exact-head workflows succeeded; all permanent AOS regression steps passed. |
| offline_security_regression | PASS | Safe calling/plan admission, synthetic runtime and preview scope, escaping and permission negative controls passed; not a full security audit. |
| static_inventory | PASS | Job step 26; checkout SHA 5ab41ef2b13bc00fa3e335bbf5e2387aa0658768; checkout tree equality check passed; 1166 tracked files, 41 workflows, 0 unparsed entries, no tracked cache. |
| synthetic_e2e | PASS | Single agent integration (13 Python tests), preview (7 Python tests, six fixed cases). |
| static_report | PASS | Step 25; HTML parser, no external attributes/scripts/forms, escaped values, required status, zero versus missing and digest checks. No browser visual acceptance. |
| rollback_rehearsal | PASS | Step 26 log AOS_V100_ISOLATED_REVERT_TREE_PASS; candidate reversed in disposable worktree to base tree b595c8d3b777ef6e7f55642e6d30a5d30ae2850d. Not production rollback. |
| independent_review | PENDING | GitHub PR 278 reviews endpoint returned empty list. This review is implementer self-review; no separate independent reviewer established. |

Actual validate log shows 127 AOS Python tests across eleven suites, plus Node regressions including AOS_V100_PREVIEW_GATE_SYNTHETIC_PASS. One-time V010 baseline inventory step intentionally skipped; new V100 inventory executed. No inventory JSON review outside CI or local checkout/test execution. No full credential scan, branch protection, tenant isolation, live model or actual financial performance claim. No new behavior, test threshold or workflow change in this documentation update.

Strict status **PENDING (6/7)** under the unchanged fixed gate rules; verified level CI_PASS; no exception, no release authorization. This is a human-readable assessment of the actual evidence under the evaluator rules, not a separately executed release attestation. No AOS tag was observed (exact tag ref lookup returned 404); releases listing contained DEV and AGENT only. Independent review of exact target and separate explicit owner approval are required before publishing aos-v1.0.0. No new provider/data/storage authority or Multi-Agent admission. Do not dispatch the main Validation Gate solely to obtain post-merge evidence, as its manual main path publishes reports. Preserve this target and rollback evidence.

## B.6 review preparation

See [exact-target review packet and draft release notes](AOS_ACCEPTANCE_CLOSEOUT_V110B6.md#review-b--aos-v100-offline-only). Fresh head/merge tree, actual jobs and log witnesses reconfirm the six supported gates. The seventh independent review gate remains pending; no tag found and no release authorization asserted. This documentation does not alter the immutable V100 candidate.
