# BAYES 0.1–0.7 / 1.0 Independent Offline Audit Report

- **Repository:** `uptonke/my-asset`
- **Audit date:** 2026-12-26 (Asia/Taipei)
- **Mode:** Strict **READ-ONLY** offline audit (`PYTHONDONTWRITEBYTECODE=1`, Python stdlib only, zero repo edits, zero package installs, zero DB/network/provider/real-data access)
- **Reviewer disclosure:** AI-assisted independent offline audit. This is **NOT** human independent review sign-off, **NOT** `bayes-v1.0.0` release/tag approval, **NOT** real-data authorization, and **NOT** production/execution/ledger authority.
- **Executive verdict:** **`CONDITIONAL_GO_OFFLINE_ONLY`** (`0 BLOCKER`, `1 HIGH`, `6 MEDIUM`, `5 LOW`)

---

## 1. Verified Target & Clean Tree Check

- **Actual `HEAD` / `origin/main` SHA:** `f3548f0deadc4a5414d54d7e492d4fb5643cc31b` (PR `#426` already merged at `2026-12-26T05:12:52Z`; parent `86f54f06ca51f840173914e75933b17f497e8b21` from PR `#425` merged `2026-12-26T04:50:33Z`).
- **Working tree status (`git status --short`):** empty (clean, no edits, no untracked files, no `.pyc` generated).
- **Tags (`git tag -l '*bayes*'`):** none (`bayes-v1.0.0` does not exist).
- **Commands executed (all exit code `0` in final invocation):**
  - `git rev-parse HEAD && git rev-parse origin/main && git status --short && git branch -a && git log -n 20 --oneline --decorate` → exit `0`
  - `git show --stat` on PR `#414`–`#425` merge commits + `git show --stat f3548f0` + `git diff --name-status fa80f90..f3548f0` + scoped `git diff` → exit `0`
  - `gh pr view` for PRs `#414`, `#415`, `#416`, `#418`, `#421`, `#422`, `#424`, `#425`, `#426` and `gh api repos/uptonke/my-asset/actions/runs/<id>` for all 17 referenced runs + PR `#425` runs `51894592561` & `51894592607` → exit `0`
  - `PYTHONDONTWRITEBYTECODE=1 python3 scripts/dev_governance_v109.py` → exit `0` (`DEV_GOVERNANCE_OK skills=12 workstreams=31 issues=6 preservation_bases=1`)
  - `PYTHONDONTWRITEBYTECODE=1 python3 - <<'PY'` `validate_preservation_v3(..., strict_migration=True)` vs `86f54f0` and `fa80f90` → exit `0` (`STRICT_MIGRATION_OK` for both)
  - `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_bayes_*.py' -v` → exit `0` (`Ran 40 tests in 2.387s — OK`)
  - `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_stat_probability_calibration.py' -v` → exit `0` (`Ran 11 tests in 0.366s — OK`)
  - `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_agent_stat_integration.py' -v` → exit `0` (`Ran 5 tests in 0.028s — OK`)
  - `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_dev_governance_v109.py' -v` → exit `0` (`Ran 23 tests in 1.589s — OK`)
  - `PYTHONDONTWRITEBYTECODE=1 python3 scripts/dev_architecture_v110.py --check` → exit `0` (`DEV_ARCH_CACHE_OK`)
  - `rg -n 'tabpfn|priorlabs|huggingface|urllib|requests|http\.client|socket|subprocess|os\.system|eval\(|exec\(|pickle' scripts/bayes_*.py` → only docstrings and `evaluate_tabpfn_admission` matches in `scripts/bayes_tabpfn_challenger.py` (zero imports/calls).
  - Adversarial in-memory Python probe scripts (`- <<'PY'`, `PYTHONDONTWRITEBYTECODE=1`, stdlib only) → exit `0` (hash/benchmark reconciliation + probes `A`–`H`).

---

## 2. Executive Verdict

**`CONDITIONAL_GO_OFFLINE_ONLY`**

- **0 `BLOCKER`, 1 `HIGH`, 6 `MEDIUM`, 5 `LOW`.**
- Core offline point-in-time math and isolation boundaries hold across `BAYES 0.1–0.6`: no look-ahead leakage was found in sequential updating, forward-only HMM filtering, train-only scaler fitting, or dev/holdout fitting separation; all 6 `PROTOCOL_HASH` digests and every metric in the 10-event toy benchmark reproduce cleanly; `BAYES 0.5` fails closed with zero `tabpfn`/network imports; and `BAYES 0.7` currently outputs `INSUFFICIENT_EVIDENCE` on the 10-event toy stream.
- However, **`BY-01` (`HIGH`)** allows `BAYES 0.7` `_derive_conclusion` to emit `OFFLINE_SCREENING_CANDIDATE_ONLY` on a `>= 200`-block cohort even when `DRIFT_DETECTED`, `FAIL_LEAKAGE_DETECTED`, `sample_parity.all_matched == False`, or `INSUFFICIENT_DATA` sensitivity/drift statuses occur. Fix `BY-01`–`BY-06` before relying on `BAYES 0.7` screening decisions on `>= 200`-block cohorts or preparing any `bayes-v1.0.0` tag.
- **Explicit boundary reminder:** This AI-assisted read-only offline audit is **NOT** human independent review sign-off, **NOT** `bayes-v1.0.0` tag/release approval, **NOT** real-data authorization, and **NOT** production/execution/ledger authority. All PRs `#414`–`#426` have `reviewsCount: 0` on GitHub.

---

## 3. Audited PR Lineage & Verified CI Evidence

| PR | Head SHA | Merge SHA | Merged (UTC) | GitHub Reviews | Verified CI Runs (`run_attempt=1`, `success`) |
|---|---|---|---|---|---|
| `#414` (`BAYES 0.1`) | `3e6368d042fb91c04b99a9996b08da767cfd39b0` | `0024bec5b34aeea821dbb39bbe0b8e7a03330255` | `2026-12-26T01:04:14Z` | `0` | VG `51874636034`, VPA `51874636000` |
| `#415` (`BAYES 0.2` draft) | `c17adc81798a3868ef88871ffe1fee18a72fa2d8` | `3f80b4512e64ed1cfba3423ce5387f5e7dbef7dd` | `2026-12-26T01:38:12Z` | `0` | VG `51874992519` |
| `#416` (`BAYES 0.2`) | `ae77ab042b33783898dba4188eed1bd8dbbfdfd9` | `642203b40b607c39b45263efc75696117948219b` | `2026-12-26T01:45:24Z` | `0` | VG `51879027724`, VPA `51879027679` |
| `#418` (`BAYES 0.3`) | `0d1430d3df23ec212b3c930d3a48f60955ee07f0` | `262ef91c180a8a7b69024f4fcb8c04c1b2accc4b` | `2026-12-26T02:45:16Z` | `0` | VG `51879727914`, VPA `51879727892` |
| `#421` (`BAYES 0.4`) | `6e2d3f4e7bc166587e23487c6b2cfeeb43c9b6b9` | `773be865960ab0b4f897ceac53068795dd29c3c3` | `2026-12-26T02:51:20Z` | `0` | VG `51886187616`, VPA `51886187605` |
| `#422` (`BAYES 0.5`) | `c5d60a1e14027b3750dabaef8a9b5c12a27d36fe` | `0602c7519448941ffb58886a8a6234e6786e581d` | `2026-12-26T03:05:58Z` | `0` | VG `51886800456`, VPA `51886800537` |
| `#424` (`BAYES 0.6`) | `6411d762d9361392665f1c1c160e59cab0a0f260` | `84725daf7b96c242fa75dba8a94894f4ca675e1a` | `2026-12-26T04:00:59Z` | `0` | VG `51893342756`, VPA `51893342786` |
| `#425` (`BAYES 0.7/1.0`) | `d669f54bbfdeff7a961d32124cbe1558b6f61f46` | `86f54f06ca51f840173914e75933b17f497e8b21` | `2026-12-26T04:50:33Z` | `0` | VG `51894592561`, VPA `51894592607` |
| `#426` (`HANDOFF` archive) | `ef486588478766b1820405de47f6eb541e500c5c` | `f3548f0deadc4a5414d54d7e492d4fb5643cc31b` | `2026-12-26T05:12:52Z` | `0` | VG `51899428174` |

*(Predecessor runs `51871453580`, `51871975178`, `51871975186` for `#412`/`#413` were also confirmed `completed`, `success`, `run_attempt=1`.)*

---

## 4. Findings Table (Sorted by Severity)

| ID | Severity | Module & `file:line` | Reproducible trigger / probe | Observed vs Expected | Minimal fix |
|---|---|---|---|---|---|
| `BY-01` | `HIGH` | `BAYES 0.7` `scripts/bayes_evaluation_report.py:136-154`, `213-214` | Probes `A1`, `A2`, `A8`, and end-to-end `B4_E2E` (205 non-overlapping weekly events, holdout `y=0` triggering `DRIFT_DETECTED` `['BASE_RATE_SHIFT']`). | **Observed:** `_derive_conclusion(b02_rep, wf_rep)` returns `OFFLINE_SCREENING_CANDIDATE_ONLY` despite `DRIFT_DETECTED` (contradicting comment on L148), `FAIL_LEAKAGE_DETECTED`, `INSUFFICIENT_DATA` sensitivity/drift, and without accepting `sample_parity` at all (`all_matched=False` ignored). **Expected:** Fail closed (`NO_IMPROVEMENT_RETAIN_BASELINE` or `BLOCKED_INTEGRITY_FAILURE` / `INSUFFICIENT_EVIDENCE`) on parity failure, leakage failure, drift detection, or missing sensitivity/drift diagnostics. | Pass `parity` into `_derive_conclusion`; fail closed if `not parity["all_matched"]`, any `future_perturbation_check["status"] == "FAIL_LEAKAGE_DETECTED"`, any `distribution_drift["drift_status"] == "DRIFT_DETECTED"`, or `prior_sensitivity["status"] != "CONSISTENT_ACROSS_PRIORS"`. Add 205-event negative tests. |
| `BY-02` | `MEDIUM` | `BAYES 0.2` `scripts/bayes_binned_calibration.py:532-542`, `711-744` | Probe `B4`: 205 non-overlapping events (`y = 0 if i%4!=0 else 1`, `p=0.72`), `kappa=2.0`, `sensitivity_kappas=[2.0, 50.0, 5000.0]`. | **Observed:** `stop_evaluation` runs before the sensitivity loop; `kappa=2.0` emits `CANDIDATE_MEETS_SCREENING_THRESHOLDS` (`reasons: []`) even though `kappa=5000.0` flips sign to `delta_brier=+0.019339` (`RETAIN_RAW_P`). **Expected:** Draft stop rule (c) (`BAYES_V020_PROTOCOL_DRAFT.md:92`) stops/retains raw `p` if improvement disappears across sensitivity `kappa` (and check multiplicity if screening). | Compute sensitivity rows first (or post-check on `primary_res["stop_evaluation"]`) and append `SENSITIVITY_SIGN_INCONSISTENT` when any sensitivity `kappa` flips sign (`>= 0.0`). |
| `BY-03` | `MEDIUM` | `BAYES 0.3` `scripts/bayes_model_averaging.py:452-477`, `494-516` | Probe `C1`: `E1` (`M1=0.0, y=1`), `E2` (`M2=1.0, y=0`), `E3` (`M1=0.6, M2=0.7, y=1`). | **Observed:** At `E3`, BMA returns `UNDEFINED_ALL_ZERO_LIKELIHOOD` (`weights=None`) and skips appending to `bma_ps`/`bma_ys`, while `equal_weight`, `score_combination`, `individual_models`, and `matched_event_ids` keep `E3` (`bma.n=2` vs `3` for all comparators; `bma.brier=0.78125` vs `eq.brier=0.415833`). **Expected:** Either report explicit common-event matched subsets where `bma` is defined alongside full `matched_event_count`, or flag `sample_mismatch_with_bma=True` so Brier comparisons aren't silently evaluated on different `n`. | Emit `common_defined_bma_metrics` (or include `matched_all_methods_event_ids` and explicit `n_excluded_all_zero_likelihood`) alongside `undefined_event_count`. |
| `BY-04` | `MEDIUM` | `BAYES 0.4` `scripts/bayes_regime_tail.py:101`, `264-270`, `348-377` | Probe `D1` (`row["calendar"]="NYSE_WRONG_CALENDAR"` vs `spec["calendar"]="SYN_TRADING"`); Probe `D2` (two observations with identical `cutoff`, swapping `event_id` order). | **Observed:** (`D1`) `calendar` mismatch is silently accepted (only `currency`, `horizon`, `source_id` checked). (`D2`) Same-cutoff events sort by `event_id` and apply the HMM transition matrix at `dt=0`; step 0 `STRESS` flips from `0.022058` to `0.986315` depending on ID naming. **Expected:** Reject `calendar` mismatch fail-closed; reject duplicate cutoffs (or explicitly group/aggregate simultaneous observations without applying a `dt=0` transition step). | Add `if row.get("calendar") != spec["calendar"]: raise ValueError("CALENDAR_MISMATCH")` (defaulting to reject missing `calendar` if contract requires it) and guard duplicate `cutoff_dt` unless explicit sub-step ordering is specified. |
| `BY-05` | `MEDIUM` | `BAYES 0.7` `scripts/bayes_evaluation_report.py:86-133` | Probe `A3` (unequal cohort counts `(2,2)` vs `(1,3)` and Briers `(0.1,0.3)` vs `(0.2,0.2)`) and Probe `G3` (`AS-04` interaction: `FEED_A`/`TWSE` + `FEED_B`/`NYSE`). | **Observed:** `_check_sample_parity` pools `(n, brier_sum)` by `model` across cohorts without matching cohort keys; `G3` prints `STAT cohorts=1`, `B02 cohorts=2`, `B03 cohorts=2`, yet `sample_parity.all_matched=True`, and `A3` masks cohort-level mismatches as `all_matched=True`. **Expected:** Reconcile parity per exact cohort key (or explicitly surface `cohort_count_mismatch` / `AS-04` divergence when `STAT` pools cohorts that `BAYES 0.2` separates). | Report `cohort_count_stat` vs `cohort_count_bayes_02` and reconcile per `(protocol_hash, event_definition_hash, horizon, currency, calendar, source_id)` once `AS-04` aligns (until then, flag `cohort_grouping_parity=False`). |
| `BY-06` | `MEDIUM` | `BAYES 0.7` `scripts/bayes_evaluation_report.py:67-83` | Probe `A4`: `failed_trials=[{"trial_id":"T_NAN","outcome":"FAILED","brier":math.nan,"bss":math.inf,"flag":True,"score":-999}]`. | **Observed:** Accepted verbatim via Python API (`NaN`/`Inf` caught only at CLI `json.dumps(..., allow_nan=False)`; `bool` and out-of-range `brier` never caught). **Expected:** Reject non-finite floats (`NaN`/`±Inf`) and invalid numeric types (`bool`) in `failed_trials` at validation time. | Recursively reject non-finite floats (and validate optional `brier` as finite `[0,1]` non-`bool`, `bss` as finite non-`bool`) inside `_validate_failed_trials`. |
| `BY-07` | `MEDIUM` | `BAYES 0.5` `scripts/bayes_tabpfn_challenger.py:66-73`, `115-137` | Probe `E1` (`TabPFNv2` with `sample_features=999999`); Probe `E4` (`package_version="0.0.1-unverified"`, `license_id="COMMERCIAL_PROHIBITED"`, `weight_filename="evil.bin"`). | **Observed:** Both return `ADMITTED_OFFLINE_SANDBOX_ONLY`. `LOCAL_MODEL_LIMITS[model]["features"]` is never enforced, and `owner_explicit_approval` is not bound to an approved version/SHA-256 (`BAYES_V050_TABPFN_AUDIT.md:36`). **Expected:** Enforce feature ceiling and exact approval binding (`approved_weight_sha256 == weight_sha256`, `approved_model_version == model_version`, non-empty `license_id`/`package_version`). | Validate `sample_features` (`int >= 1` and `<= limits["features"]`), require `approved_weight_sha256 == weight_sha256` & `approved_model_version == model_version`, and check `package_version`/`weight_filename`/`license_id` format. |
| `BY-08` | `LOW` | `BAYES 0.2` `scripts/bayes_binned_calibration.py:257-285`, `629-632` | Probes `B1`, `B2`, `B3`, `B02_CONST_NEG`. | **Observed:** (a) L282 comment says `# Centered bootstrap null diagnostic` but computes uncentered `2*min(P(draws>=0), P(draws<=0))` (`p=0.0` for constant `+0.05`/`-0.01` deltas); (b) `block_length_days` slices sorted observed cutoff dates by index rather than calendar days (`timedelta`/date gaps unused; 5 weekly dates span 28+ days); (c) `sensitivity_kappas=[]` is accepted silently. **Expected:** Accurate comment/label, documented index-block semantics (or calendar-date bucketing), and reject empty `sensitivity_kappas`. | Update comment/field doc (or implement centered null `v - obs_delta`), rename/clarify `block_length_dates` in a versioned update, and reject `len(sens_list) == 0`. |
| `BY-09` | `LOW` | `BAYES 0.6` `scripts/bayes_walk_forward.py:100-102`, `192-206`, `305-308`, `473-519`, `521-557` | Probes `F1_ZERO_PSI_HALF_MASS_SHIFT`, `F3`, `F6`. | **Observed:** (a) Unnormalized `PSI_SHARED_POSITIVE_SUPPORT` returns `0.0` when 50% of holdout mass shifts to an unseen bin (though `BIN_SUPPORT_MISMATCH` still triggers `DRIFT_DETECTED`); (b) `EXPANDING` validates `train_window_size` (`99`) but never uses it as a warm-up (`train_n_used` starts at `0`); (c) `prior_sensitivity` evaluates only `holdout_deltas` (ignoring dev flips); (d) `future_perturbation_check` mutates only the single final resolved event (`resolved_preds[-1]`). | Document partial-sum PSI or add `shared_mass_fraction` (`dev`/`holdout`); document/enforce warm-up or make `train_window_size` optional in `EXPANDING`; also perturb an earlier boundary/holdout event in `future_perturbation_check` and report `dev_sign_consistent`. |
| `BY-10` | `LOW` | `BAYES 0.7` `scripts/bayes_evaluation_report.py:167`, `173-211`, `223`, `230` | Probes `A5`, `A6`, `A7`. | **Observed:** (a) When `baseline_p_fixed=None`, `STAT` silently uses `p_ref=0.5` (`BSS=0.11656`) while `BAYES 0.2/0.3/0.6` suppress `BSS` (`UNDEFINED`); (b) top-level `as_of` returns raw `2026-12-01T14:00:00+08:00` while sub-reports normalize to `2026-12-01T06:00:00Z`; (c) Python API allows `is_synthetic=False` (`real_data_evaluated=True`) despite `PROTOCOL_CORE["real_data_authorized"]=False`. | Mirror `as_of_iso` from `stat_rep["as_of"]`; suppress/flag `STAT` BSS when `baseline_p_fixed is None` (or require `baseline_p_fixed` explicitly); guard `is_synthetic=False` with explicit error unless authorized. |
| `BY-11` | `LOW` | `BAYES 0.5` `scripts/bayes_tabpfn_challenger.py:236`, `355-356` | Probe `E3`: `challenger_source="REAL_TABPFN_WEIGHTS_VERIFIED"`. | **Observed:** Accepts any string verbatim while hardcoding `real_weights_executed=False`. | Restrict `challenger_source` to an explicit enum or validate non-`SYNTHETIC_MOCK_CHALLENGER` requires verified execution receipt. |
| `BY-12` | `LOW` | Docs `docs/development/BAYES_V070_V100_RESEARCH_REPORT.md:139` | Compare PR `#425` (`86f54f0`) vs `HEAD` (`f3548f0`) `HANDOFF.json`. | **Observed:** Report states `47 / 50` workstreams (`46192` bytes, accurate at PR `#425` merge); post-PR `#426` `HEAD` (`f3548f0`) is `31 / 50` (`31789` bytes, sealed shards `28` + `16`). | Snapshot drift only (expected because `#426` merged after `#425`); no rewrite required unless refreshed in a follow-up docs PR. |

*(Open `LOW` items `AS-03`–`AS-07` from `docs/development/AGENT_STAT_INDEPENDENT_REVIEW_202612.md` remain unchanged: `STAT` and `AGENT` files were untouched across PRs `#414`–`#426`. `BAYES 0.2/0.3/0.6` correctly bind to `stat.sha256_hex` (`ensure_ascii=True`, unaffected by `AS-03` internally) and isolate `calendar`+`source_id` (`AS-04`), though `AS-04` interacts with `BY-05` pooling in `BAYES 0.7`.)*

---

## 5. Checklist Matrix

| # | Audit area | Status | Exact evidence |
|---|---|---|---|
| 1a | Zero unintended changes to `ECON`, `forecast.v1`, `STAT`, `PERF`, `AOS`, frontend, `requirements*.txt`, workflow triggers/perms/secrets | `PASS` | `git diff fa80f90..f3548f0`: `BAYES` PRs touched only `scripts/bayes_*.py`, `tests/test_bayes_*.py`, `docs/development/BAYES_*.md`, `HANDOFF*.json`, and added 7 offline test steps (`+21` lines) in `.github/workflows/validation-gate.yml.yml`. HQ changes came from unrelated merged PRs `#417` and `#420`. |
| 1b | `PROTOCOL_HASH` binding vs report & frozen doc | `PASS` | All 6 `PROTOCOL_HASH` values and `BAYES_V020_PROTOCOL_FROZEN.md` match `sha256_hex(PROTOCOL_CORE)` verbatim (Section 6). |
| 1c | PR `#414`–`#426` merge SHAs & CI run IDs | `PASS` | Verified via `gh pr view` and `gh api`: all 17 runs referenced in report/`HANDOFF` + PR `#425` VG `51894592561` & VPA `51894592607` + PR `#426` VG `51899428174` completed `success`, `run_attempt=1`, matching exact `head_sha`. All PRs have `0` GitHub reviews. |
| 1d | `HANDOFF.json` preservation & `strict_migration=True` (PR `#426`) | `PASS` | `DEV_GOVERNANCE_OK skills=12 workstreams=31 issues=6 preservation_bases=1`; `validate_preservation_v3(..., strict_migration=True)` passed against both `86f54f0` and `fa80f90`; sealed shards verified (`28` + `16` rows). |
| 2a | `BAYES 0.1` Beta–Bernoulli updating & input guards | `PASS` | Pure count function handles `0/0` (`PRIOR_ONLY`), rejects `bool`/float/`NaN`/`Inf`/negative/`s>n`/overflow, no default prior; caller PIT responsibility explicitly documented. |
| 2b | `BAYES 0.2` PIT, overlap purge, frozen hash, bootstrap & stop rules | `GAP` | Strict `observed_at < cutoff` & `target_at < cutoff`, version-aware lookup, and hash binding pass. Gaps: `BY-02` (`stop_evaluation` ignores sensitivity sign flips) and `BY-08` (uncentered bootstrap comment, index-based blocks, empty `sensitivity_kappas`). |
| 2c | `BAYES 0.3` exact BMA vs score combination, stability, common-event intersection | `GAP` | Log-sum-exp, `log1p(-p)`, zero-likelihood elimination (`C2`: `n=5000`, `p=1e-300`, `eta=1e308`), `PRIOR_ONLY`, no `ABSTAIN` fill, and `t`/`t+1` mutation invariance (`C4`) pass. Gap: `BY-03` (`UNDEFINED_ALL_ZERO_LIKELIHOOD` drops event from `bma` metrics only). |
| 2d | `BAYES 0.4` forward-only HMM, missing signal `!= 0`, rare-tail guard | `GAP` | Zero backward pass; `t+1` shock leaves step `0` byte-identical (`D4`); missing signal differs from `0.0` (`0.684133` vs `0.163470`, `D6`); `INSUFFICIENT_TAIL_EVENTS` enforced. Gaps: `BY-04` (`calendar` mismatch accepted; same-cutoff ID-order-dependent `dt=0` transition). |
| 2e | `BAYES 0.5` TabPFN fail-closed gate, zero deps/egress, matched splits | `GAP` | Empty manifest blocked; `is True`/`is False` defeats `1`/`0` (`E2`); zero `tabpfn`/network imports; overlap purge & train-only scaler enforced. Gaps: `BY-07` (`features` ceiling & approval binding missing) and `BY-11` (`challenger_source` free-text). |
| 2f | `BAYES 0.6` walk-forward separation, holdout invariance, sensitivity, drift | `PASS` *(with `LOW` gaps)* | Holdout flip `E07..E10` leaves dev predictions byte-identical (`max_abs_diff == 0.0`, `F2`); single `E07` flip updates `E09` forward-only (`0.653846` vs `0.576923`); boundary `p=0, y=1` retains `INFINITE` Log Loss (`F5`). Minor gaps in `BY-09`. |
| 2g | `BAYES 0.7 / 1.0` unified stream, parity & conclusion logic | `FAIL` | Same raw `forecast.v1` stream passed & handoff rows rejected, **but** `BY-01` (`_derive_conclusion` blind spots on `MEETS_MIN_BLOCKS`), `BY-05` (cross-cohort parity pooling), and `BY-06` (`failed_trials` unvalidated extra fields) fail strict fail-closed governance. |
| 3a | Numeric/contract adversarial probes (`NaN`, `Inf`, `bool`, dup keys, out-of-range `p`, boundary `p∈{0,1}`, naive ISO, unsorted, dup IDs) | `PASS` *(except `BY-06`)* | Probe `H` & `B5`/`B6`: `loads_strict_json`, `_require_prob`, `_require_binary_y`, `_parse_iso_utc`, `b01`/`b02`/`b03`/`b04`/`b05`/`b06` reject invalid tokens, `bool`, naive timestamps, out-of-range `p`, conflicting duplicates; unsorted events yield identical JSON (`B5`); boundary Log Loss stays `INFINITE`. Exception: `BY-06` in `failed_trials`. |
| 3b | Benchmark table & JSON serialization reconciliation | `PASS` | Exact match on every printed metric in `BAYES_V070_V100_RESEARCH_REPORT.md` Sections 4.1–4.3; `json.dumps(..., sort_keys=True, ensure_ascii=True, allow_nan=False)` deterministic (`len=164893`). |
| 4 | Offline regression suite & test adequacy | `GAP` | All `79` unit/integration tests + `DEV_ARCH_CACHE_OK` pass. Untested branches identified: `BAYES 0.7` `MEETS_MIN_BLOCKS`/`DRIFT_DETECTED`/`all_matched=False`/`FAIL_LEAKAGE_DETECTED`/`baseline_p_fixed=None`/`NaN` in `failed_trials`; `BAYES 0.2` sensitivity sign-flip stop & calendar-gap bootstrap; `BAYES 0.3` `UNDEFINED_ALL_ZERO_LIKELIHOOD` inside replay; `BAYES 0.4` `calendar`/same-cutoff/`hide_post_as_of_outcomes`; `BAYES 0.5` `features` limit & SHA-256 binding; `BAYES 0.6` intermediate-event perturbation witness & `EXPANDING` warm-up. |

---

## 6. Benchmark & Hash Reconciliation

### `PROTOCOL_HASH` Digests (exact match across all modules & docs)

| Module | File | Actual == `sha256_hex(PROTOCOL_CORE)` == Report | Hash |
|---|---|---|---|
| `BAYES 0.2` | `scripts/bayes_binned_calibration.py` | `PASS` (also matches `BAYES_V020_PROTOCOL_FROZEN.md`) | `92877a28534904576fd1e6e0401404090f0b9968423a4f91c63c4b70311d5e95` |
| `BAYES 0.3` | `scripts/bayes_model_averaging.py` | `PASS` | `736c895eafc4efa2d63b1fb3b85497627dd7ffd859602a91fcbf51c7913419f6` |
| `BAYES 0.4` | `scripts/bayes_regime_tail.py` | `PASS` | `ecc17a0b890dcfc3fa6f32c5496b98d25c7043e1217df78766519981269123ed` |
| `BAYES 0.5` | `scripts/bayes_tabpfn_challenger.py` | `PASS` | `df0d5d0d2d2a960ab5c869c6072f5ba2586d5d25077a1471e4d7f22d1b856cc6` |
| `BAYES 0.6` | `scripts/bayes_walk_forward.py` | `PASS` | `e69a4d157912381b4d102f2779facc505806a7089921b1993c8e9d36781dd29c` |
| `BAYES 0.7 / 1.0` | `scripts/bayes_evaluation_report.py` | `PASS` | `7a0df6d3d0b1e5686606a0f0bda7473fb27a89938591c1ddc1d84c0a3ea686ff` |

### `BAYES 0.7/1.0` Synthetic Benchmark (`_build_multi_model_stream()`, `bootstrap_resamples=2000`, `baseline_p_fixed=0.5`)

- **Overall:** `conclusion = INSUFFICIENT_EVIDENCE`, `sample_parity.all_matched = true` (`M1`: `0.22086 == 0.22086`, `M2`: `0.20249999999999999 == 0.20249999999999999`) — **delta `0.0`**.
- **Section 4.1 (`M1` / `M2`):** Every rounded value matches report exactly (`delta = 0.0` at 6 dp / 4 dp):
  - `M1`: `cov=1.0 (10, rej=1, abst=0)`, raw `0.220860 / 0.116560 / 0.606698 / ece=0.378000 / SEPARATION_DETECTED`, B02 `0.179825 / 0.280698 / 0.504307 / Δ=-0.041035 / CI [-0.068290, -0.013779] / p=0.0 / RETAIN_RAW_P`, B06 dev `-0.011863 (n=6)` hold `-0.031355 (n=4)` `PASS_INVARIANT (0.0)` `PRIOR_SENSITIVE (range=0.153541)` `NO_MATERIAL_DRIFT_DETECTED (|Δrate|=0.1667, PSI=0.1155)`.
  - `M2`: `cov=0.9 (9, rej=0, abst=1)`, raw `0.202500 / 0.190000 / 0.597837 / ece=0.450000 / SEPARATION_DETECTED`, B02 `0.148233 / 0.407067 / 0.484132 / Δ=-0.054267 / CI [-0.080099, -0.028435] / p=0.0 / RETAIN_RAW_P`, B06 dev `-0.030593 (n=5)` hold `-0.058911 (n=4)` `PASS_INVARIANT (0.0)` `CONSISTENT_ACROSS_PRIORS (range=0.126230)` `DRIFT_DETECTED (BASE_RATE_SHIFT, PSI_EXCEEDED; |Δrate|=0.3000, PSI=0.4159)`.
- **Section 4.2 (`BAYES 0.3`, `matched_event_count=9`, `E04` excluded):** Exact match (`equal_weight: 0.174075/0.303700/0.530942/0.395000`, `M1: 0.187800/0.248800/0.532668/0.340000`, `bma: 0.189161/0.243356/0.560541/0.253501`, `score_combination: 0.195092/0.219631/0.574311/0.240600`, `M2: 0.202500/0.190000/0.597837/0.450000`).
- **Section 4.3 (`TRIAL_WORSE_THAN_BASELINE`):** `score_binary_predictions([0.6, 0.6], [1, 0], reference_probability=0.5)` → `brier=0.26`, `bss=-0.040000000000000036` (matches `-0.04` within `1e-12`).

---

## 7. Missing / Unverified Evidence & Recommended Next PRs

### Unverified / out-of-scope
- **Human independent review:** none performed (`reviewsCount: 0` on PRs `#414`–`#426`).
- **Real/private market data, prospective cohorts, multi-period rebalancing, transaction costs, and statistical power:** `NOT_AUTHORIZED` / `NOT_EVALUATED`.
- **TabPFN upstream claims** (PyPI `tabpfn==10.5.0`, license terms, weight checksums, hardware caps in `BAYES_V050_TABPFN_AUDIT.md`): external primary sources were **not** re-fetched under the strict offline no-external-API constraint (`UNVERIFIED` here).
- **Local `bayes` runtime on `200+` real non-overlapping blocks:** untested except synthetic probe `B4`/`B4_E2E`.

### Recommended follow-up PRs (minimal, prioritized)
1. **PR-A (`fix(bayes): harden BAYES 0.7 conclusion, parity and failed_trials guards`)** — Fixes `BY-01`, `BY-05`, `BY-06`, `BY-10`, plus adds 205-event negative tests (`DRIFT_DETECTED`, `FAIL_LEAKAGE_DETECTED`, `sample_parity.all_matched=False`, `INSUFFICIENT_DATA`, `NaN`/`bool` in `failed_trials`, `baseline_p_fixed=None`).
2. **PR-B (`fix(bayes): align BAYES 0.2 stop rule, BAYES 0.3 all-zero subset & BAYES 0.4 calendar/same-cutoff`)** — Fixes `BY-02`, `BY-03`, `BY-04`, `BY-08` (versioning `PROTOCOL_CORE` / new hash if frozen `BAYES 0.2` semantics change — never mutate `BAYES_V020_PROTOCOL_FROZEN.md` digest in place), with RED → GREEN regression witnesses.
3. **PR-C (`fix(bayes): tighten BAYES 0.5 feature/approval gate & BAYES 0.6 perturbation/PSI diagnostics`)** — Fixes `BY-07`, `BY-09`, `BY-11`, and adds unit tests for intermediate-event perturbation, `features` ceiling, and SHA-256 approval binding.
4. **Governance PR (separate, owner-led):** Fix open `AS-03`/`AS-04` before multi-source non-ASCII cohorts, complete human independent review, and only then consider any `bayes-v1.0.0` tag decision.

---

## 8. Rollback

No repository files were modified by this audit. No rollback is required.
