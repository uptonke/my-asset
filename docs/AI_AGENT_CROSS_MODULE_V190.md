# AGENT 1.9.0a — Unified Evidence Registry foundation
Status: OFFLINE_FOUNDATION / RESEARCH_ONLY. This slice implements an isolated shared ES module consumable by browser and Node, not a production adapter, new agent or promotion. No existing CRO behavior, Gemini endpoint, SQL, secrets, holdings or workflows that publish data are changed.

## Roadmap
| Release | Scope | Acceptance |
|---|---|---|
| 1.9.0 | Shared evidence registry | 14 module inventory, typed metric/source contract, missing/stale/invalid exclusion, canonical ownership, real per-metric source bindings and coverage |
| 1.9.1 | CRO extension | Existing CRO output unchanged on old fixtures; qualified expanded risk and governance facts only |
| 1.9.2 | CIO research engine | All 14 adapters tracked; attribution, markets, econometrics, optimizer and historical decisions preserve source scope |
| 1.9.3 | CIO RULE/Gemini | Separate versioned allowlist and response contract, same model configuration, no arbitrary generated numbers |
| 1.9.4 | Cross-agent review | Deterministic conflicts, policy veto, no permissions delegated to models |
| 1.9.5 | CIO shadow | Separate immutable identities, budgets, explicit opt-in, no duplicate weekly inference |
| 1.9.6 | Outcome research | Comparable fixed anchors/costs and mature 4/13-week outcomes; no future leakage |
| 1.9.7 | UI | Preserve AGENT navigation and existing CRO; coverage, missing sources and independent run buttons |
| 1.9.8 | Acceptance | Source/served bundle, actual browser/server/shadow equivalent-input parity; stale and mismatched source tests |
| 1.9.9 | Evaluation | Paired single/dual/rule baselines with frozen inputs, cost and quality, no assumed benefit |

## This slice
- All 14 modules inventoried; a curated subset of existing CRO registry IDs assigned one canonical owner. The ownership is an architectural choice, not evidence that the entire UI module is integrated.
- Pure preview accepts normalized existing CRO facts and **separate per-metric** provenance. Missing values remain null, zero is valid, type/unit/range/anchor/freshness failures are blocked. Seven-day limit is a conservative provisional preview threshold, not a claim of PIT validity.
- Source digest is only format-checked; independent adapter verification, metric-specific horizons, publication vintages, common sample, policy eligibility, conflicting reports, approved promotion and runtime integrations are not implemented. Do not construct fake receipts from report-level metadata.
- Every valid preview row is CANDIDATE_ONLY. Ranking rows are always empty. Modules with no registered metrics are ADAPTER_PENDING; partial registrations are not full coverage. No new metric sent to a provider.
- Offline tests use synthetic inputs, no private data or API calls. Before 1.9.0 is complete, add actual per-metric receipts and adapters beginning with existing CRO, then private report sections; test matched and rejected sources and expose coverage without modifying ranking. Preserve research-only and no execution permissions.
- No migration or deployment needed for this slice; revert PR to remove isolated files and test step.

## 1.9.0b–d increment — private server dry-run adapters
- Reuse existing validated server CRO computation, per-module risk receipt gates, certified anchor, exact seven-day ledger window, and private base report source_fingerprint, counts, NAV date, base generation time and engine version. Never renew base freshness from an MC/ECON-only rebuild.
- Add 15 metric registrations: PORT NAV/cash, HOLD count/max direct NAV weight, MON published allocation policy distance (not live signal), LEDG net external flows/trade count, ATTR exact 7-day NAV/P&L/residual and captured price-benchmark BF, RISK approved full-sample TE/IR. Existing PERF and RCTL receipts reused. Missing sources never substituted; a published research-only figure is not formal attribution or trade authorization.
- MON is limited to published policy monitoring; intraday signals, approved live trade plan and current buffer parity remain pending. ATTR Carino, detailed security P&L and RISK component risk contribution remain pending. No implied full eight-module coverage. ECON common alpha is reused only if eligible; other research/governance modules remain future phases.
- Source digests bind exact observed inputs/validated source sections, not signatures or certification. Recomputed facts use computation time; historical source/anchor checks come from existing server producer. Existing 7-day generic preview age limit remains provisional.
- Explicit manual Shadow Dry Run only: isolated worker invokes the same JS registry and records 14-module aggregate counts in existing private research health JSON; no financial values in telemetry. Preview exceptions are isolated and explicitly BLOCKED. No live inference rows, existing CRO outputs or scheduled live context identities change. No migration or Edge deployment. Existing UI does not yet display these counts; inspect private telemetry. Browser adapter and actual runtime acceptance remain pending.

## 1.9.0d.1 — Telemetry round-trip repair
Run 48714527863 completed, but the child sanitizer changed the preview list into a canonical map and the parent sanitizer ignored maps. Revalidate both shapes, fail closed on malformed/duplicate coverage, and test the actual JSON round trip. No source eligibility, provider calls or live ranking change. Re-run manual Shadow Dry Run after CI and merge to verify persisted counts. Prior telemetry remains immutable.

## 1.9.0e.1–f.2 — Research and governance source adapters
- 22 added registrations; all 14 modules now have registered metrics, not necessarily eligible values. MARKET Compass requires same Taipei date, full core coverage, and update no later than verified NAV capture. Latest market data is not silently backdated; no independent vendor vintage guarantee.
- ECON coverage counts from existing authenticated chunk/hash reader and matching base report: assets, balanced weeks, research-only model series counts. Not ARIMA/GARCH/DCC numeric forecasts or proof of skill.
- OPT uses existing governed-check input match and penalty replay only; separate candidate count, current 13-week Student-t ES (loss sign) and median return. No chosen target, allocation ranking, or new simulation; no new promotion.
- AGENT owner-scoped bounded historical reads before captured NAV; separate human decision and human/shadow 4/13-week published archived-proxy outcome counts. Missing/truncated/invalid result sets never become zero; counts are maturity evidence, not causal value or net performance.
- ALOC approved captured policy band/limit review counts (including unknown limit count); AUDT open/research-reconciled/fingerprint review counts (reconciled does not close cases).
- Reuse detail from existing governed check in manual dry run only, no extra model call. Existing private telemetry stores only counts, no values or raw rows. No new SQL, deployment or UI. No live ranking change. Pending: richer quantitative per-model coefficients, market history archive, matched outcome returns, detailed DCC, source conflicts, browser parity, actual dry-run validation.

## 1.9.0f.3 — Bounded telemetry serialization
Run 48718567060 failed at the PostgreSQL health check; prior run 48716147815 used 4032 of 4096 bytes. Enforce a 4000-byte post-sanitization budget before insert, omit redundant policy/MC hashes first and reduce diagnostic details only if needed; explicit health_compaction marker. Preserve all 14 coverage counts and policy/MC statuses and reasons; full computation/source receipts unchanged. Tests stress oversized sanitized health and preserve immutability. No SQL migration or permission change, no automatic retry. Re-run manual dry-run after CI/merge.

## 1.9.0g–h initial governance and browser acceptance
- Strict source-version allowlist, explicit valuation/model basis and descriptive quality tier; known seven-day intervals and certified weekly panel boundaries checked. Scope is based on the actual adapter inputs. Unsupported producer/metric pairs fail closed. The registry does not certify a provider hash or infer PIT eligibility.
- Check same-source dependent groups, cash/NAV, zero holdings, NAV change = P&L + external flow and audit case counts. Dependent groups block on contradiction or missing mandatory bridge inputs; family IDs avoid treating related facts as independent evidence. Different risk bases/signs/horizons are not equated. No ranking or promotion.
- Existing private Dry Run runs the strict shared ES module. Browser acceptance imports that same module in real Chromium and compares complete normalized synthetic outputs to the Node worker (passing and conflicting capital examples). This is shared reducer parity, not independent full browser/Shadow source reconstruction or live financial data parity.
- Research Health adds a read-only 14-module coverage panel using latest DRY_RUN receipt rather than a possibly newer LIVE receipt. Older receipts are still historical counts, no new financial values exposed, no schema change. Telemetry compaction shown; missing digest cannot confirm a report match.
- Remaining acceptance: real private dry run, browser visual check, per-model samples/horizons for all receipt families, independent authenticated browser source adapters and cross-report conflicts beyond these rules. This PR is not full 1.9.0 production promotion or CIO.

## 1.9.1 initial CRO challenger
- Preserve successful MC OPT penalty replay result hash under the existing 4000-byte budget; remove other hashes first. UI distinguishes omitted report identity from replay failure.
- Dry-run comparison only: exact matches to existing compact RULE_V3 facts; governance alerts and research-only risk review with independent lanes. Priorities and 26/52-week floors are provisional explicit research rules, not statistical significance or owner-approved risk limits. Zero-count alerts and context do not rank. Deduplicate group/family; no promotion, no new provider rows, no execution. Original RULE_V3 unchanged. Only sanitized IDs/counts persisted.
- Synthetic tests for mismatch, insufficient sample, zero alert, telemetry round trip and key hash retention. No SQL or Edge redeployment. CI and private dry run pending. Formal CRO expansion, actual Gemini comparison/contract migration, independent browser source replay and MC/Jump promotion remain pending.

## 1.9.1.8–12 initial detailed receipt and selection contract
- Apply sql/agent_research_detail_v1918.sql after CI, before running new manual Dry Run. Add nullable 16 KiB JSONB in the same immutable telemetry row; original 4 KiB health summary retained, full sanitized diagnostics, hashes and up to six scalar focus entries stored in detail atomically. Application budgets 4000/16000 bytes. No historical backfill, RLS/grants change, table/RPC or live write expansion. Old reads fall back for missing column; new dry run preflight requires it. No schema has been deployed by this PR.
- Owner-scoped browser joins only matching NAV and matching stored summary coverage/comparison; Chinese labels, values, basis and limitations; historical rows never get invented values. Full detail can restore diagnostics and source hashes compacted in summary.
- New offline CRO_REVIEW_SELECTION_V191 schema and deterministic ID/group/family validation. Same fixed-rule focus order, only exact-match legacy focus plus scoped positive review rows. Context and zero alerts excluded. No production provider action, extra Gemini call, prompt change, live ranking or promotion. This is schema/validator preparation, not an actual expanded Gemini integration. Real provider calls and browser/server private source parity remain future acceptance.
- Synthetic Node/Python and disposable PostgreSQL checks; actual CI and private UI pending. Re-run manual private Shadow dry run with dry_run=true, refresh_sources=false after merge and SQL. No Edge redeploy needed for this isolated slice.

## AGENT 1.9.2 — statistical eligibility in the offline CRO challenger
- Source verification is distinct from statistical eligibility. Preserve all original values and the original RULE_V3 baseline; only the isolated research challenger and its offline selection candidate set are gated. No provider calls, execution or formal ranking changes.
- Weekly floors: 52 observations for annualized Dietz/MWR, Sharpe, Sortino, PSR, adjusted common alpha and approved active IR; 26 for annualized volatility/approved TE. Counts originate from the certified contiguous panel, exact matched common alpha, actual risk/PSR sample counts, or approved active-risk report, not report generation time. Minimum is a provisional engineering policy (52 weeks is an approximate year), not evidence of significance. Proxy statistics without governed effective sample basis (PCA, crisis, historical tail, EVT) are diagnostic-only. Existing OPT replay gates remain unchanged.
- Annualized short-window return values remain visible in diagnostics and the original baseline, not eligible for challenger selection. Do not fabricate confidence intervals or significance from a sample count. Actual uncertainty estimates (e.g. dependence-aware intervals or bootstrap) remain future research, explicitly NOT_ESTIMATED even when a minimum is met.
- Additive statistical_governance in the existing owner-only selection detail, validated by JS and Python, showing raw facts, actual count, threshold, reason and prior/governed focus. Older v191 receipts remain readable and unchanged. No SQL, Edge Function or Gemini changes.
- CI and private Dry Run/UI acceptance required. Run Private AI Shadow Research with dry_run=true, refresh_sources=false after merge. Confirm that the current 2-week Sharpe and annualized Dietz cannot be selected by the governed challenger. Old RULE_V3 display remains as comparison, not an approval.
