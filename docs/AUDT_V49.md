# AUDT 4.9.1–4.9.4
Read-only diagnostic under actual_portfolio_audit.valuation_reconciliation.
- 4.9.1: pair original P&L endpoints with valid automated PIT captures.
- 4.9.2: arithmetic quantity, native price, FX, cash and rounding bridge; mismatched holdings remain unallocated.
- 4.9.3: replay exact captured quote dates from the current historical vendor series; missing dates fail closed.
- 4.9.4: same-pair before/after residual and original materiality threshold; never upgrade original quality gate. Correct quality regression benchmark scope to actual gate lane.
No broker certification, trade permission, historical NAV or ledger mutation. Only captured pairs are eligible; legacy endpoints are not reconstructed as PIT evidence. UI presentation is separate.
