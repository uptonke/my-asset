# AOS 1.x integration roadmap

This extension is separate from the original 35 ordered milestones. Owner direction: prioritize real integration before multi-agent, not blanket authorization for paid calls, secrets, data egress, deployment or migrations. V100 release gate stays unchanged; see the published preview checkpoint below. No later version admitted by a passing mock test.

| Stage | Scope | Required acceptance |
| --- | --- | --- |
| 1.1.0a | Public single-provider probe transport candidate | Mock TLS and policy tests; explicit no real calls |
| 1.1.0b | Controlled live provider acceptance | Exact model/pricing/account limits, separate owner spend approval, independent review, actual response and billing readback, no private data |
| 1.2.0 | Verified financial data | Existing source identity and private report readback, real owner/role scope, PIT availability, units/samples, explicit data minimization and egress review |
| 1.3.0 | Private research persistence | Separate storage approval, authenticated RLS/role isolation, atomic claims/budgets, retention, backup/recovery, exact readback; no financial ledger write |
| 1.4.0 | Portfolio Terminal UI | Canonical source/runtime parity, owner-only route, browser verification, traces/cost/missingness, no secret/browser provider key |
| 1.5.0 | Real single-agent benchmark | Frozen independent blind task families, matched information and costs vs RULE and existing AGENT, all failures, measured uncertainty, no ranking promotion |
| 1.6.0 | Production research-only acceptance | Security/role audit, live E2E, failure and rollback, owner approval; explicit no execution or promotion |

Prefer one reviewed provider first; other providers only when justified by measured value and cost. Keep actual financial facts in deterministic engines wherever possible, expose only approved minimum derived evidence when necessary. No real model comparison until genuinely matched observations; no production or investment efficacy claims from fixture trials. Multi-Agent remains blocked until actual incremental value and new scope decision. No automatic tags or changes to existing AGENT/ECON/DB policies.

Gemini-first selection: use separate AOS public planner gateway and existing server secret mechanism; retain OpenAI/Anthropic offline adapters. Actual 1.1.0b acceptance remains pending disposable DB checks, independent review, deployment and bounded one-shot paid approval, receipt and billing readback.

V110B subgates: 1.1.0b.1 disposable PostgreSQL; 1.1.0b.2 separately authorized disabled SQL/Edge deploy; 1.1.0b.3 authorized single public Gemini smoke; 1.1.0b.4 usage/receipt and billing readback. Proposed V140 model management: owner-approved model/rate/version and budget UI with server-only key; no automatic fallback.

V110B2 independent review received and reconciled to exact target; see [findings and gate status](AOS_GEMINI_INDEPENDENT_REVIEW_V110B2.md). PG16/17 disposable acceptance PASS. Disabled deployment CONDITIONAL_GO only; current config and separate authorization required. H-01/M-02 block b.3, production acceptance incomplete, live/private data NO_GO.

V110B3 offline cost/runtime candidate: see [contract and evidence limitations](AOS_GEMINI_COST_RUNTIME_V110B3.md). No actual rate selected, no deployment or paid authorization; H-01/M-02 remain open until exact provider evidence and integrated pre-send enforcement are independently reviewed.

V110B3b–B4 implementation consolidated into [one candidate](AOS_GEMINI_PRESEND_BILLING_V110B4.md). CI, scoped review, disabled runtime deployment and acceptance, actual provider evidence, separately approved paid attempt and independent billing settlement remain sequential gates.

V110B5 [audit remediation](AOS_GEMINI_AUDIT_REMEDIATION_V110B5.md) supersedes proposed b3/b4 live entrypoint. Keep actual provider/billing and production acceptance separately blocked.

V110B51 [targeted audit remediation](AOS_GEMINI_AUDIT_REMEDIATION_V110B51.md) addresses eight findings without expanding scope; external runtime, provider and billing gates remain separate.

V110B6 [diagnostic closeout and offline preview review preparation](AOS_ACCEPTANCE_CLOSEOUT_V110B6.md): fresh bounded source/catalog readback, partial hosted SQL preflight, proposed non-PowerShell route and two separate external review targets. Owner runtime deferred, no exception; no new live authority or 1.2 admission.

V110B7 [billing integrity and operational hardening](AOS_GEMINI_HARDENING_V110B7.md): independent B51 report reconciled, split adjustment evidence, catalog preflight, proposed post-upgrade diagnostic-only entrypoint and pinned validation dependencies. No live authorization; V100 independent gate unchanged.

V100 [published preview checkpoint](AOS_V100_RELEASE.md#published-preview-checkpoint--2026-12-14): seven fixed gates PASS, owner-approved exact target tag readback verified. B7 merged with CI PASS, independent B7 review and all live gates remain pending. No 1.2 admission.

V110B71 [precision and migration privilege remediation](AOS_GEMINI_HARDENING_V110B7.md#b71--precision-and-migration-privilege-remediation): raw billing integer lexemes, grant-option preflight, transaction privilege assertions and disposable negative tests. No deployment or live authority.

[Remaining live admission controls](AOS_LIVE_ADMISSION_CONTROLS.md): diagnostic runtime checkpoint merged; collect exact provider evidence before selecting independent external consumption registry and trust root. Keep paid/1.2 gates closed.
