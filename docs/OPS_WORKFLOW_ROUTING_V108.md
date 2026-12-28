# OPS 1.0.1–1.0.8 — private research workflow routing

## Manual entries (main)

| Workflow | Mode | Base | Selected research |
|---|---|---|---|
| Update Private Performance Attribution | BASE | rebuild PERF + ECON | regular enabled reference/archive switches |
| Update Financial Econometrics | ECON | rebuild PERF + ECON | regular enabled reference/archive switches |
| Update Monte Carlo Research | MC | verify and reuse current private report | full MC only |
| Update MC Optimizer Research | MC_OPT | verify and reuse current private report | allocation research only |
| Update All Private Research | ALL | rebuild PERF + ECON | MC + MC OPT and existing enabled archives |
| Research Performance Diagnostics | DIAGNOSTICS | rebuild in memory | profiling only; no publication or archive write |

PERF and ECON still share the same valuation, market and validation pipeline. These two manual entry points are aliases for a base rebuild, not independent calculation engines. Existing scheduled and reusable callers keep their original workflow path and LEGACY refresh/optional archive behavior. Default workers are 2, cache true, incremental false, origin budget 104. The advanced profiling entry is the only manual entry with tuning fields.

## Reuse contract

MC/MC_OPT requires PUB_V135_ENABLED=true, current parent engine version, matching exact ledger/history/benchmark-policy fingerprint, matching latest NAV/counts, fresh original base timestamp (normally <7 days; failed factor retrieval has shorter retry window), current authenticated manifest and exact detail chunk bytes/hash, and full ECON report validation. Failure is closed: run a base workflow first. The reused detail is republished through the existing chunk/seal/CAS/exact readback protocol; this intentionally does not optimize away the database round trip. Only the selected lane is calculated. No archive capture during reuse. The underlying data/provider vintage and original base timestamp remain unchanged. This is not fresh market data, not PIT certification and not model admission.

All publishing entries share the existing concurrency group and source/previous-report CAS. GitHub concurrency does not guarantee FIFO and may replace a pending run, so do not dispatch a batch of workflows at once. Existing NAV/ledger/policy invalidation still clears the report.

## Retention and provenance

Same-base reuse retains untouched active modules unchanged. Full base refresh must not bind old results to a new market panel: skipped prior modules move to a distinct inactive field `ops_retained_research` and are explicitly marked stale, never read as live evidence. One prior result per optional module, total retention cap 8 MB; excess retention is marked, not silently represented as present. This is bounded retention from the current parent only, not a historical database archive: an already invalidated/cleared parent cannot be recovered. When a module is rebuilt its prior inactive result is removed. UI: PORT → 歷史績效與風險 → OPS 1.0.8｜更新紀錄與研究來源. Base generation, module time and publication time are separate. All results remain research-only where previously required.

## Acceptance

CI must pass including OPS synthetic tests, normal attribution, agent tests and browser acceptance. After merge run Update MC Optimizer Research once on main against fresh valid base and inspect OPS_REUSE_VERIFIED_ECON / absence of BUILD_REPORT / MC_OPTIMIZER_RESEARCH / seal + CAS + both readbacks. Compare untouched MC/AGENT module values and original base timestamp; verify failed source reuse does not publish. Then test full base rebuild and stale isolation, MC-only lane and diagnostics (no writes). No migration, flag changes, paid calls, or direct production data modifications in this PR. Real-data acceptance and performance gain must be measured, not assumed.
### Weekly MC

On main, the direct Sunday 00:30 UTC (08:30 Taipei) schedule always rebuilds the LEGACY base and runs the same full MC calculation as manual MC with backtesting and the default 104-origin budget. This schedule runs even with all prospective flags off. It does not enable optimizer, archive or optional innovation diagnostics. Other callers and controller BASE keep their routing.

After publication, partial MC raises an Actions warning. Blocked or missing MC fails the final check without rolling back the base. A runner timeout or publication failure can still prevent the entire update. HQ reports the current status and can show a previous successful timestamp from ops_metadata.mc_last_success_at. Only RESEARCH_ONLY counts as success. Prior results remain inactive. Revert the change to restore the prior opt-in schedule.
