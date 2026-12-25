# Open-source tool candidates audit (2026-12-25)

- **Baseline commit (`main`):** `2ba0bdfeeb3cc2f20ecb5849dc908584ac1d0250` (PR #410)
- **Audit date:** 2026-12-25 (external release/license facts checked against public sources; repository state verified by static inspection on the baseline above)
- **Status:** Documentation-only record (`research_only`, no runtime, dependency, schema, workflow, scheduler, provider, or permission changes)
- **Related records:** [ARCHITECTURE.md](ARCHITECTURE.md), [AOS_ROADMAP.md](AOS_ROADMAP.md), [ADR 0018](../adr/0018-agent-forecast-calibration-handoff.md), [FINANCIAL_ECONOMETRICS_1_1.md](../FINANCIAL_ECONOMETRICS_1_1.md), [OPTIMIZER_PHASE2_CONSTRAINED.md](../OPTIMIZER_PHASE2_CONSTRAINED.md), [HANDOFF.json](HANDOFF.json) (`AOS-000-VERIFICATION` remains `OPEN`, `DEV-ARCH-STATIC` remains `OPEN`)

## Purpose and non-goals

This audit reconciles an external shortlist of four open-source tool candidates (`DuckDB`, `skfolio`, `QuantStats`, `VectorBT`) — plus two excluded items mentioned alongside them (`CCXT`, `APScheduler`) — against the actual state of `uptonke/my-asset`.

Non-goals:
- Does not add, remove, upgrade, or pin any Python/Node dependency.
- Does not modify `requirements*.txt`, `aos/`, `STAT`, `docs/adr/`, `ARCHITECTURE.md`, `HANDOFF.json`, CI workflows, or frontend bundles.
- Does not authorize live data collection, SQL migrations, provider calls, or promotion of any sandbox optimizer.
- Does not claim deletion safety for unused dependencies based solely on static grep (`DEV-ARCH-STATIC`).

## Decision summary

| Tool | License (verified) | External status / version (2026-12-25) | Repository reality at `2ba0bdf` | Decision |
| --- | --- | --- | --- | --- |
| **DuckDB** | MIT | `2.0.1 LTS` released 2026-11-20 (supported through Oct 2027); Python 3.11+. DuckLabs announced joining AWS on **2026-08-26** (project remains MIT). `2.0` introduces `VARIANT` and a **one-way storage format change**. | Not used. Current repo data footprint: `data/holdings/` is `41M` (`266` files across `21` archive date dirs + `13` files in `latest/`); `data/optimizer/` is `4.3M` (`walk_forward_backtest_latest.json` ~2.75 MB); `data/alpha/` is `468K`; `data/attribution/fund_nav_history.csv` is ~140 KB. `aos/` uses `events.jsonl` and disposable `sqlite3` ([answer_ledger.py](../../aos/answer_ledger.py)); `AGENT`/`STAT` use pure-stdlib JSONL ([ADR 0018](../adr/0018-agent-forecast-calibration-handoff.md)). | **Defer.** Do not add to `requirements.txt`, `aos/`, or `STAT` core. Re-evaluate only as an isolated, optional, `:memory:` read-only CLI once a concrete trigger below is met. |
| **skfolio** | BSD-3-Clause | Active (with commercial support available via Skfolio Labs). | **Already present as an isolated sandbox:** [requirements-optimizer.txt](../../requirements-optimizer.txt) lists unpinned `skfolio`, `cvxpy`, `scipy`, `scikit-learn`; [run_skfolio_sandbox.py](../../scripts/run_skfolio_sandbox.py) runs via manual [optimizer-lab.yml.yml](../../.github/workflows/optimizer-lab.yml.yml) (`Mode: sandbox_only`). Output: [skfolio_sandbox_summary.md](../../data/optimizer/skfolio_sandbox_summary.md). See also [OPTIMIZER_PHASE2_CONSTRAINED.md](../OPTIMIZER_PHASE2_CONSTRAINED.md). | **Retain as `sandbox_only`.** Do not promote into production weights or trade tickets. Track version pinning and loader caveats separately before any expansion. |
| **Riskfolio-Lib** (context) | BSD-3-Clause (not in original shortlist; already in repo) | `7.4.1` recorded in [riskfolio_dependency_status.json](../../data/optimizer/riskfolio_dependency_status.json) (2026-12-13). | **Already present as an isolated sandbox:** [requirements-riskfolio.txt](../../requirements-riskfolio.txt) lists unpinned `Riskfolio-Lib`, `cvxpy`, `scipy`, `scikit-learn`. Output: [riskfolio_sandbox_summary.md](../../data/optimizer/riskfolio_sandbox_summary.md). | **Retain as `sandbox_only`.** Note version drift relative to pinned `requirements.txt` (see Follow-up). |
| **QuantStats** | Apache-2.0 | Includes a basic return-shuffling Monte Carlo module added in its 2026 update. | **Not installed; internal lightweight replacement exists:** [`quantstats_style_report`](../../scripts/update_stock_meta.py#L982) explicitly implements a `"QuantStats-style lightweight risk report without external quantstats dependency"` and feeds [build_daily_quant_monte_carlo_reference.py](../../scripts/build_daily_quant_monte_carlo_reference.py#L119). | **Do not install.** Preserve the single deterministic calculation authority. External QuantStats cannot replace the multi-model MC platform and risks metric divergence. |
| **VectorBT** | Apache 2.0 + Commons Clause (non-OSI fair-code) | PRO membership pricing starts at US$25/mo, US$240/yr, or US$500 lifetime. | Not used. | **Skip.** License mismatch and wrong tool shape: the repo bottleneck is prospective sample accumulation and risk-model validation (Pinball/FZ0/MCS), not vectorized signal backtest speed. |

## Corrections to excluded-item assumptions

1. **`ccxt` is still declared in dependencies with zero static imports.**
   - `ccxt>=4.3,<5` appears in both [requirements.txt](../../requirements.txt#L7) and [scripts/quant_requirements.txt](../../scripts/quant_requirements.txt#L7).
   - Static searches across `main.py`, `update_stock_meta.py`, `scripts/`, `tests/`, `supabase/`, `cloudflare/`, `assets/`, `docs/`, `.github/`, and `config/` returned no imports or runtime usages.
   - No removal is performed here; see Follow-up.
2. **`APScheduler` is not present in the repository.**
   - Static searches across `.github/`, `scripts/`, `main.py`, `update_stock_meta.py`, and `requirements*.txt` returned no matches. Automated scheduling uses GitHub Actions workflows and existing Supabase/pipeline boundaries.
3. **`DuckDB` AWS announcement date.**
   - DuckLabs announced joining AWS on **2026-08-26** (not September 2026). Official release calendar places DuckDB `2.0.0 LTS` on 2026-10-21 and `2.0.1 LTS` on 2026-11-20 (avoid `2.0.0`; pin exact patch version if adopted later).

## Architectural boundaries that govern future adoption

- **Pure-stdlib `AGENT` / `STAT` contract:** [ADR 0018](../adr/0018-agent-forecast-calibration-handoff.md) designates `forecast.v1` and `calibration.v1` as pure offline Python stdlib contracts and pauses `STAT` feature expansion pending sufficient real sample size and separate authorization.
- **No generated SQL in `AOS`:** [AOS_ROADMAP.md](AOS_ROADMAP.md) explicitly prohibits executing LLM-generated SQL in `AOS`. If DuckDB is ever introduced, queries must be static, parameterized, read-only, and implemented in deterministic Python.
- **No binary `.duckdb` files in git:** Because DuckDB `2.0` uses a one-way storage format change, any future local analytics tool should run with `:memory:` against canonical JSON/CSV/Parquet sources rather than committing `.duckdb` databases as authoritative artifacts.
- **Missingness ≠ zero / single metric authority:** Any future analytics or reporting tool must preserve `NULL`/missing observations without forward-fill or zero imputation, and must not silently replace canonical metric formulas (`quantstats_style_report`, `PERF`, `ECON`, `MC`, `STAT`).

## Reopen triggers (when to revisit each decision)

| Tool | Concrete trigger required before opening an implementation PR | Required isolation constraints if reopened |
| --- | --- | --- |
| **DuckDB** | An actual recurring cross-date query bottleneck emerges (e.g., stdlib/pandas JSON loading becomes measurably painful) **or** a local archive directory such as `data/holdings/` exceeds `100 MB` of JSON files. | Pin `duckdb==2.0.1` (or current 2.0.x LTS patch) in a separate optional file (e.g., `requirements-analytics.txt`), `:memory:` read-only mode only, static parameterized SQL only, excluded from `daily_update.yml` / `aos/` / `STAT`, zero `.duckdb` files committed, synthetic fixture tests including `NULL` preservation and path-traversal rejection. |
| **QuantStats** | A concrete requirement appears for standalone exportable HTML tear sheets that existing UI/reports cannot satisfy. | Optional read-only reporting layer only; must display side-by-side provenance/definition disclaimers and must not replace or mutate canonical [`quantstats_style_report`](../../scripts/update_stock_meta.py#L982) or `PERF`/`STAT` outputs. |
| **skfolio / Riskfolio-Lib** | Owner explicitly decides to move allocation optimization beyond `sandbox_only` after sufficient prospective validation evidence exists. | Pin exact compatible versions first; resolve version drift against `requirements.txt`; address the strict-loader forward-fill and static FX fallback caveat documented in [FINANCIAL_ECONOMETRICS_1_1.md](../FINANCIAL_ECONOMETRICS_1_1.md#L11) before reusing for missing-value-preserving panels; keep formal approval and ledger-write boundaries intact. |
| **VectorBT** | Not expected to reopen under the current repository mission (would require a separate decision to build high-throughput strategy signal backtesting and a license review for Commons Clause / PRO terms). | Separate repository recommended rather than mixing fair-code/PRO terms into `my-asset`. |

## Follow-up observations (not changed in this PR)

1. **`ccxt` caller verification (`DEV-ARCH-STATIC`):** Confirm whether any external script, local notebook, or unindexed workflow still expects `ccxt>=4.3,<5` before proposing removal from [requirements.txt](../../requirements.txt#L7) and [scripts/quant_requirements.txt](../../scripts/quant_requirements.txt#L7). Static absence of imports does not authorize deletion.
2. **Optional optimizer sandbox version pinning:** Both [requirements-optimizer.txt](../../requirements-optimizer.txt) and [requirements-riskfolio.txt](../../requirements-riskfolio.txt) are unpinned. Moreover, the 2026-12-13 snapshot in [riskfolio_dependency_status.json](../../data/optimizer/riskfolio_dependency_status.json) recorded `numpy==2.4.6`, `pandas==3.1.2`, and `scipy==1.17.1`, which differ from the pins in [requirements.txt](../../requirements.txt) (`numpy==2.2.6`, `pandas==2.3.2`, `scipy==1.13.1`). Capture an equivalent `skfolio` dependency snapshot from a successful `optimizer-lab.yml.yml` run before pinning or isolating the sandbox environment.
3. **External review gate (`AOS-000-VERIFICATION`):** Keep `AOS-000-VERIFICATION` open in [HANDOFF.json](HANDOFF.json) until required external source, license, and methodology reviews are completed for any dependency proposed for adoption into `AOS`.

## Verification and rollback

- **Verification:** Docs-only change verified via `git diff --stat`, `python3 scripts/validate_repo_integrity.py`, `python3 scripts/dev_governance_v109.py`, and `python3 scripts/dev_architecture_v110.py --check`. Runtime behavior, live workflows, and financial calculations are untouched.
- **Rollback:** Revert this single documentation file via a reviewed PR. No migration, cache, or dependency state is affected.
