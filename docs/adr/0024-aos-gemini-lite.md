# ADR 0024 — Manual Gemini Lite public planner

Proposed · Base e371401952736376d4c13d745e6de376066ddf0d

## Context and decision

The owner wants a small personal path to exercise a real model with one fixed public synthetic NAV planning request. Keep this candidate separate from the [1.1.0b.7 diagnostic gateway](../development/AOS_GEMINI_HARDENING_V110B7.md), its disabled paid route, the personal pilot and the private holdings service. Existing release gates and decisions still apply to those paths.

The AOS CLI defaults to an offline preview. Its two remote actions target one Supabase function with JWT verification enabled. The function resolves the authenticated user through Supabase Auth and checks the non-anonymous owner. Only generate can contact Gemini, using the existing server-side `GEMINI_API_KEY` and a payload reconstructed from the existing public fixture. Accept one structured candidate from the pinned model. Recheck the binding, provider contract and plan in Python. No private inputs, browser access, tool dispatch, financial computation, persistence or automated retry.

## Limits, evidence and reversal

There is no Cloudflare, signing permit, SQL claim, receipt, billing reconciliation or cumulative cap in Lite. Each invocation can incur a charge, including when the caller loses the response. A matching digest establishes consistency only. Neither a successful Lite call nor its usage data grants a paid probe PASS, source verification or execution authority.

See [stage I](../development/HQ_AOS_LITE_ACCEPTANCE.zh-TW.md) for offline gates and hosted prerequisites. CI pending. Deployment, key changes and paid use require separate authorization. Revert this change to remove the candidate. The owner selected the existing AGENT key to avoid another secret. Provider quota and billing are shared. The AGENT proxy’s daily and monthly limits apply only to requests through that proxy. To stop Lite alone, disable the Lite function or restore its v1 bundle with its dedicated key absent. Keep the shared key in place. No migration.
