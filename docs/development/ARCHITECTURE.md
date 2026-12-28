# Architecture and module entry points

Baseline inventory: main commit 895f209bf09972067c9824a3adca005fccb717b5, inspected 2026-12-13. This is a curated navigation index, not an exhaustive dependency graph or production deployment attestation. Versions below identify reviewed code/document milestones, not live installed versions.

## Runtime map

Browser entry and display: [index.html](../../index.html) -> [canonical source](../../assets/js/src/app.bundle.source.js) -> [served bundle](../../assets/js/app.bundle.js). Separate ES modules also supply research/diagnostic UI. The [split manifest](../../split-manifest.json) identifies the canonical source and marks old fragments non-authoritative.

Operational pipelines run through explicit workflows, deterministic Python/Node engines and reviewed Supabase contracts. Browser and Edge access use their existing auth/owner boundaries. Private report publication/readback and research execution are separate from public artifacts.

| Area | Code / workflow entry | Contract or acceptance reference |
| --- | --- | --- |
| PORT / HOLD / MON / LEDG | [Daily update](../../.github/workflows/daily_update.yml), [main.py](../../main.py), [stock metadata workflow](../../.github/workflows/update_stock_meta.yml.yml), [canonical metadata script](../../scripts/update_stock_meta.py) | [NAV capture](../NAV_VERIFIED_CAPTURE_V241.md), [holding quality](../HOLDINGS_QUALITY_ISSUER_V385.md) |
| PERF / ATTR | [Attribution builder](../../scripts/build_performance_attribution.py), [private report workflow](../../.github/workflows/update-private-performance-attribution.yml) | [attribution](../PERFORMANCE_ATTRIBUTION.md), [NAV change](../PERF_NAV_CHANGE_V47.md), [validation](../../.github/workflows/validate-performance-attribution.yml) |
| RISK / RCTL / ALOC | [daily MC reference](../../scripts/build_daily_quant_monte_carlo_reference.py), [CRO bound risk](../../scripts/cro_bound_risk_v183.mjs) | [risk dashboard](../RISK_DASHBOARD_DEEP_INTEGRATION.md), [policy](../POLICY_CONSOLE_V47.md), [quant validation](../../.github/workflows/validate-quant-risk.yml) |
| MKT | [market compass](../../scripts/update_market_compass.py), [macro workflow](../../.github/workflows/weekly_macro_update.yml.yml) | [daily update](../../.github/workflows/daily_update.yml) |
| ECON | [econometrics workflow](../../.github/workflows/update-financial-econometrics.yml), [trial registry](../../scripts/econometrics_trial_registry_v1713.py), [research dashboard](../../scripts/econometrics_research_dashboard_v1711.py) | [registry 1.7.13](../ECON_PROSPECTIVE_REGISTRY_V1713.md), [dashboard 1.7.11](../ECON_RESEARCH_DASHBOARD_V1711.md), [governance workflow](../../.github/workflows/econ-research-governance-v174.yml) |
| MC / OPT | [MC workflow](../../.github/workflows/update-monte-carlo-research.yml), [optimizer workflow](../../.github/workflows/update-mc-optimizer-research.yml) | [MC research](../MONTE_CARLO_RESEARCH_V2.md), [optimizer research](../MC_OPTIMIZER_RESEARCH_V205.md), [MC acceptance](../../.github/workflows/monte-carlo-acceptance.yml) |
| AGENT | [evidence registry](../../assets/js/agent-evidence-v190.mjs), [research engine](../../scripts/agent_evidence_research_v190.py), [Gemini Edge entry](../../supabase/functions/agent-gemini-v1805/index.ts), [release evaluator](../../scripts/agent_release_gate_v200_rc2.py) | [release 2.0.0](../AGENT_V200_CONDITIONAL_RELEASE.md), [release gate](../AGENT_V2_RELEASE_GATE.md), [reliability CI](../../.github/workflows/agent-reliability.yml) |
| AUDT / PUB | [source audit](../../.github/workflows/mc-optimizer-cro-source-audit.yml), [readback workflow](../../.github/workflows/verify-private-report-readback-v137.yml) | [AUDT](../AUDT_V49.md), [private publishing](../PRIVATE_REPORT_PUBLISH_V135.md) |
| DB | [database migrations](../../sql/), [shared-source acceptance](../../.github/workflows/db-shared-private-source-acceptance.yml) | [identity](../db-source-identity-v134.md), [egress budget](../db-egress-budget-v135.md), [retention](../db-retention-source-v145-v146.md) |
| PRICE | [price sync](../../supabase/functions/price-sync-v100/index.ts), [demand endpoint](../../supabase/functions/price-demand-v113/index.ts) | [owner overlay](../price-live-overlay-v105.md), [demand 1.1.3](../price-demand-only-v113.md) |
| OPS / DEV | [integrity checker](../../scripts/validate_repo_integrity.py), [architecture audit](../../scripts/audit_repo_architecture.py), [build script](../../scripts/build_frontend_bundle.py) | [OPS routing](../OPS_WORKFLOW_ROUTING_V108.md), [DEV roadmap](DEV_V101_V102.md), [release checklist](DEV_V100_RELEASE.md) |

## Tests and maintenance

Use the [Validation Gate](../../.github/workflows/validation-gate.yml.yml), [UI Acceptance](../../.github/workflows/ui-acceptance.yml) and module-specific CI to choose tests. Do not invoke operational workflows just to demonstrate code correctness. Some dispatch paths publish/commit data or require secrets. [Generated architecture audit](../../data/repo_architecture/repo_architecture_audit_summary.md) was refreshed on 2026-12-13 by run 49118740283; it is a snapshot, not a live inventory. Use the [DEV static inventory](../../scripts/dev_architecture_v110.py) for current tracked-file observations. [Technical debt map](../TECHNICAL_DEBT_MAP.md) is historical context.

The root [update_stock_meta.py](../../update_stock_meta.py) differs from the script used by the stock metadata workflow; do not delete either until all callers are inventoried. Frontend source/runtime duplication is intentional. Existing public [backup pipeline](../../.github/workflows/weekly_backup.yml.yml) remains a separate approved policy; no changes authorized by this index.

## Proposed AOS workstream

[AOS 0.0.0 architecture foundation](../adr/0002-aos-architecture-foundation.md) and [dependency-ordered roadmap](AOS_ROADMAP.md) describe a separate research-only orchestration layer. No runtime entry point, operational permission or deployment is introduced. Existing AGENT and quantitative module entries remain authoritative.

[AOS 0.1.0 provider contract](AOS_PROVIDER_V010.md) defines the isolated offline Python seam; no production callers or live provider adapters are introduced.

[AOS 0.1.1 Gemini replay adapter](AOS_GEMINI_V011.md) normalizes captured restricted gateway receipts offline; the existing gateway remains unchanged.

[AOS 0.1.2 OpenAI and Anthropic adapters](AOS_EXTERNAL_V012.md) map documented wire shapes and captured responses offline; no new transport or production permissions.

[AOS 0.1.3 provider governance and benchmark](AOS_PROVIDER_GOVERNANCE_V013.md) adds offline budget simulation and frozen public synthetic scoring; no live authorization or provider ranking.

[AOS 0.2.0 quant tool registry](AOS_QUANT_REGISTRY_V020.md) describes offline read-only proposals and canonical evidence metadata; no executable tools.

[AOS 0.2.1 quantitative tool adapters](AOS_QUANT_ADAPTERS_V021.md) replay synthetic manifest-bound evidence through canonical AGENT validation; no live retrieval or recomputation.

[AOS 0.2.2–0.3.1 safe calling and plan admission](AOS_SAFE_PLANNING_V031.md) adds fixed synthetic dispatch, restricted DAG plans and offline budget validation; no DAG execution or live permissions.

[AOS 0.3.2–0.3.4 synthetic workflow runtime](AOS_RUNTIME_V034.md) adds bounded local DAG replay, disposable SQLite checkpoints and controlled alternative plans; no live authority.

[AOS 0.4.0–0.4.2 financial benchmark](AOS_FINANCIAL_BENCHMARK_V042.md) defines public synthetic reference tasks, matched scoring and cost coverage; no real architecture ranking.

[AOS 0.5.0 single synthetic research agent](AOS_SINGLE_AGENT_V050.md) integrates captured planner, validated DAG and evidence-bound report; no live model or production storage.

[AOS 1.0.0 offline preview](AOS_V100_RELEASE.md#published-preview-checkpoint--2026-12-14) published as aos-v1.0.0 after seven gates and exact-target owner approval; fixed local report and isolated rollback rehearsal only. No production deployment or automatic release.

[AOS 1.1.0a public provider probe](AOS_PROVIDER_PROBE_V110A.md) adds a manually gated transport candidate for public synthetic planning; no live acceptance or production caller.

[AOS 1.1.0b Gemini planner gateway](AOS_GEMINI_PLANNER_V110B.md) proposes a separate owner-gated public one-shot endpoint and SQL approval/usage ledger; no deployment or paid acceptance.

[AOS 1.1.0b.1 PostgreSQL acceptance](AOS_GEMINI_POSTGRES_V110B1.md) adds disposable real-role and row-lock tests and strengthens the proposed install; no live deployment.

[AOS 1.1.0b.2 deployment preflight](AOS_GEMINI_DEPLOYMENT_V110B2.md) adds PostgreSQL 17 parity and a read-only post-install metadata gate. No deployment or paid call.

[AOS 1.1.0b.2 independent review reconciliation](AOS_GEMINI_INDEPENDENT_REVIEW_V110B2.md) records the exact reviewed target, all findings and conditional disabled-only eligibility; production acceptance and live use remain unadmitted.

[AOS V110B2 deployment checkpoint](AOS_GEMINI_DEPLOYMENT_CHECKPOINT_V110B2.md) records actual disabled-only SQL/Edge installation and catalog/source readback; runtime acceptance pending, live provider NO_GO.

[AOS V110B3 offline cost and disabled runtime diagnostic candidate](AOS_GEMINI_COST_RUNTIME_V110B3.md): canonical rate-card binding and conservative reservation, proposed owner-only no-op RPC acceptance; existing production gateway unchanged, no live authority.

[AOS V110B3–B4 combined candidate](AOS_GEMINI_PRESEND_BILLING_V110B4.md) adds server-side pre/post-claim admission and offline receipt/billing reconciliation; disabled diagnostics retained. No new live authority.

[AOS V110B5 audit remediation candidate](AOS_GEMINI_AUDIT_REMEDIATION_V110B5.md): signed review permit, restricted atomic claim, private evidence sidecar, billing anomaly checks and diagnostic-only default. No live authority.

[AOS V110B51 targeted audit remediation](AOS_GEMINI_AUDIT_REMEDIATION_V110B51.md): REST and bound packet compatibility, execution DB identity, restricted migration and billing evidence. No production authority.

[AOS V110B7 billing and operational hardening](AOS_GEMINI_HARDENING_V110B7.md): versioned offline billing evidence, conservative preflight and separate post-upgrade diagnostic candidate. Current deployment and financial research unchanged.

[AOS Cloudflare permit registry](../../cloudflare/aos-registry/registry.mjs) and [personal paid pilot policy](AOS_PERSONAL_PAID_ADMISSION_POLICY.md): disabled-by-default Durable Object permit registry and null-pinned personal pilot candidate; live admission remains closed.

[AOS Skill-first boundaries](../adr/0016-aos-skill-first-boundaries.md): opt-in [skill runtime](../../aos/skill_runtime.py) emitting verified `AOS_SKILL_RECEIPT_V1` sidecars over canonical orchestrator and public monitor paths without altering baseline tool scopes.

[AOS Gemini Lite](../adr/0024-aos-gemini-lite.md) and [Terminal Lite check](../adr/0026-aos-lite-terminal.md): separate owner-only public synthetic gateway ([aos-gemini-lite](../../supabase/functions/aos-gemini-lite/gateway.mjs)), CLI ([gemini_lite.py](../../aos/gemini_lite.py)) and browser client ([aos-lite.mjs](../../assets/js/aos-lite.mjs)); reuses server `GEMINI_API_KEY` with no execution, persistence or AGENT quota integration.

[AOS local owner grants & private research](../adr/0020-hq-local-owner-grants.md): local SQLite grant mailbox ([owner_grants.py](../../aos/owner_grants.py)), owner-authenticated Portfolio Terminal reader and holdings/risk report ([terminal_read.py](../../aos/terminal_read.py), [risk_alerts.py](../../aos/risk_alerts.py)), HQ department/inbox/quant projections ([aos-dept-status.mjs](../../assets/hq/aos-dept-status.mjs), [grants.mjs](../../assets/hq/grants.mjs), [quant.mjs](../../assets/hq/quant.mjs)), and offline HQ task contract ([hq_task_contract.py](../../aos/hq_task_contract.py), [aos-task-contract.mjs](../../assets/hq/aos-task-contract.mjs)). Private output remains local terminal only; `hq.html` keeps `connect-src 'none'`.

[AOS Muse morning summary](../adr/0031-muse-summary.md): isolated Edge handler ([muse-brief](../../supabase/functions/muse-brief/handler.mjs)), delivery client ([morning_delivery.mjs](../../aos/morning_delivery.mjs)), SQL schema ([aos_morning_brief_v1.sql](../../sql/aos_morning_brief_v1.sql)) and Terminal-to-HQ BroadcastChannel projection ([macro.mjs](../../assets/hq/macro.mjs)).

[AOS Taiwan close delivery & attribution](../adr/0032-aos-close-research.md): manual and gated scheduled workflows ([aos-tw-close.yml](../../.github/workflows/aos-tw-close.yml), [aos-tw-close-daily.yml](../../.github/workflows/aos-tw-close-daily.yml)), capture/delivery/research modules ([tw_close.py](../../aos/tw_close.py), [close_delivery.py](../../aos/close_delivery.py), [close_research.py](../../aos/close_research.py)) and SQL schemas ([aos_tw_close_v1.sql](../../sql/aos_tw_close_v1.sql), [aos_tw_close_read_v1.sql](../../sql/aos_tw_close_read_v1.sql)). Deployment and live activation require separate owner authorization.

## Proposed STAT workstream

[STAT 0.0.0](STAT_V000.md) and [ADR 0007](../adr/0007-statistical-integrity.md) record a scoped reuse inventory and a proposed offline diagnostic boundary. No new runtime entry point, metric authority, data store or operational permission. Existing module contracts remain authoritative.
