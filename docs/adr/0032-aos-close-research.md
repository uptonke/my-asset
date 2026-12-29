# ADR 0032 — Owner-only Taiwan close attribution

2026-12-28 · Proposed · Base c2917f145f74dcd3db4a4e93aceb4c21e0dc1ff8

## Decision

Weekly NAV marks cannot supply daily closes. Use the N-2 archives for today in Taipei and the preceding XTAI session. An owner-only GET RPC returns one published archive per request within a 14-day lookback. Verify its stored digest and replay all five sources against the manifest pin before fetching the ledger. These checks detect inconsistent stored evidence, but cannot authenticate a database that replaces both files and digests.

Use the latest automated v2 snapshot (at most seven days old) only to reconcile the ledger through its immutable cutoff. Rebuild Taiwan equity quantities from signed trades. Entries after the cutoff rely on the owner's current ledger. The normal holdings mode retains its 48-hour limit. Missing prices for nonzero positions, conflicting instrument identities, invalid sessions or a failed audit block the report.

CIO calculates ending value less opening value plus signed TWD buy/sell cash flows including booked costs. CRO calculates gross negative contributions and a simultaneous 1% fall in closing positions. The auditor independently reprices opening units and changes in units using rational arithmetic and checks every contribution and aggregate before display. Raw closes exclude corporate-action adjustments. Distributions, standalone expenses, deposits, withdrawals and other asset classes are excluded. This measures price and trading effects only.

## Activation and rollback

After separate approval apply sql/aos_tw_close_read_v1.sql to an N-2 database with the existing owner mapping. Follow [owner setup D and analysis E](../development/HQ_AOS_LITE_ACCEPTANCE.zh-TW.md) with:

    PYTHONPATH=scripts python3 -m aos.terminal_read "$HOME/aos-owner" --tw-close

Each of CIO, CRO and research audit needs both positions and transactions for research. The HQ holdings action in this session runs the close report instead of the regular holdings and alerts report. Only the private terminal displays results. No automatic grants, model, private storage, new schedule or browser payload. Restart without the flag to restore normal analysis. Revoke RPC execution from authenticated or drop public.aos_tw_close_v1(date) on authorized rollback. Keep N-2 data and grants intact.

## Acceptance

Synthetic tests cover the terminal, authorization, two market archives, closed positions, same-day trades, stale evidence and altered agent totals. PostgreSQL 16 and 17 disposable access checks run in Validation Gate. Live acceptance needs two consecutive published trading sessions, owner authentication, verified ledger and private display. Merge alone does not deploy SQL.
