# Architecture decision records

An ADR records a consequential decision and its rationale, not a release certificate. Add an incrementing record; keep prior records intact and mark supersession explicitly in the new record. Record owner approval only when evidenced; proposed decisions must remain proposed. No private financial inputs, credentials or raw private logs.

## Template

- Title / date / status: Proposed, Accepted, Rejected or Superseded
- Context and affected modules / reference commit
- Decision and alternatives (including no change)
- Constraints, costs and downside risks
- Verification evidence and outstanding gaps
- Rollback or reversal; owner authorization if applicable
- Supersedes / superseded by (if applicable)

## Index

- [ADR 0001: Repository development foundation](0001-development-foundation.md)
- [ADR 0002: AOS architecture foundation (Proposed)](0002-aos-architecture-foundation.md)

- [ADR 0003 — Isolated synthetic workflow state](0003-aos-synthetic-workflow-state.md) (proposed)

- [ADR 0004 — Separate public live-provider probe from financial data](0004-aos-public-provider-probe.md) (proposed)

- [ADR 0005 — Gemini-first isolated planner gateway](0005-aos-gemini-first-gateway.md) (proposed)

- [ADR 0006 — AOS signed one-shot permit and restricted database executor](0006-aos-signed-permit-and-executor.md) (proposed)

- [ADR 0007 — Statistical integrity as a diagnostic boundary](0007-statistical-integrity.md) (proposed)

- [ADR 0008 — Standalone synthetic headquarters](0008-hq-presentation.md) (proposed)

- [ADR 0009 — Scheduled price snapshot and browser display](0009-price-background-sync.md) (proposed)

- [ADR 0010 — PERF recovery and disabled admission](0010-perf-recovery-disabled-admission.md) (proposed)

- [ADR 0011 — 分頁內的總部模擬決策](0011-hq-local-decisions.md) (proposed)

- [ADR 0012 — PERF strict publication fence and terminal recovery](0012-perf-strict-publication-fence.md) (proposed)

- [ADR 0013 — Reversible Research OS shell](0013-research-os-shell.md) (proposed)

- [ADR 0014 — Daily risk input availability](0014-mc-daily-timing.md) (proposed)

- [ADR 0015 — Daily training coverage policy and span-stratified evaluation](0015-mc-daily-coverage-policy.md) (proposed)

- [ADR 0016 — AOS incremental Skill-first boundaries and versioned Skill Receipt contract](0016-aos-skill-first-boundaries.md) (proposed)

- [ADR 0017 — DEV 1.1.0 partitioned handoff archive](0017-dev-partitioned-handoff-archive.md) (proposed)

- [ADR 0018 — AGENT forecast.v1 / forecast.attribution.v1 to STAT calibration.v1 handoff boundary](0018-agent-forecast-calibration-handoff.md) (accepted)

- [ADR 0019 — Lift offline STAT feature-expansion pause](0019-lift-stat-expansion-pause.md) (accepted)

- [ADR 0020 — Local owner grants for HQ](0020-hq-local-owner-grants.md) (proposed)

- [ADR 0021 — Owner-scoped Portfolio Terminal reads](0021-aos-terminal-read.md) (proposed)

- [ADR 0022 — Three-role local holdings analysis](0022-aos-holdings-analysis.md) (proposed)

- [ADR 0023 — Offline AOS task and review contract for HQ](0023-aos-hq-task-contract.md) (proposed)

- [ADR 0024 — Manual Gemini Lite public planner](0024-aos-gemini-lite.md) (proposed)

- [ADR 0025 — Local research team status for HQ](0025-aos-dept-status.md) (proposed)

- [ADR 0026 — Owner-triggered Lite check in Portfolio Terminal](0026-aos-lite-terminal.md) (proposed)

- [ADR 0027 — Latest local research item in HQ](0027-aos-owner-inbox.md) (proposed)

- [ADR 0028 — Opt-in quant research status in HQ](0028-aos-quant-status.md) (proposed)

- [ADR 0029 — Local macro briefing projection](0029-aos-macro-brief.md) (proposed)

- [ADR 0030 — Owner-only cloud briefing delivery](0030-aos-morning-cloud.md) (superseded by 0031)

- [ADR 0031 — Muse summary-only delivery](0031-muse-summary.md) (proposed)

- [ADR 0032 — Owner-only Taiwan close attribution](0032-aos-close-research.md) (proposed)

- [ADR 0033 — Explicit HQ Taiwan close action](0033-hq-close-panel.md) (proposed)

- [ADR 0034 — Connect morning summaries from either entry](0034-hq-morning-connection.md) (proposed)

- [ADR 0035 — Personal Taiwan close research report](0035-personal-daily.md) (proposed)

- [ADR 0036 — Opt-in local daily monitor](0036-local-daily-monitor.md) (proposed)

- [ADR 0037 — Opt-in cloud daily research](0037-aos-cloud-daily.md) (proposed)

- [ADR 0038 — Owner-requested cloud research queue](0038-aos-cloud-tasks.md) (proposed)

- [ADR 0039 — Owner review of delivered cloud research](0039-aos-cloud-review.md) (proposed)

- [ADR 0040 — Cloud TWSE public close status projection for HQ](0040-aos-tw-close-status.md) (proposed)

- [ADR 0041 — R-2 owner-only synthetic Gemini debate](0041-aos-gemini-debate.md) (proposed)

- [ADR 0042 — R-4 owner-confirmed public evidence in HQ](0042-aos-public-debate.md) (proposed)

- [ADR 0043 — All-day public market evidence](0043-aos-all-day-market.md) (proposed)

- [ADR 0044 — R-6.2 owner-confirmed cross-examination](0044-aos-panel.md) (proposed)

- [ADR 0045 — Panel thinking and confirmed quote](0045-aos-panel-depth.md) (proposed)

- [ADR 0047 — Public evidence tasks and registered close checks](0047-aos-evidence-tasks.md) (proposed)

- [ADR 0048 — US and cross-market panels](0048-aos-us-markets.md) (proposed)

- [ADR 0052 — Round-specific panel limits and explicit continuation](0052-aos-panel-resume.md) (proposed)

- [ADR 0053 — Historical evidence and prospective sector checks](0053-panel-forecasts.md) (proposed)

- [ADR 0054 — Research performance and settlement inbox](0054-research-performance.md) (proposed)

- [ADR 0055 — Daily debates, shared budget and owner replay](0055-daily-debates.md) (proposed)

- [ADR 0056 — Owner visibility for automatic debates](0056-debate-status.md) (proposed)

- [ADR 0057 — Retrospective Taiwan market sensitivity](0057-tw-history.md) (proposed)

- [ADR 0058 — Dated market context for panel debates](0058-panel-freshness.md) (proposed)
