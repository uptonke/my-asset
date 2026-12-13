# Technical debt review — DEV 1.0.10

Baseline acc9edf483fb46ddcd6702366cb453e806a1507c; this is a candidate list, not permission to delete or rewrite code.

| Priority | Observation | Proposed next action / acceptance |
| --- | --- | --- |
| P1 | Main HTML and canonical JS are large; multiple module boundaries share the same bundle. | Characterization tests and incremental extraction behind existing interfaces; preserve source/runtime parity and browser behavior. No bulk rewrite. |
| P1 | 41 workflow files at baseline, including reusable research dispatch and workflow_run chains. | Use inventory of triggers, local reusable calls, job needs and literal script/test mentions; inspect actual conditions, secrets, permissions and observed runs before changing routing. |
| P1 | Public backup and private research publication have distinct policy boundaries. | Separate authorized security review; no backup policy change or history rewrite. |
| P2 | Root update_stock_meta.py differs from scripts/update_stock_meta.py; existing workflow invokes the latter. | Inventory external callers, imports and behavior before consolidating. No deletion now. |
| P2 | Canonical source and served JS are identical intentionally; legacy fragments remain reference-only. | Keep both mirror files and existing build check. Review legacy callers before any cleanup. |
| P2 | Historical cleanup plans and architecture documentation can drift. | Re-run static inventory; never infer a safe deletion from zero observed inbound references. |
| P3 | Two tracked Python bytecode files at baseline despite ignore rules. | Remove only those generated files and enforce Git index cache check in CI. |

See [static inventory](../../scripts/dev_architecture_v110.py), [architecture index](ARCHITECTURE.md), [previous audit](../../data/repo_architecture/repo_architecture_audit_summary.md) and [historical cleanup plan](../DEAD_FILE_CLEANUP_PLAN.md).

Inventory command: `python scripts/dev_architecture_v110.py`. JSON includes observed workflow triggers, upstream names, reusable calls, job needs, literal file mentions, candidate local Python import edges, exact index blob duplicate groups and same-name differing blobs. Save locally if needed. It is not a complete dependency resolver: dynamic shell, JS, SQL, external calls and GitHub/Supabase runtime settings are not modeled. The tool performs no deletion and grants no authorization.
