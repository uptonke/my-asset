# Repository development instructions

Applies to work in this repository. Read the [architecture index](docs/development/ARCHITECTURE.md), [glossary](GLOSSARY.md), and the relevant module contract before editing. These are repository instructions, not a claim that every AI client automatically loads or enforces them.

## Scope and workflow

1. Inspect the current main SHA, relevant files, existing tests and open work. Identify canonical source, workflow entry, expected outputs and ownership; do not infer deployment state from filenames.
2. For material changes, record intent, non-goals, assumptions, affected interfaces, acceptance evidence and rollback. Resolve ambiguities from repository evidence first; ask the owner only for unresolved consequential decisions. Routine small fixes need proportionate planning.
3. Use an isolated branch from a verified base. Do not push directly to main or merge without owner authorization. Preserve unrelated concurrent work; no force pushes or history rewrites. See [Git workflow & regression debugging](docs/development/DEV_GIT_WORKFLOW.md) for deliberate staging, optional local worktrees, offline bisect and safe revert rules.
4. For behavior changes, reproduce the problem or add a failing test before implementing where feasible; use synthetic fixtures. If a RED run is unavailable, explicitly report the gap. Keep changes minimal; avoid unrelated refactors.
5. Verify the changed paths, actual diff and relevant tests. For frontend changes edit the canonical source, regenerate the runtime using the existing builder, and check parity. Legacy fragments are not authoritative.
6. Report exact commit, checks actually run, failures, missing evidence, migration/deployment requirements and rollback. A green CI run is not automatically production acceptance. Do not claim success based solely on generated reports or an agent's assertion.

## Quantitative and research boundaries

- Preserve deterministic calculation authority, units, currency, valuation date, source identity and sample definition. Missing is not zero. Do not fabricate receipts or market observations.
- Avoid look-ahead, survivorship and selection bias; preserve point-in-time availability, frozen baselines, cash flows, costs and turnover assumptions. Separate in-sample, out-of-sample, prospective and diagnostic results.
- Preserve [ECON preregistration](docs/ECON_PROSPECTIVE_REGISTRY_V1713.md): no backdating, mutation of frozen protocol or silent fingerprint changes. A complete data cohort does not imply formal inference or model promotion.
- Preserve [AGENT release boundaries](docs/AGENT_V2_RELEASE_GATE.md) and the [conditional decision](docs/AGENT_V200_CONDITIONAL_RELEASE.md). Research-only outputs grant no new trade, ledger write, policy, provider or promotion permission. Accepted exceptions are scoped, not strict PASS.
- Respect existing [DB source identity](docs/db-source-identity-v134.md), [publication](docs/PRIVATE_REPORT_PUBLISH_V135.md), [PRICE owner and throttle policy](docs/price-demand-only-v113.md) and [PRICE 1.2.0 scheduled display candidate](docs/price-background-sync-v120.md), and [approval boundary](docs/EXECUTION_READY_DRAFT_BOUNDARY.md). Do not broaden permissions or replace fail-closed checks with prompts.

## Safety and evidence

- Public repo: no secrets, raw private payloads, full private conversations or private screenshots in commits, PRs, artifacts or logs. Use redacted/synthetic evidence. Existing owner-selected backup policy is not permission to publish other private data.
- No live SQL migrations, data repair, scheduler changes, Edge deployment, secret changes, provider spending or destructive production tests without separate applicable authorization. Use disposable databases for fault injection and role tests; inspect production read-only where permitted.
- Never bypass tests, weaken thresholds, fabricate evidence or change frozen research protocols just to pass CI. If access is denied or a check is missing, state it.
- Record material architecture decisions through [ADRs](docs/adr/README.md). Keep documentation and acceptance evidence tied to exact commits and distinguish proposed from deployed.

## Source of truth

See [frontend source policy](docs/FRONTEND_SOURCE_OF_TRUTH.md), [split manifest](split-manifest.json), and [module index](docs/development/ARCHITECTURE.md). Actual code and reviewed contracts govern behavior; historical reports are snapshots. If instructions conflict with a reviewed policy, stop and identify the conflict rather than silently changing the policy.

## Task-specific skills (DEV 1.0.3–1.0.4)

- Material or ambiguous requirements: [requirements review](.agents/skills/requirements-review/SKILL.md).
- Implementation planning: [writing plans](.agents/skills/writing-plans/SKILL.md).
- Financial or data-contract behavior changes: [financial TDD](.agents/skills/financial-tdd/SKILL.md).
- Research, backtests or statistical claims: [financial research validation](.agents/skills/financial-research-validation/SKILL.md).

Read the applicable skill explicitly if your client does not load it. The [DEV scope and limitations](docs/development/DEV_V103_V104.md) distinguish documentation from automated checks.

## Task-specific skills (DEV 1.0.5–1.0.6)

- Bugs, failed CI or unexpected values: [systematic debugging](.agents/skills/systematic-debugging/SKILL.md).
- Before claiming completion: [verification before completion](.agents/skills/verification-before-completion/SKILL.md).
- Before recommending merge: [code review](.agents/skills/code-review/SKILL.md).

Use the [verification protocol](docs/development/VERIFICATION_PROTOCOL.md) and [case template](docs/development/DEBUG_CASE_TEMPLATE.md); existing module-specific gates remain authoritative.

## Task-specific skills (DEV 1.0.7)

- Auth, secrets, public data or CI permissions: [security review](.agents/skills/security-review/SKILL.md).
- PR, merge, release or deployment: [release governance](.agents/skills/release-governance/SKILL.md).

Follow [SECURITY.md](SECURITY.md) and [DEV 1.0.7](docs/development/DEV_V107.md). These do not authorize live actions or replace module-specific gates.

## Task-specific skills (DEV 1.0.8–1.0.9)

- Session resume, handoff or meaningful milestone: [development memory](.agents/skills/development-memory/SKILL.md).

Read [handoff](docs/development/HANDOFF.json), [historical archive](docs/development/HANDOFF_ARCHIVE.json) when relevant, and [memory protocol](docs/development/DEVELOPMENT_MEMORY.md). Recheck actual evidence and current main. Maintain [Skills Registry](.agents/skills/registry.json) when adding/removing skills; CI checks structural consistency, not automatic client compliance.

## Task-specific skills (DEV 1.0.10)

- Architecture review, dependency inventory or technical debt: [architecture review](.agents/skills/architecture-review/SKILL.md).

Use [technical debt review](docs/development/TECHNICAL_DEBT_V110.md) and the offline inventory; never infer deletion permission from static observations.

## Financial Research OS design workstream (proposed)

- Frontend redesign or analytical workspace changes: [financial UI design](.agents/skills/financial-ui-design/SKILL.md). Read [DESIGN.md](DESIGN.md) and the [Research OS checkpoint](docs/development/UI_RESEARCH_OS_HANDOFF.md). These are proposed migration requirements; existing module contracts, UI 2.0 RC1 acceptance and operational boundaries remain authoritative. No third-party design runtime is installed.
