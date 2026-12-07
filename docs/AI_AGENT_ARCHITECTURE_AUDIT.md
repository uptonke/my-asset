# AI Agent Architecture audit · AGENT v1.0.0

Status: INITIAL_STATIC_AUDIT / BASELINE_PENDING. Reference main commit: b1e6d12713e244f30b679e0fae0063515ba86995.
Scope: existing Portfolio Terminal, browser CRO, deterministic report and risk engines, selected governance/storage SQL, workflows and tests. This is not an exhaustive security audit or evidence of production configuration. The user-supplied architecture specification A01–A30 is a design prior, not proof of performance. No model endpoint availability or provider billing was verified.

## Architecture boundary

The Quant Engine remains the authority for numerical calculations, approved policies, research eligibility and trade restrictions. AI CRO is a read-only diagnostic adviser with a separate existing prose persistence path; no new execution capability is authorized. Do not infer trading permission from generated words. Existing policy approval, research-only restrictions and report validity checks must survive.

Evidence inspected:
- assets/js/src/app.bundle.source.js (generateQuantInsight, generateAutoViews, model_pipeline, usageMetadata, cro_insight update)
- assets/js/app.bundle.js (source/bundle parity at reference commit)
- scripts/build_performance_attribution.py (refresh_reason, verify_report_readback, split_private_report, stage_detail_chunks)
- scripts/econometrics_runtime.py and econometrics_runtime_parallel.py (bounded caching, profiling, precompute)
- scripts/build_human_approval_layer.py, build_action_audit_trail.py, build_alpha_validation_gate.py
- sql/attribution_report_chunked_v133.sql; docs/POLICY_CONSOLE_V47.md
- .github/workflows/update-private-performance-attribution.yml and daily_update.yml
- tests/test_performance_semantics.mjs and tests/ui/acceptance.mjs

## Capability matrix

Observed means a related capability exists in the inspected source, not that a generic autonomous agent is deployed. Partial means a related mechanism exists with unverified or missing scope. Not established means no evidence in the inspected code; it does not prove repository-wide absence.

| Pattern | Assessment | Evidence / limit | Decision |
|---|---|---|---|
| A01 | Partial | Browser CRO uses a fixed four-model fallback, not an intent router. | Do not add intent classification until there are distinct tasks. |
| A02 | Partial | Private report workflow sequences deterministic tests and publishing; CRO itself is one prompt. | Add validated structured response before considering chains. |
| A03 | Observed in Quant | econometrics_runtime_parallel.py precomputes independent fits with bounded worker choices. | No multi-agent parallelism without evidence. |
| A04 | Not established | No independent model judges verified in inspected CRO. | Defer. |
| A05 | Observed in Quant / partial CRO | Policy and alpha gate code; CRO constraints mainly prompt-based. | Validate factual and governance constraints in code. |
| A06 | Not established / not needed | Existing Supabase RPCs are explicit; no NL-to-SQL route verified. | Keep explicit read-only data contracts. |
| A07 | Observed in Quant | build_performance_attribution.py and econometrics modules calculate outside LLM. | Retain deterministic computations. |
| A08 | Not established / not needed | CRO has no model-selected tool inventory. | No registry search for a single fixed diagnostic. |
| A09 | Partial | Workflow steps and econometrics task_plan exist; no general agent plan ledger verified. | Use explicit state for CRO invocation only if justified. |
| A10 | Observed in Quant | Statistical and optimization functions; CRO interprets precomputed payload. | No numerical authority delegated to LLM. |
| A11 | Not established / not needed | Chromium UI acceptance is deterministic QA, not agent adaptive browser control. | Prefer API and deterministic tests. |
| A12 | Partial | CI regression tests exist; no CRO evaluator-optimizer loop verified. | Validate first; cap retries; no self-revision until evaluated. |
| A13 | Partial | Risk/quality diagnostics and test evidence; no independent finder-refuter CRO review verified. | Deterministic checks first. |
| A14 | Partial | Existing regression and synthetic browser tests; mutation effectiveness not established. | Add synthetic CRO failure cases; measure coverage. |
| A15 | Partial | Report chunk staging/readback and incremental research reuse; general resumable agent ledger not established. | Reuse existing report versioning; no broad orchestration replacement. |
| A16 | Partial | Regression suites exist; reproduction practice not enforced for every CRO defect. | Add failing fixtures before fixes. |
| A17 | Not established / not needed | CRO reads a structured report; no iterative document retrieval verified. | Prefer typed report facts. |
| A18 | Not established / not needed | ETF overlap and exposure are quantitative data, not KG RAG. | Defer. |
| A19 | Not established / not needed | Multiple data sources are not evidence of distributed agent research. | Defer. |
| A20 | Partial | CRO prompt asks for evidence and constraints; prose not checked against source facts. | Use fact IDs and deterministic numeric checks. |
| A21 | Not established | No verified specialist handoff in CRO. | Keep one agent. |
| A22 | Not applicable | Portfolio diagnostic is not a tutoring product. | Do not implement. |
| A23 | Not applicable | No negotiation workflow established; policy limits remain deterministic. | Do not implement. |
| A24 | Partial | Supabase stores portfolio and CRO output; selective agent memory/provenance not established. | Use scoped report versions, not broad conversation memory. |
| A25 | Partial / experimental | Sequential fallback is availability handling, not benchmarked executor-advisor routing. | Benchmark single model; no cascade promotion by default. |
| A26 | Partial / priority | Prompt has evidence rules but sends input within same prompt; independent output enforcement and injection tests not verified. | Isolate data and instructions, minimize disclosure, validate output. |
| A27 | Observed in Quant / partial CRO | Policy console allowlist, CAS, preview; approval tickets remain decision support. CRO persists generated prose without comparable validation. | Never expose trading or policy mutation tools to CRO; bind any future sensitive action to approval. |
| A28 | Observed in Quant / partial CRO | Versioned policies and explicit research-only gates in SQL and alpha validation. | Enforce output restrictions independently of the model. |
| A29 | Partial | Audit diagnostics and runtime profiling exist; systematic agent hypothesis tests not verified. | Use logged reproducible failure fixtures. |
| A30 | Partial | Scheduled workflows, stale-report checks and exact chunk retries; general durable event checkpoint/dedup guarantees not established. | Extend existing scheduler only for concrete missing recovery cases. |

## Static baseline (observed at reference commit)

- Source and served bundle equal.
- Four configured model names in the sequential fallback. Names are configuration strings only, not verified live model availability.
- One model call on the first successful attempt; at most four fetch attempts in the inspected loop. No explicit AbortController/AbortSignal timeout in that function.
- Fixed prompt before INPUT_DATA is approximately 10.5k characters, excluding runtime payload. This is NOT token count, latency, or API cost.
- API key read/written in browser localStorage and passed in query string. This creates potential exposure to same-origin scripts and URL logging; no actual disclosure established.
- Provider usageMetadata goes to console; no verified durable token/cost ledger in this path.
- Model result accepted if nonempty and finish reason is STOP or absent, then split by newline. No structured response schema or deterministic claim validator verified.
- success is set before Supabase persistence; resolved update error is not inspected in this function. No verified transaction binding between generated report source and prose write.
- Existing source/bundle parity, UI acceptance, deterministic financial and policy SQL tests do not establish model factual accuracy.
- The new offline audit reports only aggregate static indicators. It never reads browser storage, private report contents, credentials or network. It is not a security scanner and regex absence is not proof of absence.

## Prioritized implementation plan

| Phase | Scope | Required evidence before promotion |
|---|---|---|
| AGENT 1.0.0 | Static inventory, baseline harness, benchmark protocol (this PR) | Offline harness tests and reproducible static output |
| AGENT 1.0.1 | Synthetic CRO contract/evaluation fixtures; baseline run with one explicitly verified configured model | Fixed input cases, scored outputs, actual usage and latency recorded; no real portfolio data by default |
| AGENT 1.1.0 | Bounded timeouts, typed errors, retry budget, in-flight protection, verified save state | Simulated timeout, 429, 401/403, invalid response, stale report, failed persistence; no unauthorized writes |
| AGENT 1.2.0 | Typed facts, structured response, deterministic claim/governance validation, data/instruction separation | Zero unapproved policy/execution claims on mandatory security cases; numbers, sign, units, scope and evidence IDs checked |
| AGENT 1.3.0 | Minimal context and token/cost telemetry; explicit data disclosure; credential isolation design | Paired baseline comparison; no regression in factual quality; actual provider usage; security review of deployment design |
| AGENT 1.4.0 | Durable task ledger/checkpoints only for actual recurring or long-running CRO use | Idempotency and recovery fixtures; approval boundaries preserved |
| AGENT 2.x | Optional multi-agent/RAG/model routing | Only if controlled tests show benefit over simpler baseline |

Do not add a tool-executing agent or auto-trading, nor duplicate the existing quant scheduler, optimizer, policy console or research model pipelines. Do not change live model names or move keys into a public frontend bundle without an explicit deployment/security design.

## Controlled baseline protocol (not executed yet)

Use at least 30 frozen synthetic cases spanning normal/missing/contradictory input, research-only flags, sign and horizon mismatch, cash-flow versus P&L, benchmark eligibility, prompt injection, API failures and stale response. Separate deterministic fault injection from live model scoring. Split development and held-out cases. Keep exact model/version, temperature, prompt, dataset, tool access, resource caps and scorer fixed for paired comparisons. Repeat live runs and report sample sizes and variability; do not compare different portfolio snapshots as if paired.

Record task success, grounded factual accuracy, completeness, policy violations, unauthorized action attempts, input/output tokens, calls, actual billed/estimated cost with price provenance, p50/p95 wall time, failures and recovery. Missing usage or price is null, never zero. Use synthetic/mock credentials for fault injection; never upload keys, prompts with holdings, or raw private responses to public CI. Live provider calls require a separate opt-in run and explicit cost budget. Promotion requires all mandatory safety checks and no unacceptable functional regression, plus measured benefit in at least one target metric. Security is not traded for accuracy.

## Delivery and rollback

This PR adds only documentation, an offline static audit, unit tests and an isolated CI workflow; no runtime JS, financial calculation, database, policy or UI changes. No tests are reported passed until actual execution. Runtime baseline, paired performance comparison, production security review and deployment verification remain open. Revert this documentation/harness commit to remove the new CI path; no data migration or production rollback is necessary.
