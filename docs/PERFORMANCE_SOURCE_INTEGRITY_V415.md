# Actual Portfolio Management v4.1.5 — Performance Source Integrity

## Deployment order
1. Review/merge the PR after CI. Run `sql/performance_source_integrity_v415.sql` once in Supabase SQL Editor (requires existing v2.7 attribution migration). The new Jensen publisher requires this RPC; before migration, refresh fails safely rather than overwriting the old data.
2. Run Update Portfolio Holdings (includes Jensen refresh), and Update Private Performance Attribution if needed. Reload the browser. No raw NAV/ledger writes or historical backfill.
3. For the cleaned 35 NAVs (2026-04-11 to 2026-11-28), rolling 12M must be N/A. Jensen may have enough aligned observations for the existing 26 minimum; verify actual n, do not expect a particular value. XIRR with multiple sign changes remains N/A.

## Source integrity
The existing before-update trigger invalidates private attribution on source/policy changes, and now removes only Jensen alpha_regression on any ledger/history JSON change. The new service-role-only CAS RPC compares complete original JSON source and atomically patches only the Jensen key, preserving other chaos_meta keys at publication. No stale-cache fallback. The frontend compares an ordered normalized manifest of every NAV date/value and ledger date/type/flow, including same-count edits, and refuses old schema or stale_cache. This projection checks return inputs, not every metadata field; full JSON changes are handled by the database trigger/CAS. Other legacy writers are not redesigned; a reintroduced incompatible cache is hidden by the frontend. Private manifest stays in existing private chaos_meta.

Rolling return requires a contiguous observed 365–373 day span, >=40 intervals, no interval >14 days, latest card must end at latest recorded NAV. These are conservative engineering thresholds, not user policy. No 330-day proxy called 12M. Jensen model itself retains the existing 26 aligned period minimum, common USD numeraire and HAC conventions.

Frontend XIRR uses sorted, netted dated cash flows, ACT/365, one sign variation, bounded log-rate bracket and XNPV residual <= NT$0.02, mirroring backend v4.1.4. Ambiguous sign patterns withheld; no claim that multiple roots exist. Filtered frontend windows may differ from the backend report windows. Short-window annualization labeled. Canonical JS source and runtime identical. No formal benchmark or optimizer change.
