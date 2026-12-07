# AGENT 1.0.1 / 1.1.0 — Evaluation and reliability

## 1.0.1
36 frozen synthetic microtasks, 24 development and 12 held-out labels: weight direction, cash-flow P&L, matched horizons, EVT uncertainty, governance, and injected instructions. Exact deterministic scoring checks decision, number, unit, evidence, and response shape. These microtasks are not an end-to-end evaluation of the existing CRO prose or a statistical claim about live financial accuracy. The held-out set is committed, not secret; do not tune against it. The offline self-check only checks fixture/scorer consistency.

Offline: `python scripts/benchmark_cro.py --split all`
Live: explicitly set GEMINI_API_KEY in the local environment; run `python scripts/benchmark_cro.py --live --model VERIFIED_MODEL_ID --split dev --max-calls 3 --budget-usd 0.10 --input-price INPUT_PRICE --output-price OUTPUT_PRICE` replacing model and price placeholders with verified provider values. No fallback or retries in benchmark. Explicit call cap, max output tokens, socket timeout and estimated budget; estimates are not guaranteed billing caps (thinking, provider billing, uncertain requests). Set provider-side quotas/billing controls separately. Stops on missing usage or error; no private portfolio data, output prose, or key saved. Compare same frozen task inputs, model/configuration and scorer. No live baseline collected by this PR. Actual production CRO prose evaluation and claim validation remain AGENT 1.2.

## 1.1.0
- Existing four model identifiers retained, not asserted live or current. Per-request 45 s, model-stage total 120 s, max four requests. 404 advances fallback, 429/5xx retry at most once for same model, fixed backoff; auth/invalid response/timeout/network stop. API timeout/cancel does not guarantee provider stopped or avoided billing.
- Single in-flight browser invocation; cancel before save; logout aborts. Preserve previous verified displayed result on failure. Do not clear it on generation start.
- Check authenticated session, cloud hydration, exact local input serialization and report reference before persistence. Existing CRO prose columns only. Update returning row plus separate readback verify text and timestamp. No automatic repeat of uncertain write. Same-page input checks are not a server CAS; cross-tab/multi-device races remain possible. Actual production RLS/column types require manual validation.
- Do not log provider bodies, prompts, keys, or generated text. Existing browser-stored key may still be read for compatibility; newly entered key is only used for the invocation and not written to localStorage. Pass key via header, not URL. Existing persisted key remains until user clears it; server-side credential isolation is a separate deployment design.
- No new execution, policy, optimizer, or ledger capability. Existing prompt unchanged and still free-form. Shape checks do NOT verify claims or protect against all injection. AGENT 1.2 deterministic evidence validation remains mandatory before treating output as verified analysis.
- Mock tests cover HTTP classification, retry limits, timeout, cancel, safe errors, response shape, readback and wiring; browser integration with actual auth/provider/database remains unverified. No paid calls or real writes in CI.

## Rollback
Revert runtime and cache-busting changes together; no DB migration. Reverting restores prior weaker request/persistence behavior. Keep offline benchmark and audit if desired. Do not merge PR #97 and this PR without checking shared source/bundle/index conflicts and rerunning all checks.
