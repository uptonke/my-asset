# AOS 0.2.0 — Quant Tool Registry

Base: a30e2b4b6f77e0eade12e05bad30136ba2627994. PR 270 merged; exact-head Validation Gate 49123988271 and Performance Attribution 49123988353 passed, including AOS governance/benchmark step.

## Scope

[Catalog](../../aos/quant_tool_catalog_v020.json) and [registry](../../aos/quant_tool_registry.py) describe 12 proposed capabilities (10 existing evidence-read seams and 2 unbound candidates), not executable functions. Canonical metric owner, unit, version, basis, quality and family are copied from the existing AGENT METRICS/SOURCE_CONTRACTS only as a reviewed static projection; CI checks parity against those exports. This is not a replacement metric registry or a claim of complete module coverage. ECON coverage/model counts are delegated by build_inputs to econ_and_opt, while common alpha is emitted by build_inputs itself. The catalog names observed source entry points and reviewed commit, not a callable dispatch path. No dynamic imports, arbitrary SQL/shell, engine calls, DB reads, API spending or new permissions. No live transport. Existing AGENT/ECON/MC/OPT/PERF rules remain authoritative.

| Proposed capability | Scope |
| --- | --- |
| get_portfolio_snapshot | PORT/HOLD — PROPOSED_RECEIPT_READ; 4 source-bound metric definitions |
| analyze_performance | PERF — PROPOSED_RECEIPT_READ; 5 source-bound metric definitions |
| attribute_returns | ATTR — PROPOSED_RECEIPT_READ; 6 source-bound metric definitions |
| estimate_risk | RISK/RCTL — PROPOSED_RECEIPT_READ; 10 source-bound metric definitions |
| inspect_econometric_models | ECON — PROPOSED_RECEIPT_READ; 6 source-bound metric definitions |
| compare_allocations | OPT — PROPOSED_RECEIPT_READ; 4 source-bound metric definitions |
| check_policy | MON/ALOC — PROPOSED_RECEIPT_READ; 4 source-bound metric definitions |
| audit_evidence | AUDT — PROPOSED_RECEIPT_READ; 3 source-bound metric definitions |
| get_market_context | MKT — PROPOSED_RECEIPT_READ; 3 source-bound metric definitions |
| get_research_history | AGENT — PROPOSED_RECEIPT_READ; 5 source-bound metric definitions |
| simulate_scenarios | MC — UNBOUND; 0 source-bound metric definitions |
| check_statistical_eligibility | ECON — UNBOUND; 0 source-bound metric definitions |

Ledger interval, other holdings look-through, policy/rebalance engines and additional metrics are not exposed by this initial catalog; no implied full coverage. MC simulate and ECON statistical eligibility are observed candidate seams but explicitly unbound, unavailable for proposal generation. No parameter or output contract for these two is invented.

## Interface and trust

- `catalog()` returns detached metadata; all live, execution, ledger-write and promotion flags false.
- `offline_definitions(approved_names=())` defaults to no tools; exact named offline approval only, rejects duplicates/unregistered/unbound names. V010-compatible strict object schema for proposed read-only tool, no path, SQL, arbitrary expression or owner override. This is not provider permission and must not be sent to any real model until separately authorized.
- `validate_proposal(..., now=...)` uses V010 tool-call validation plus exact version, nonempty distinct registered metric IDs, canonical calendar date and UTC decision time not beyond caller-supplied now, anchor day not after decision UTC day. UTC chosen for conservative initial proposal ordering, not a replacement for existing Taipei NAV capture or PIT logic. Requires a SHA-256-shaped future source manifest identifier; not an existing per-metric digest, actual manifest, proof of ownership or source validity. No claim of same hash across disparate metric families. Result is PROPOSAL_VALIDATED_OFFLINE, not evidence.
- AOS 0.2.1 must implement trusted source retrieval, exact source/version/receipt binding, units, currency, sample/horizon, sign convention, as-of availability, staleness, missingness, cache vs recompute, owner scoping and producer eligibility; reuse existing buildEvidencePreview validation, not just hash-shaped assertions. Current catalog metadata preserves source distinctions (TWD vs pp, loss vs return, descriptive vs inference and source-match-only vs numerical replay). AOS 0.2.2 adds safe execution/argument/output boundary, only offline until all applicable gates.

## Acceptance

Node parity checks the actual canonical JS registry exports and observed source entry names; Python synthetic tests check default denial, explicit allowlist, unbound/unregistered tools, strict schema, date, digest, metric selection, detachment and no permission. Add offline Validation Gate step; retain all previous tests, no trigger/permission/publish change. No new financial calculations or statistical claims. Local full checkout/inventory not rerun; prior inventory and current recursive Git tree reviewed, no historical RED run for new module. Exact candidate CI and independent review pending. No live integration or production acceptance claimed. Revert isolated changes through reviewed PR; no deployment, SQL, frontend, secrets or data rollback.
