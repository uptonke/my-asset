# ADR 0002 — AOS architecture foundation

Date: 2026-12-13. Status: Proposed; owner review and candidate CI pending.
Inspected main: 11f25e90b8bb806514d4c784569363d7ab05a423 (PR #265). No supersession of ADR 0001.

## Context and decision

Introduce Agent Orchestration System (AOS), separate from the released AGENT 2.0.0 conditional research-only lane. AOS 0.0.0 is documentation only; it grants no operational capability or permissions. Reserve the prospective Python package namespace `aos`, prospective frontend namespace `aos`, and version-prefixed AOS contracts. The complete recursive Git tree returned 1,178 entries, not truncated; no path segment/token matched AOS case-insensitively. This is a static path observation, not a guarantee against symbol, dependency, runtime or database conflicts; recheck each namespace at implementation.

Prefer native incremental Python/JS adapters and explicit contracts to a framework or AGENT rewrite. Existing engines remain authoritative for calculation, financial semantics, data access and policy. AOS selects and orchestrates approved read-only tools; LLM output is untrusted proposal text/structured data, never executable code or a source of financial numbers. The deterministic validator and policy gate—not model instructions—authorize each step.

```mermaid
flowchart TD
  I[Research intake] --> P[Lead planner]
  P --> V[Deterministic plan validator]
  V --> B[Budget and authorization controller]
  B --> D[Bounded Python DAG executor]
  D --> T[Typed quant tool registry]
  T --> E[Existing engines and verified receipts]
  E --> Q[Evidence verification]
  Q --> R[Optional reviewer / skeptic]
  R --> G[Deterministic policy gate]
  G --> L[Private research ledger]
  L --> H[Research report / human review]
```

Proposed provider seam: typed request/response, model/version, output schema, tool calls, usage availability, latency, cost and error status. Gemini first; OpenAI and Anthropic behind separately approved adapters; local providers deferred. The planner emits a restricted versioned JSON DAG; no arbitrary generated Python, SQL, shell or network commands. The validator rejects unknown tools, cycles, invalid arguments, unauthorized data, excessive steps and budgets. Execution rechecks permissions, budget and source freshness at the call boundary. Replanning consumes the same cumulative budget; failure loops terminate. Missing or contradictory evidence causes abstention, not invented values. Review agents may challenge but cannot override deterministic vetoes.

Private durable state is a future separate approval boundary: owner isolation, atomic claims, idempotency, checkpoint/resume, immutable provenance, bounded retention and cost; no financial ledger mutation. Cache identity includes tool/contract version, normalized inputs, owner, source identity, as-of/availability date and authorization scope. Replay never silently invokes a provider. No private payload in public Git, logs, CI artifacts or handoff.

## Compatibility and evidence boundaries

- Preserve AGENT release tags, existing gateway API, source/receipt semantics, SQL permissions, schedule, UI and existing separately authorized operations. The AGENT conditional exception is not an AOS exception; Cron fallback remains unverified and statistical maturity insufficient.
- Do not duplicate ECON, MC, OPT, PERF, ATTR, RISK, RCTL, AUDT, MKT, PORT, HOLD, ALOC, MON or LEDG; see [inventory and roadmap](../development/AOS_ROADMAP.md).
- Use the existing source identity and private publication contracts; preserve PIT, units, currency, sample, cash flows, cost and turnover. No backdating, promotion, autonomous policy/trade action, provider spending, new ledger write grants or deployment without separate authorization. Service credentials never enter prompts.
- Distinguish synthetic tests, offline replay, live provider evaluation, integration/production acceptance and financial statistical maturity. Freeze held-out task families and baseline/resource comparisons before evaluation. Additional agents require measured improvement over simpler baselines, not a presumed benefit.

## Alternatives and risks

No change: lowest operational risk but cannot test dynamic planning. Extending AGENT in place: potentially fewer adapters, but couples experimental runtime to a conditional release and its permissions. Full external framework: quick prototype, but larger dependency, data/credential exposure, cost and debugging surface. Adopt neither now. An isolated native design costs contract and integration work, and can duplicate scheduling or research semantics if inventory is ignored; require characterization and reuse review per PR. Model errors can be correlated even across providers; agreement is not independent proof. Treat false-success, budget exhaustion, stale evidence, crash recovery, prompt injection and tenant isolation as explicit test families.

## Verification and reversal

Required candidate gate: existing Validation Gate, exact changed-path/diff review, handoff structure and roadmap/ADR consistency, no runtime/SQL/workflow changes. Existing inventory and DEV governance commands must run on a real checkout; connector tree inspection alone is not equivalent. No runtime, integration, live provider, statistical or production acceptance applies to this docs-only PR. No deploy/migration/bundle rebuild. Revert the documentation commit through a reviewed PR; no data or tag rollback. Owner authorization needed to merge and separately to start AOS 0.1.0. No future phase is approved by merging this ADR.
