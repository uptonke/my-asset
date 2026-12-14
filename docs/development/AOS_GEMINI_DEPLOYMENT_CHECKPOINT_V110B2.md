# AOS 1.1.0b.2 — Disabled deployment checkpoint

2026-12-14. Reviewed source bfaa52a2ad0f53e6bbfeb4fc8fa5524ab702f101; inspected main f269a0344d4f4467c7e18ba8b7896e44545dfd62. PR 284 merged, exact candidate 562eaa22c35f923938bc2a9c0489f29c97327843, [Validation Gate 49209552351](https://github.com/uptonke/my-asset/actions/runs/49209552351) PASS. Only documentation differs from reviewed source; install SQL, metadata query and both Edge files compared byte-for-byte. Prior independent review and all findings retained; no review repeated. Owner separately authorized disabled deployment and confirmed configuration; actual runtime flag/model not independently checked. No private authorization payload, project identifiers, raw catalog/logs, credentials or receipts in this record.

## Operations and observed results

- Fresh read-only production preflight: healthy project, PostgreSQL 17.6, expected roles/schema access, no AOS objects or endpoint; no conflict. Existing AGENT active.
- Applied exact reviewed transactional SQL using Supabase migration operation, success reported. No seeded approval, no change to existing financial or AGENT tables. Readback independently confirmed all eight metadata booleans true and server major 17. First local result parser failed; repeated read-only query successfully inspected, no repeated migration.
- M-04 catalog supplement: table/functions owned by postgres; zero RLS policies intentional; anon/authenticated non-superuser, no bypass, no create role/db; service_role non-superuser, BYPASSRLS, no create role/db. All three function bodies matched reviewed SQL, SECURITY INVOKER and empty search_path; trigger definition matched expected BEFORE UPDATE row-level transition guard. Security advisors returned AOS-specific INFO rls_enabled_no_policy ([lint 0008](https://supabase.com/docs/guides/database/database-linter?lint=0008_rls_enabled_no_policy)), expected for deny-by-default table with service-only access; no AOS-specific warning/error observed. No claim of project-wide security clearance.
- Deployed only aos-gemini-planner-v110b, version 1 ACTIVE, verify_jwt=true. Independent metadata/source readback matched both reviewed files exactly. Other four existing function versions/config unchanged. Post-deploy approval count zero. No secret changes, no key values accessed, no invocation of Gemini or Gateway, no financial data transfer, no new scheduled job or release.
- Supabase changelog markdown still unavailable. Local authenticated owner session and invoke facility unavailable; actual runtime authentication, enable/model state and PostgREST reachability NOT verified. Owner confirmation is not machine readback. ACTIVE describes deployment state, not authorization to call provider; empty approval table independently prevents reviewed code from sending a request.

## Acceptance status

| Gate | Status |
| --- | --- |
| Disposable integration | PASS |
| Independent review | PASS_WITH_CONDITIONS |
| SQL install and catalog readback | PASS |
| Edge deployment and source readback | PASS |
| Owner prepare / disabled and unauthorized endpoint denials | PENDING |
| Actual PostgREST reachability | PENDING |
| Disabled production acceptance | NOT_COMPLETE |
| Live Gemini | NO_GO |
| Real financial data | NO_GO |

Next: using legitimate local owner session, POST prepare and confirm enabled=false, allowed configured model and exact digests; test unauthenticated/unauthorized and disabled denial without provider invocation; independently verify AOS PostgREST access boundary and empty slot. Do not expose session tokens or secrets. If runtime evidence missing or mismatched, keep disabled and stop. No retry or reset; do not remove records or alter AGENT. H-01/M-02 require canonical price/version/token and worst-case cost/provider controls before b.3 and separate one-shot spending authorization. M-03 receipt/billing reconciliation remains b.4. M-01 trusted service role boundary and L-01/L-02/L-03 hardening remain unchanged. M-04 partially evidenced by actual catalog/source readback, not closed until endpoint checks. No V100 release or later scope approval.

This checkpoint records observed operations in a docs-only PR; no code/config changes or independent review rerun. Private deployment evidence was inspected through connected tools; public GitHub CI links alone cannot independently prove production state. HANDOFF remains PENDING until all required checks complete.

## Owner runtime checkpoint — 2026-12-14

Inspected main b5792a1d04915097630c70d696ac7b39e8579087; PR 285 merged, [Validation Gate 49212678177](https://github.com/uptonke/my-asset/actions/runs/49212678177) passed at candidate 7fe97120eea5278699db846cb9a82a16512cf0db. Diff from independent review target remains documentation only. Owner supplied local PowerShell test results for legitimate password authentication and real production HTTP requests; these are owner-observed evidence, not independently replayed calls or signed receipts. No account information, session credentials or raw logs published.

| Check | Observed result |
| --- | --- |
| Owner authentication and prepare | Success; expected version/mode/model, max_output_tokens=512, enabled=false |
| Request and payload digests | Both matched independent recalculation from the reviewed public synthetic construction |
| Anonymous Gateway POST prepare | HTTP 401 |
| Anonymous table GET (limit=0) | HTTP 401 |
| Authenticated owner role table GET (limit=0) | HTTP 403 |
| Disabled probe with random nonexistent approval ID, after disabled prepare | HTTP 503 |
| Fresh production catalog readback | Eight boolean checks true, major 17, empty slot |
| Fresh Edge metadata and source readback | v1 ACTIVE, verify_jwt=true, both files identical |

The 503 status is consistent with disabled denial; exact response code DISABLED was not captured and generic 503 is not conclusive branch evidence. No valid approval seeded, no authorized provider call; empty slot confirmed after tests. Anonymous/authenticated table denial proves observed HTTP denial only, not positive service-role RPC reachability. No live non-owner valid-session rejection test, positive service-role PostgREST test, or exact disabled error body evidence. These remain pending; no secret exposure, new account or permission expansion to force verification. Prior PG16/17 disposable and reviewed-source controls remain valid. M-04 substantially evidenced but not fully closed. Production acceptance NOT_COMPLETE; live Gemini and real data NO_GO. H-01/M-02 remain paid-probe blockers. Next development may prepare offline cost/rate/token controls and a narrowly scoped server-side acceptance method; no change to production enable flag or approval row without separate authorization. No repeated manual owner tests needed unless relevant source/config changes or missing targeted evidence is collected. No release or additional provider authority.
