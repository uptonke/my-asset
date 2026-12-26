# BAYES 0.5 — Pretrained TabPFN Challenger Audit & Isolation Policy

- **Audit date:** 2026-12-26 (Asia/Taipei)
- **Baseline `main`:** `32bfb6a95053ade6fc8443e3204afbe9bd3fc245` (post-PR `#421` `BAYES 0.4` merge `773be865960ab0b4f897ceac53068795dd29c3c3`)
- **Decision:** **`DEFER_INSTALLATION / ADMISSION_GATE_ONLY`** (do **not** add `tabpfn` to `requirements*.txt`, do **not** auto-download weights, do **not** call Prior Labs hosted API, and do **not** send private financial rows externally).
- **Authoritative gate & harness:** [scripts/bayes_tabpfn_challenger.py](../../scripts/bayes_tabpfn_challenger.py) (pure Python stdlib only)

---

## 1. Verified upstream facts (checked 2026-12-26 against primary sources)

| Dimension | Verified fact | Primary source |
|---|---|---|
| **PyPI package** | `tabpfn==10.5.0` (uploaded `2026-12-16`); requires Python `3.10`–`3.14` | [pypi.org/project/tabpfn](https://pypi.org/project/tabpfn/) |
| **Inference code license** | **Apache License 2.0** (starting with `tabpfn 9.0.0`, Sep 2026) | [docs.priorlabs.ai/models](https://docs.priorlabs.ai/models), [PriorLabs/tabpfn](https://github.com/PriorLabs/tabpfn) |
| **Weight licenses (separate!)** | `TabPFN-3.5` / `3.5-Fast` (`TABPFN-3.5 License v1.0`), `TabPFN-3` (`TABPFN-3 License v1.0`), `TabPFN-2.6`, `TabPFN-2.5` (`v1.1`) are **non-commercial / non-production** (research, evaluation, personal use & own-money trading allowed; commercial/client/hosted/production use or commercial distillation prohibited without separate license). `TabPFNv2` (Nature 2025) uses **Prior Labs License** (Apache 2.0 + attribution). | [docs.priorlabs.ai/models](https://docs.priorlabs.ai/models), [Prior-Labs/tabpfn_3_5 LICENSE](https://huggingface.co/Prior-Labs/tabpfn_3_5/blob/main/LICENSE) |
| **Weight sources & versions** | Default local checkpoint in `10.5.0`: `tabpfn-v3.5-20260909.safetensors` (`TabPFN-3.5`), optional `tabpfn-v3.5-fast-20260909.safetensors` (`TabPFN-3.5-Fast`) via Hugging Face. **Auto-downloads on first use** after license acceptance / `TABPFN_TOKEN` unless explicit local `model_path` or `TABPFN_MODEL_CACHE_DIR` is supplied. `TabPFN-4` (Dec 2026) is **hosted API only** (no downloadable local weights). | [pypi.org/project/tabpfn](https://pypi.org/project/tabpfn/), [docs.priorlabs.ai/models](https://docs.priorlabs.ai/models) |
| **Hardware & sample limits** | Local inference recommends GPU (`~8 GB` VRAM; `16 GB` for larger datasets) with PyTorch `2.13+` (CUDA/ROCm/Apple Silicon MPS). CPU-only caps: `5,000` rows for TabPFN-3/3.5/3.5-Fast (`1,000` for older versions) unless `TABPFN_ALLOW_CPU_LARGE_DATASET=true`. Model ceilings: `TabPFNv2` (`10k` rows / `500` cols), `TabPFN-3.5` (`1M` rows / `20k` cols), `TabPFN-4` API (`10M` rows / `23k` cols). | [pypi.org/project/tabpfn](https://pypi.org/project/tabpfn/), [docs.priorlabs.ai/models](https://docs.priorlabs.ai/models) |
| **Data egress** | Local `tabpfn` after manual offline download: **zero dataset egress** to Prior Labs. Hosted API (`tabpfn-client`, `api.priorlabs.ai`, `TabPFN-4`): **transmits dataset rows externally** → incompatible with private financial data boundaries. | [docs.priorlabs.ai/models](https://docs.priorlabs.ai/models) |
| **Cost** | Local open-weight inference: `$0` API fee (local GPU/CPU compute only; commercial license fee if non-personal/production). Hosted API: free tier with unpublished daily/monthly limits; paid Enterprise pricing not public (contact sales). | [docs.priorlabs.ai/models](https://docs.priorlabs.ai/models), [priorlabs.ai/pricing](https://priorlabs.ai/pricing) |

> **Important empirical caution:** Prior Labs benchmarks (`TabArena`, `BeyondArena`, `ScoringBench`) show strong results on clean i.i.d. tabular benchmarks, **not** proven improvement on small-sample, non-stationary, overlapping-horizon financial tail probabilities.

---

## 2. Isolation & fail-closed admission requirements

Before any future offline sandbox experiment with **real local TabPFN weights**, every condition below must be explicitly satisfied in `evaluate_tabpfn_admission(...)`:

1. `dependency_isolated: true` — separate optional env/requirements file (never in root `requirements.txt`, `daily_update.yml`, or `Validation Gate`).
2. `auto_download_enabled: false` — weights manually pre-staged offline with verified `weight_sha256` and explicit local `model_path`.
3. `remote_api_enabled: false` & `paid_service_enabled: false` — zero `tabpfn-client` / `api.priorlabs.ai` / `TABPFN_TOKEN` calls in automated pipelines.
4. `data_egress_allowed: false` — datasets stay local; no private financial rows transmitted externally.
5. `license_accepted: true` & `use_scope` in `{"PERSONAL_RESEARCH", "OFFLINE_BENCHMARK"}` (commercial/client/production use blocked!).
6. `hardware_verified: true` & `sample_rows` within the selected version's CPU/GPU ceiling.
7. `owner_explicit_approval: true` bound to exact version and SHA-256 weight digest.

Default state in `my-asset`: **`TABPFN_ADMISSION_BLOCKED`**.

---

## 3. Matched comparison design (`scripts/bayes_tabpfn_challenger.py`)

Without installing `tabpfn`, the pure-stdlib harness validates the **exact** comparison protocol against simple baselines on identical features & chronological time windows:
- **Baseline 1:** `HISTORICAL_PRE_CUTOFF` base rate (`observed_at < cutoff` & `target_at < cutoff`).
- **Baseline 2:** Pure-stdlib L2-regularized Logistic Regression (deterministic Newton–Raphson / IRLS with strict standardization fit **only on the training window** — zero test-period leakage!).
- **Challenger slot:** Precomputed offline probabilities explicitly tagged `challenger_source = "SYNTHETIC_MOCK_CHALLENGER"` (`real_weights_executed = false`) until a real local isolated sandbox run is separately authorized.
- **Authoritative scorer:** `STAT` [`score_binary_predictions`](../../scripts/stat_probability_calibration.py) (Brier, `ΔBrier = challenger - baseline`, BSS, exact Log Loss with `INFINITE` preserved and zero epsilon clipping, ECE, calibration slope).

## 4. Rollback

Pure docs + offline stdlib module + unit tests. Revert the implementing PR via a reviewed PR; zero dependency, schema, workflow-permission, or data impact.
