# DB 1.3.1 / 1.3.3a — egress baseline and conservative projections

Run the SQL baseline privately. Repeat the DB 1.2 edge log aggregation over
identical-length windows; report content-length coverage, request counts, and
observed bytes separately. The observed subset is not total billed traffic.
Compare Supabase Usage cached/uncached metrics privately. Do not publish live
portfolio sizes, identifiers, payloads or private logs in this public repository.

The initial audited changes remove unused full-row reads from daily correlation,
daily holdings processing, verified NAV capture and the private counterfactual
publisher. NAV and counterfactual consumers use only ledger/history; parse_inputs
reads those fields. Preserve original table/filter/ordering, validation,
CAS and write semantics. The general fetch_portfolio_row defaults to full-row
read for all existing research consumers. The legacy root helper is unchanged.

This is not a chunk cache. Keep per-report hash verification and freshness/CAS
checks for ECON, MC and AGENT intact; do not share report bodies via Actions
cache/artifacts or persist them in browser storage. The current browser already
has on-demand ECON detail with a request epoch guard. Its initial parent load
still requires a dependency inventory before narrowing; do not remove fields
needed by cloud hydration, UI or writes. Future work: session-bound report
identity/deduplication and selective readback; safe logical-byte counters;
same-window metered Egress and consumer parity. This change makes no claim
about measured post-deployment savings or numeric replay.

Run python -m unittest discover -s tests -p test_db_egress_projection_v131.py
and existing NAV/counterfactual regression suites. No new schedules, SQL schema
changes, data deletion or financial parameter changes. Avoid triggering full
research rebuild solely to measure traffic.
