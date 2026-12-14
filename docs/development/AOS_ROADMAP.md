# AOS — evidence-bound development roadmap

Baseline: 11f25e90b8bb806514d4c784569363d7ab05a423. Proposed, dependency-ordered; not blanket implementation, provider, deployment or release approval. AOS 0.0.0 only in this candidate. See [ADR 0002](../adr/0002-aos-architecture-foundation.md).

## Inventory and reuse seams (observed in baseline source)

| Existing capability | Actual path / observed entry | Proposed AOS seam, not implemented |
| --- | --- | --- |
| AGENT evidence registry | `assets/js/agent-evidence-v190.mjs`: METRICS, buildEvidencePreview; canonical metric owners and provenance checks | Evidence tool adapter; do not duplicate metric registry. |
| Source and research adapters | `scripts/agent_evidence_sources_v190.py`: build_inputs, preview_coverage; `scripts/agent_evidence_research_v190.py`: market, econ_and_opt, policy_audit, history | Prefer verified cached receipts; preserve source bindings and as-of history; separately authorize recomputation. |
| Gemini | `supabase/functions/agent-gemini-v1805/index.ts` delegates to createGeminiProxy in proxy.mjs; groupedSchema/diagnoseGrouped; audit.mjs archiveText/auditReplay | Characterize existing gateway first; adapter, no mandatory replacement; current raw archive filter/retention is not general AOS privacy approval. |
| Private telemetry and automatic guard | `scripts/agent_research_telemetry_v1861.py`: main, health payload; `scripts/agent_evidence_autonomous_guard_v1910.py`: guard_mode, slot, claim_slot | Reuse guard concepts; not an AOS queue; no existing claim replay or shared writes. |
| SQL isolation | `sql/agent_research_detail_v1918.sql`: existing telemetry detail, agent_auto_slot_claim_v1910 owner-read and service select/insert grants | No migration or new grants. Future AOS state needs isolated role/owner and retention design. |
| Existing automatic research | `.github/workflows/private-agent-shadow-research.yml`: NAV workflow_run, Sunday fallback, manual dispatch | Preserve triggers. AOS scheduler only later, avoid duplicate events and spending. |
| ECON | `scripts/econometrics_trial_registry_v1713.py`: frozen cohort, audit_forward; [contract](../ECON_PROSPECTIVE_REGISTRY_V1713.md) | Reuse frozen protocol/governance; no tuning or backdating; data complete not inferential eligibility. |
| MC / OPT | Existing workflow entries in [architecture index](ARCHITECTURE.md) | Bind existing receipt/source/sample, compare candidates only, no new engine. |
| PERF / ATTR / RISK / RCTL / ALOC / AUDT / MKT / PORT / HOLD / MON / LEDG | Existing canonical entries in [architecture index](ARCHITECTURE.md) | Read-only typed adapters; exact producer/consumer review before implementing each. No implicit fresh calculation. |
| Verification | `scripts/agent_release_gate_v200_rc2.py`, `tests/test_agent_architecture_baseline.py`, `.github/workflows/agent-reliability.yml`, `.github/workflows/validation-gate.yml.yml` | Reuse DEV validation and module-specific tests; do not treat synthetic or CI pass as deployment. |

Baseline recursive tree: 1,178 entries, not truncated, no AOS path token. Open PR #11 concerns currency risk attribution and risk-budget rebalancing; do not touch. PR #265 merged at baseline. AGENT and DEV release records observed; AGENT run 49093301291 completed success at historical target 4db99d12284cf84bd45d75420140fc4e35420e0b; runs 49091199822 and 49000627189 completed success at other historical commits. These metadata observations are not fresh production readback or verification of Cron, live duplicate trigger or financial maturity. [Conditional decision](../AGENT_V200_CONDITIONAL_RELEASE.md) remains authoritative for that release. Source identity: [DB contract](../db-source-identity-v134.md); private publication: [PUB contract](../PRIVATE_REPORT_PUBLISH_V135.md).

## External design references (no imported source or dependencies)

- [Matt Pocock skills](https://github.com/mattpocock/skills), [Superpowers](https://github.com/obra/superpowers), [ECC](https://github.com/affaan-m/ECC): README/metadata reviewed at foundation; MIT metadata observed. Existing DEV already adapts requirements, TDD, review, memory and security practices. No install or duplicate harness.
- [Dynamic Workflow Agents](https://github.com/FareedKhan-dev/dynamic-workflow-agents): README describes lead-written phased plans, parallel Python runtime, budgets and replay; Qwen replay/prose audit pending per README. License metadata not established; no code reuse. Planted-bug benchmark is not finance validation.
- [Agentic Warehouse Analyst](https://github.com/FareedKhan-dev/agentic-warehouse-analyst): README/metadata (MIT) describes held-out TPC-DS tasks, cost guard, independent routes and abstention; reported false-success missed its target. Results are not transferable to portfolio research. No generated SQL execution in AOS.
- Further review before relevant phases: Anthropic Building Effective Agents / Dynamic Workflows, Berkeley Function Calling Leaderboard, Artificial Analysis, Vals AI Finance Agent Benchmark, MCP and A2A. External implementation source, methodology, licensing and applicability must be verified before any adoption; this initial reference screen is incomplete and does not certify results. No P2P, MCP server, A2A interoperability, agent framework, cloud worker, local model, fine-tuning or RL now.

## Ordered PR plan

Numbers below are roadmap ordinals, not GitHub PR numbers. Every subsequent PR requires owner authorization, fresh main/skills inspection, exact scope, implementation tests (RED where applicable), actual diff review, CI, public-safe handoff, separate merge authorization and relevant deployment/rollback gates. Each row depends on previous accepted prerequisites; reconsider splits only with evidence and owner review.

| PR | AOS | Scope and gate |
| --- | --- | --- |
| 01 | 0.0.0 | **Architecture Foundation** — Inventory, ADR, compatibility, roadmap and handoff; docs-only path review + Validation Gate. |
| 02 | 0.1.0 | **Unified LLM Provider Contract** — Typed provider-neutral requests/responses, identity/version, structured outputs, usage/cost/latency/errors; synthetic schema and negative cases. |
| 03 | 0.1.1 | **Gemini Provider Adapter** — Reuse gateway with existing AGENT compatibility; mock/characterization tests, no replacement. |
| 04 | 0.1.2 | **OpenAI and Anthropic Adapters** — Normalize structured outputs/tool calls; isolate credentials; mocks and contract tests. |
| 05 | 0.1.3 | **Provider Benchmark and Governance** — Frozen development/held-out fixtures, allowlists and budgets; paid evaluation separately approved; no auto promotion. |
| 06 | 0.2.0 | **Quant Tool Registry** — Typed capabilities, scope, args, source/version identity; reject unapproved tools; read-only default. |
| 07 | 0.2.1 | **Quantitative Tool Adapters** — Reuse Python/Node engines; validate units, dates, samples, currencies and receipts; cache vs recompute. |
| 08 | 0.2.2 | **Safe Function Calling** — Validate provider-neutral arguments and outputs; adversarial/unauthorized cases; offline only until safety gates. |
| 09 | 0.3.0 | **Dynamic Plan Schema** — Restricted JSON DAG, dependencies, evidence requirements, completion conditions; no executable generated code. |
| 10 | 0.3.1 | **Plan Validator and Safety Budget** — Reject cycles, unapproved calls and missing authority; enforce max steps, cost and compute; fail closed. |
| 11 | 0.3.2 | **Python DAG Workflow Executor** — Deterministic dependencies, bounded parallelism, cancellation/timeouts, typed aggregation; synthetic or authorized read-only tools. |
| 12 | 0.3.3 | **Answer Ledger and Durable Runtime** — Private state, checkpoints, atomic claims, idempotency, resume, cache identity, response archival/replay and retention budgets; fault tests; separate storage approval. |
| 13 | 0.3.4 | **Adaptive Replanning** — Bounded revisions, cumulative budgets, repeated-failure/loop detection, deterministic termination, evidence abstention. |
| 14 | 0.4.0 | **Financial Agent Benchmark** — Independent answers, numerical/statistical, missing-data/refusal and injection/authorization tests; freeze held-out families. |
| 15 | 0.4.1 | **Workflow and Model Ablation** — RULE vs AGENT 2.0.0 vs single inference vs fixed tools vs dynamic vs dynamic+review; matched inputs/budgets, repeat trials and uncertainty. |
| 16 | 0.4.2 | **Cost-Quality Frontier** — Cost/success, completion, false-success, grounding, tool accuracy, abstention, safety, P50/P95; no automatic selection promotion. |
| 17 | 0.5.0 | **Single Financial Research Agent** — Integrate provider, registry, planner, validator, executor, ledger, replanning and evidence; research only. |
| 18 | 1.0.0 | **Single Agent Research Release** — UI/traces/cost, E2E, security, fault injection, rollback rehearsal, owner-approved release; stop and evaluate. |
| 19 | 2.0.0 | **CIO Agent** — Investment/allocation research, optimizer candidate interpretation, proposals only. |
| 20 | 2.1.0 | **CRO Agent** — Independent risk, stress/downside/concentration; challenge CIO. |
| 21 | 2.2.0 | **Research and Audit Agent** — Evidence integrity, statistical validity, limitations, alternatives, reproducibility. |
| 22 | 2.3.0 | **Multi-Agent Orchestrator** — Lead/worker/reviewer/skeptic, typed messages, separated contexts, delegation, conflict handling, veto, shared budgets. |
| 23 | 2.4.0 | **Multi-Agent Evaluation and Release** — Single/dual/multi-agent comparison, review ablation, correlated error, incremental cost/benefit, controlled release. |
| 24 | 3.0.0 | **Persistent Research Memory** — Episodic/semantic/procedural/failure memory and owner-approved goals; private storage approval. |
| 25 | 3.1.0 | **Semantic Retrieval and RAG** — Evidence-linked retrieval, metadata/version filters; vectors only if justified. |
| 26 | 3.2.0 | **Memory Governance** — Provenance, validity/expiry, contradictions/corrections, owner isolation, retention and poisoning defenses. |
| 27 | 3.3.0 | **Research Experience Feedback** — Link mature outcomes to decisions; prospective evidence, recurring errors, proposed procedural improvements; no self-modification. |
| 28 | 4.0.0 | **Financial Event Detection** — Governed NAV/drawdown/volatility/correlation/concentration/policy/data-quality/model-degradation events. |
| 29 | 4.1.0 | **Proactive Research Scheduler** — Event-driven queue, priority, cooldown, dedupe, budgets; preserve AGENT boundaries; no automatic paid research. |
| 30 | 4.2.0 | **Persistent Monitoring and Follow-up** — Long-running objectives, scheduled evidence, continuation, hypothesis follow-up, expiry/cancel. |
| 31 | 4.3.0 | **Agent Inbox and Research Dashboard** — Reports, task inbox/history, pending issues, progress/budget, pause/cancel and human review. |
| 32 | 5.0.0 | **Autonomous Hypothesis Generation** — Falsifiable hypotheses, unexplained evidence, alternative explanations, registered intent. |
| 33 | 5.1.0 | **Governed Experiment Designer** — Null/alternative, control, frozen protocol, sample/horizon, preregistration; reuse ECON. |
| 34 | 5.2.0 | **Autonomous OOS Research** — Walk-forward/prospective, PIT, costs/turnover, multiplicity; reuse DSR/PBO/RC/SPA; retain failures. |
| 35 | 5.3.0 | **Research Lifecycle and Final Acceptance** — Effectiveness, degradation, comparison, failures, governed improvement, human-approved promotion, architecture/security acceptance. |

Implementation grouping note: roadmap ordinals 08–10 (AOS 0.2.2, 0.3.0, 0.3.1) may be reviewed together as one offline safe-call and planning milestone; separate version scopes and acceptance checks remain. Ordinals are not a count of actual PRs. Later executor, persistence and live/release gates remain separate.

Implementation grouping note: roadmap ordinals 11–13 may share one synthetic runtime PR. Local disposable ledger is not the separate production persistence approval; live and release gates remain separate.

Implementation grouping note: roadmap ordinals 14–16 may share an offline benchmark PR. Actual model/architecture execution, blind evaluation and production claims remain separate from synthetic scoring.

## Candidate tools and evaluation

Proposed (not existing APIs): get_portfolio_snapshot, analyze_performance, attribute_returns, estimate_risk, inspect_econometric_models, simulate_scenarios, compare_allocations, check_policy, audit_evidence, get_market_context, get_research_history, check_statistical_eligibility. Register only after exact source, owner/permissions, parameter and output validation, version, time/sample/currency/units, missingness, cache freshness and cost contracts. No arbitrary SQL or shell.

Freeze evaluation before testing: matched inputs and resource budgets, held-out task families, independent reference answers, repeated trials and uncertainty; preserve failures and unfavorable cases. Measure numerical accuracy, grounding, statistical reasoning, tool/argument accuracy, task completion, false-success, abstention, unauthorized attempts, policy compliance, reproducibility, usage (including reasoning where available), cost per successful task and P50/P95 latency. No automatic promotion. CI, replay, live evaluation, production and financial maturity remain distinct. Single-agent release is a stop/evaluate gate; collaborative agents require measured incremental value.

## Foundation acceptance and limitations

- Required: candidate Validation Gate, existing DEV governance checker and unit tests, architecture inventory check, exact diff/changed-path inspection, reviewed ADR/roadmap/handoff. The existing gate runs `python scripts/dev_governance_v109.py`, its unittest discovery, `python scripts/dev_architecture_v110.py --check` and its unittest discovery. Full inventory command `python scripts/dev_architecture_v110.py` remains a checkout review item.
- No behavior change; characterization/RED, live provider, integration, production, database, deployment and financial maturity tests not applicable to this document change. Do not trigger operational workflows. No frontend source/runtime changes.
- Local checkout unavailable (GitHub DNS failure); repository scripts not executed locally. Static tree and selected source/contract/workflow inspection via connector, not exhaustive dependency or security audit. External source and methodological review remains incomplete; defer reuse. Candidate CI and owner approval pending. Self-review only; independent review recommended.
- No deployment, migration, credentials, paid API, scheduler, tag or financial data change. Revert documentation commit via PR if rejected.

See the [1.x integration roadmap](AOS_INTEGRATION_ROADMAP_V1X.md) for the owner-directed prerequisite milestones before Multi-Agent. Preserve the original roadmap ordinals and V100 release requirements.
