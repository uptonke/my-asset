# STAT 0.9.0 — Independent statistical and financial systems audit assignment

Status: PENDING independent review. Prepared by the implementation assistant, not an independent audit report.

## Role and immutable targets

Act as an independent financial-statistics, software-correctness and security auditor. Repository: uptonke/my-asset only. Review read-only; do not implement fixes, merge, publish, deploy, use secrets, query private financial records, execute production SQL or invoke any paid provider. Local synthetic tests and offline builds are permitted. Do not assume a green CI result proves statistical correctness or production acceptance.

Baseline before STAT: 88fe21a33e8d3ff24dfeb9aa93cddc717c9ebee1.
Review target (merged STAT 0.8.0): 10d9c71a8d4c481b502f9715bfb2b3228a05e093.
PR 317 tested head: 9da2259eca0df4028d227386162f16d4d7cf52fe.
The 62-commit comparison from baseline to target contains 30 changed paths. Review PRs 310–317 and affected dependencies, not unrelated AOS provider development. Do not substitute latest main for the pinned target; report any drift separately.

Read AGENTS.md, docs/development/HANDOFF.json, .agents/skills/registry.json, the complete applicable skills (financial-research-validation, financial-tdd, code-review, verification-before-completion, security-review, release-governance, development-memory, requirements-review, architecture-review, and systematic-debugging if needed). Read ADR 0007, STAT_V000.md through STAT_V080.md, existing ECON frozen registry and AGENT release contracts, source-of-truth policy, relevant producer contracts. Verify actual source, actual changes and actual CI; handoff/docs alone are not evidence.

## Changes under review

| PR | Milestone | Tested head | Merged target |
| --- | --- | --- | --- |
| 310 | V000 foundation | 9cd248d3b11cd895d082b7cdb87b53ebfd7a26cb | 517b17464bd0143059f45f6d8a477659b1e4004b |
| 311 | V010–V020 | 491c80438ab991fbd3b82a80802f61962a64bb7f | 2be8bbc6d7035fc871a3877d9d0946419e303ad4 |
| 312 | V030–V040 | 6fafbb32b7a42ec6940a12acd90cb7c7bfc32a95 | 8d392115c475df9750c2b3d61fe803f483cca7be |
| 313 | V050 chart audit | b2a78852db01a7e6a4204078321415c8c4ebd9d2 | 19eaf7d22d03222c3ee51b8eafb9fd528e0181d0 |
| 314 | V051 chart fixes | 866212ca6be99ce9739886ef403feefdc1adbf4b | 70107a9a4f69dbace75a9d10c97b88ed9bf78ca3 |
| 315 | V060 adapters | c2f0f9025ca6734c37356b8a74081a695f359b29 | 8dbff65ba644ed4bc3febefefbf4ecd4e144e0a7 |
| 316 | V070 evidence sidecar | a777e77eb86deff633b64c3a2a0c8b34e1f570bd | e37282a787496eb054eec2386ab0210f4e8b9ff8 |
| 317 | V080 adversarial tests | 9da2259eca0df4028d227386162f16d4d7cf52fe | 10d9c71a8d4c481b502f9715bfb2b3228a05e093 |

## Required audit dimensions

1. **V020** — scripts/stat_comparison_v020.py. Independently recompute the binary-count witness (A successes 90/100 and 2/20; B 19/20 and 20/100; equal reference weights). Check exact pooled delta -53/120, standardized delta 3/40, arm-swap/order invariance, mixed direction/ties, zero-weight groups, failure policy, complete denominators and exclusion handling. Test malformed types, source and plan digests, nonfinite values, availability and frozen-cohort integrity. Distinguish a self-consistent digest from authentic preregistration. Unsupported nonlinear metrics must not become pooled arithmetic merely through relabeling.
2. **V040** — scripts/stat_sensitivity_v040.py. Verify exact paired means, median, quartile convention, window endpoints, complete planned cohort, finite-range identification bounds for both arms missing/one missing, direction changes, low sample, overlapping windows and all-zero cases. Independently derive mean -3/4, median 2, and bounds [-1,4] for the supplied missing-B fixture. Evaluate distinction between descriptive ranges, confidence intervals and significance. Check named window claims and preservation of units, horizon, sample and assumptions across consumers.
3. **V050/V051** — scripts/stat_chart_audit_v050.py, canonical assets/js/src/app.bundle.source.js, generated assets/js/app.bundle.js, index.html, and builder. Review actual PR 314 diff, all changed updateCharts paths and upstream producers. Test null/blank/zero values, invalid dates/duplicates, FIRE gaps and actual yearly selection, SML/CML negative beta and high values, reference slope, unavailable inputs and fallback flags, chart axes, tooltip units and missing coverage. Check rolling 13-row windows, numeric return domain, actual observation cadence and 52-period assumption, partial samples, zero/undefined volatility and Sharpe, chronological/time-axis geometry. Identify preexisting upstream limitations separately from introduced regressions. Source pattern audit is not a parser or proof of repair. Run existing build/check and chart test; inspect actual chart-specific synthetic rendering if feasible, including narrow layout. General browser acceptance does not establish every chart or private runtime result.
4. **V060/V080** — scripts/stat_financial_adapters_v060.py and canonical PERF matched_report, ECON audit_forward/source_records/spec, MC simulate, OPT matched/summarize/replay. Reproduce positive, partial, stale, incompatible and tampered cases with producer-generated inputs, not only handcrafted report shapes. Check date/currency/unit convention, original metric parity, failure/missing denominators, branch identity and initial weights, all model/strategy/penalty families, loss vs return signs, VaR/ES expected tail mass and discrete boundaries, lower return domains. ECON: exact registered spec/digest, registration and archive deadline boundaries, 60 archives and 48 origins per horizon, status/asset/loss consistency, trial identity and unchanged frozen code/fingerprint. Do not assume aggregate receipts can independently authenticate original evidence. OPT injected replay tests exercise matched report and summary only; run a bounded real synthetic replay if feasible and record limits. ECON forward fixture does not test actual database capture or forecast fitting.
5. **V070** — scripts/stat_agent_aos_v070.py, AGENT V198/V199, aos/financial_benchmark.py and relevant validators. Verify engine/selection/receipt binding, native-universe differences, Gemini same-input claims, 26-week retained registered cohorts and 4/13-week prospective windows, maturity and observed context vs engine outcomes, privacy projection and malformed types. Check canonical AOS all-planned-slot scoring, truly wrong answers vs missing trials, invalid/unsafe/unknown-budget slots, suppression of contrasts, fixed public fixture and no architecture superiority. Inspect typed STAT fact output (metric/unit/window/coverage/provenance retained or lost, ambiguous standalone interpretation); no natural-language truth classifier. Check false authority flags on every status/exception and actual absence of any production caller, SQL, gateway, model, provider, ledger, promotion, release or schedule permission expansion.
6. **Cross-cutting** — exact baseline/target diff, all callers, canonical source/runtime parity, offline-only dependency/import graph, safe input failures, bounded work, source digest/time trust boundary, no data disclosure, no unintended financial formula changes or new permissions, no frozen protocol mutation. Distinguish test-only stubs and synthetic inputs from real data. Audit whether the tests actually detect defects and independently execute the relevant offline tests and new negative witnesses as feasible. Do not modify thresholds or remove failures to obtain PASS.

## Current verified CI evidence (recheck independently)

- PR 317 Validation Gate run 49488952176, validate job 152350550783: seven STAT steps succeeded (V020, V040, V050, V051 builder/Node, V060, V070, V080). PostgreSQL 16 job 152350551257 and 17 job 152350551496 succeeded; publish skipped.
- PR 317 Performance Attribution run 49488952191, validate job 152350550716: canonical financial producer boundary step succeeded; policy-console-postgres and nav-capture-postgres succeeded. Three live probes skipped as expected for this PR.
- PR 314 UI Acceptance run 49484358261 and Quant & Risk run 49484358236: historical candidate checks passed; independently verify scope and target. PR 317 did not run new chart-specific browser acceptance.
- Target canonical and served bundle identical blob 673b66264c1f7309df09d259c7f23bf75b2fcf2d, confirmed by content readback. Previous local Git checkout DNS failure means earlier test coverage was partly CI-only, not current independent execution.

Commands, from target checkout, using existing dependency versions/workflows:
- python -m unittest discover -s tests -p 'test_stat_*.py'
- python scripts/build_frontend_bundle.py --check
- node tests/test_stat_chart_remediation_v051.mjs
- inspect the actual workflow and relevant canonical producer tests, run focused negative witnesses. Use only synthetic/local data and no production dispatch.
If unable to fetch files, execute checks, obtain logs or verify an exact target, mark PENDING with precise reason.

## Required report

Return a standalone Markdown report with reviewed base/target, review independence and scope, files/CI/test evidence (actual commands, result, run/job ID, exact commit), a findings table sorted BLOCKER/HIGH/MEDIUM/LOW with exact file/line, invariant, minimal reproducible case or source reasoning, impact, correction and regression recommendation. Mark unconfirmed hypotheses separately. Include explicit per-area verdicts for V020, V040, V051, V060, V070, V080, security/research boundaries and test adequacy. Identify discrepancies between code and docs, and limitations rather than inflating claims. No invented test execution. Report no findings only if justified by evidence.

Provide distinct final decisions: (1) offline research release eligibility: GO / NO_GO / PENDING; (2) production/private integration: NOT_AUTHORIZED / NOT_VERIFIED; (3) statistical inference, trading, model promotion: NOT_AUTHORIZED. Unresolved BLOCKER/HIGH correctness or security findings or missing necessary acceptance evidence prevent offline release GO. Lower-severity findings require explicit disposition. No independent review is complete until an actual independent report has been reviewed and any required corrections reverified against a new immutable target. The implementation assistant must not self-certify independence. Owner release approval remains separate. Do not publish private data or logs. Return report to owner for reconciliation and reviewed remediation PR, not a code change.
