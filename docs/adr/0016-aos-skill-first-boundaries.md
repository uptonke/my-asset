# ADR 0016 — AOS incremental Skill-first boundaries and versioned Skill Receipt contract

- **Date:** 2026-12-23 (Asia/Taipei)
- **Status:** Proposed (architecture direction accepted for PR-A/PR-B scoping; no live provider, paid spend, migration, deployment, or release authority)
- **Base commit (`origin/main`):** `cce89765cf863544fd22e101becd121e02cb9f67` (PR #371; post-PR #366 `686f77454f73eb22ed309618880f3dbf51282b85`, PR #367 `dc01c59ff62094150253c3b8fa12c853480304ee`, PR #368 `5e9a88402196cacef8fee0383e2cbe525443cb17`)
- **Supersedes / Superseded by:** None (extends [ADR 0002](0002-aos-architecture-foundation.md) and [ADR 0006](0006-aos-signed-permit-and-executor.md); preserves [ADR 0008](0008-hq-presentation.md) and [ADR 0011](0011-hq-local-decisions.md))

## Context

Following PR #366 (`matched-financial.json`), PR #367, and PR #368, a read-only Skill-first Architecture Review verified that the existing AOS implementation already shares a single execution engine (`aos/single_research_agent.py:run_research`) across logical roles (`CIO`, `CRO`) and enforces allowlisted deterministic tool replay (`aos/quant_tool_catalog_v020.json`, `aos/quant_tool_registry.py`, `aos/safe_function_calling.py`).

Two structural gaps remain before multi-role real financial data and multi-task LLM orchestration:

1. Domain procedure definitions, role tool scopes (`ROLE_TOOLS` in `aos/dual_research_agent.py`), and task routes (`TASKS` in `aos/orchestrator.py`) are currently hardcoded in Python rather than versioned manifests bound into receipts.
2. There is no explicit boundary documenting the separation between developer skills (`.agents/skills/`) and future runtime research skills, nor a versioned receipt extension that preserves frozen `AOS_PROVIDER_V010` / `V110B` / `PERSONAL_PAID` / `AOS_RUN_EVENT_V1` contracts.

## Decision

Adopt **Option B — incremental Skill-first architecture on the existing single-engine AOS runtime**, preserving the existing AOS mainline roadmap (`AOS_ROADMAP.md`, `AOS_INTEGRATION_ROADMAP_V1X.md`).

### 1. Strict separation: DEV Skills vs Runtime Research Skills

| Dimension | DEV Skills (`.agents/skills/`) | Future Runtime Research Skills (planned PR-C) |
|---|---|---|
| Purpose | Developer / coding-agent workflow instructions | Reusable, versioned financial research procedures invoked at runtime |
| Registry | `.agents/skills/registry.json` (`version: 1`, `{name, path}` only) | Separate static `aos/research_skill_catalog_v1.json` + read-only `aos/research_skill_registry.py` |
| Enforcement | `scripts/dev_governance_v109.py` (exact 1:1 bijection with `AGENTS.md` and `SKILL.md` frontmatter) | Static schema, SemVer, SHA-256 digest, tool-subset check against `quant_tool_catalog_v020.json`, and trusted `Policy` / `SafeDispatcher` enforcement |
| Trust level | Trusted developer guidance (not a runtime permission) | **Untrusted content** at privilege boundaries; manifest is descriptive only, never grants authorization |
| Loading rules | Local repo checkout | Allowlisted immutable local revisions only; **no remote loading, dynamic install, arbitrary code, shell, or SQL** |

Do **not** modify `.agents/skills/registry.json` or `scripts/dev_governance_v109.py` to host runtime skills. Do **not** alter `aos/quant_tool_catalog_v020.json` or `tests/test_aos_quant_registry_parity.mjs` parity rules.

### 2. Baseline preservation and staged migration

- Retain existing hardcoded `ROLE_TOOLS` (`aos/dual_research_agent.py`) and `TASKS` (`aos/orchestrator.py`) as the comparison baseline.
- Do not migrate active callers onto the new Skill Catalog until PR-C (minimal offline catalog, static loader, negative tests) and PR-D (matched offline evaluation and cross-role/fault isolation tests) pass behavioral compatibility and permission regressions.
- Frozen benchmarks (`examples/aos_multi_benchmark/*.json`, `matched-financial.json`) remain immutable.

### 3. Immutable separation-of-duties and admission boundaries

Shared execution engine or shared skill definitions **never** imply shared identity, context, credentials, budget, or approval authority:

1. **Producer vs Independent Auditor:** `CIO` / `CRO` producers may never approve their own outputs. Independent auditing retains separate replay context, separate resource budget, `target_sha256` verification, and independent data panel recomputation (PR #366 proved full submission replay intercepts unit/source-digest tampering missed by numeric recomputation alone).
2. **CIO vs CRO:** Retain distinct `Policy` tool scopes, independent findings, and fail-closed `NEEDS_REVIEW` withholding on opinion conflicts.
3. **Research Runtime vs Admission / Billing Control Plane:** P-256 signed one-shot permits, pinned trust root, Cloudflare Durable Object consume, SQL `revoked_permits`, restricted executor role, dedicated provider key, and integer billing review remain isolated from skills, prompts, and tool outputs.
4. **Owner Human Gate:** Live provider enablement, spend caps, private data egress (AOS 1.2), risk acceptance, and any trade/ledger write require separate explicit owner authorization.
5. **HQ Read-only Presentation:** Preserve `connect-src 'none'`, standalone `hq.html`, 16-staff catalog, and zero execution/approval backchannel.

### 4. Proposed future Skill Receipt contract (`AOS_SKILL_RECEIPT_V1`)

This contract is **additive and forward-looking**. It does **not** alter frozen `AOS_PROVIDER_V010`, `AOS_GEMINI_PLANNER_V110B`, `PERSONAL_PAID`, or `AOS_RUN_EVENT_V1` schemas, nor retroactively mutate historical receipts. When multi-skill LLM or real-data orchestration is introduced (post-PR-C/D and separate admission approval), emit a sibling/versioned receipt binding:

| Field | Type / Rule | Notes |
|---|---|---|
| `schema_version` | `"AOS_SKILL_RECEIPT_V1"` | Explicit version; unknown versions fail closed |
| `task_id` / `run_id` | Non-empty string | Correlates with orchestrator run / `AOS_RUN_EVENT_V1` |
| `role_id` | Enum (`CIO`, `CRO`, `AUDITOR`, `SINGLE`, `PUBLIC_MONITOR`) | Logical identity; must match admitted `Policy` |
| `skill_id` | Pattern `[a-z][a-z0-9_]{0,63}` | Must resolve from allowlisted immutable catalog |
| `skill_version` | SemVer string | Exact pinned revision |
| `skill_sha256` | 64-hex lowercase SHA-256 | Digest of canonical skill manifest + procedure bytes (or `prompt_template_sha256` when LLM-backed) |
| `catalog_sha256` | 64-hex lowercase SHA-256 | Digest of pinned `research_skill_catalog_v1.json` |
| `tool_receipt_sha256` | List of 64-hex SHA-256 | Exact receipts from `SafeDispatcher` / replay workers |
| `input_manifest_sha256` | 64-hex lowercase SHA-256 | Point-in-time source identity / manifest digest |
| `provider_model` | Object or `null` | `{provider, id, version}` when LLM invoked; `null` for deterministic runs |
| `request_sha256` / `payload_sha256` | 64-hex SHA-256 or `null` | Bound to existing provider-contract digests when LLM invoked |
| `usage` / `cost_basis` | Nullable safe integers / `"UNKNOWN" \| "ESTIMATED" \| "REPORTED"` | Missing usage or cost is `null` / `"UNKNOWN"`, **never `0`** |
| `admission_decision` / `policy_sha256` | `"ADMITTED" \| "DENIED"` + 64-hex SHA-256 | Trusted admission record (not skill self-attestation) |
| `status` / `reason_code` | Bounded enum / `[A-Z_]{1,64}` or `null` | Fail-closed outcome (`COMPLETE`, `ABSTAIN`, `BLOCKED`, etc.) |
| `research_only` / `execution_permission` / `ledger_write_permission` | `true` / `false` / `false` | Preserve non-execution invariants |
| `receipt_sha256` | 64-hex lowercase SHA-256 | Canonical digest of the receipt body (excluding `receipt_sha256`) |

Single-shot fixed-prompt Gemini probe (`AOS 1.1.0b`) already pins `request_sha256` and `payload_sha256` inside its signed P-256 permit and **does not** wait on `AOS_SKILL_RECEIPT_V1` or PR-C.

### 5. Explicit separation: TWSE 14-day data pipeline pilot vs real AI model pilot

Passing the deterministic TWSE 14-day data pipeline pilot **never** qualifies, authorizes, or substitutes for real AI model admission or private portfolio data access.

| Dimension | TWSE 14-day Public Data Pipeline Pilot | Real AI Model Pilot (AOS 1.1.0b → 1.5.0) |
|---|---|---|
| Scope | Deterministic daily fetch of public `TWSE_FMTQIK` & `TWSE_HOLIDAY_SCHEDULE` (`Asia/Taipei` 18:00), `AOS_RUN_EVENT_V1` JSONL + SHA-256 verification | First: one manually authorized public synthetic Gemini request (`1.1.0b`); later: separately approved real data (`1.2.0`) & matched single-agent benchmark (`1.5.0`) |
| LLM / Paid API calls | **0** (deterministic Python only) | Strictly gated; `1.1.0b` requires separate signed P-256 permit, dedicated project/key, and owner spend approval |
| Data classification | Public TWSE market & holiday announcements | `1.1.0b`: public synthetic only (zero private data); `1.2.0`: separate privacy, minimization & egress review |
| Prerequisites | PR-B calendar hardening merged; fixed start/end dates, official calendar snapshot, field & pass rules frozen before Day 1 | PP-01/PP-02 operational controls, R-01/R-04 policy compliance, hosted SQL/Edge/DO readback, independent review, exact bundle pin & owner approval |
| Acceptance criteria | Denominator = actual trading days `N` over 14 calendar days; verified success `>= ceil(0.8 * N)` (missed or unverifiable trading days count against denominator); closures recorded with official evidence and `NO_PUBLICATION`; manual intervention `<= 2` days; total maintenance `<= 60` min | Validated response & usage/cost receipt readback, independent billing reconciliation (unknown remains `UNKNOWN`, not `0`), emergency disable/revoke drill verified; for `1.5.0`, matched blind task families vs RULE & AGENT 2.0.0 |
| Estimated cost | \$0 (no paid API / no new cloud infra) | Separately approved conservative USD-micros estimate capped per permit; actual billing reconciled post-attempt |
| Estimated timeline | Prep: 0.5–1 work day (PR-B) + 14 calendar days live observation (PR-C/PR-D can proceed in parallel) | External prep & review dependent (not calendar-bounded by TWSE pilot); single-attempt window only after explicit owner sign-off |
| Stop / Rollback | Stop fetching, preserve all delivered run directories and `pins/<run_id>.sha256`, revert PR-B if needed | Immediately disable flag & revoke dedicated credential, commit `revoked_permits`, quarantine registry on drift/restore, retain all immutable evidence |

## Alternatives considered

- **Option A — Status quo:** Lowest immediate risk, acceptable only until `1.1.0b` fixed probe; leaves role scopes, task routing, and procedures duplicated/hardcoded as AOS grows.
- **Option B — Incremental static Skill Catalog + existing single runtime (selected):** Reuses existing provider/tool/DAG/governance investments, keeps zero runtime bloat, and cleanly bounds risk via PR-A/B/C/D.
- **Option C — Separate persistent agent runtime per role:** Stronger OS-process isolation, but multiplies deployment, context-sync, budget, and maintenance overhead without demonstrated need for a single-owner low-budget research system.

## Constraints, costs and downside risks

- Common-mode errors remain possible if producer and auditor share flawed underlying formulas or correlated external data; independent source panels and full replay remain mandatory.
- Static manifest governance adds modest maintenance (~4–6 person-days across PR-A/B/C/D, \$0 additional infrastructure or API spend).
- Existing `ECON` V1713 preregistration, `AGENT` 2.0.0 conditional release, `DB` source identity, `PUB`, and `PRICE` policies remain authoritative and unchanged.

## Verification and rollback

- **PR-A checks (docs-only):** `python3 scripts/dev_governance_v109.py` (including strict PR-base preservation), `python3 scripts/dev_architecture_v110.py --check`, exact diff review confirming zero runtime/SQL/Edge/workflow/benchmark changes.
- **Rollback:** Revert PR-A via reviewed PR. No runtime state, SQL schema, tag, or historical handoff evidence is altered.
