# Actual Portfolio Management v4.5.1–3

## v4.5.1 NAV Bridge Attribution
For each existing matched BF interval, A0/A1 are recorded NAV, M0/M1 are the exact BF reconstructed endpoint marks, G=A-M, E is external net flow, W is time-weighted external flow, D=A0+W, H=M0+W, L=M1-M0-E and P is the existing BF event-date linked return. The identity is

    Actual Dietz - P = (G1-G0)/D + L*(1/D-1/H) + (L/H-P).

This splits endpoint gap movement, denominator effect, and linking-method effect, not causal provenance (e.g. FX vs broker cash). Both denominators must be positive and the identity must match the original bridge. Retain original return and TE. Use the same exact BF-matched Saturday weeks and original Carino link; all other effects must match, and the three new covariance TE contributions must sum to the old bridge TE on the identical sample. If one split fails, no reduced-sample split TE is displayed. Minimum 26 weeks unchanged. Arithmetic weekly mean effects grouped by asset class and bridge components help distinguish return drag from risk contribution, not linked total return.

## v4.5.2 Cash Flow Attribution
Per existing observed window, opening and closing ledger-implied cash, gross deposits/withdrawals, purchases/sales and explicitly classified income/expense, weighted external flow and actual Dietz capital base. Reconcile cash roll-forward and recorded P&L identities to NT$0.02. External cash flows contribute zero directly to P&L; timing weights affect the return denominator. Reuse existing conservative cash taxonomy. No inferred dividend, no duplicate embedded costs, no independently verified cash claim. Display linked-vs-single Dietz as methodology sensitivity, not causal timing skill.

## v4.5.3 Trading Decision Attribution
For each buy/sell in the retained observed window, record source date, signed quantity (existing reconciled split basis), signed TWD cash and execution-vs-close amount using exactly the legacy P&L mark convention. Sum only comparable fully decomposed tickers for identity tests; report exclusions and per-ticker errors. This amount includes price/FX timing, fees, taxes and fund settlement differences, not pure slippage. Separately, price-only TWD 7/28-calendar-day directional outcomes start at exact trade-session close, use calendar-valid endpoint marks, and stop at latest recorded NAV; no fund, subscription or unknown instrument timing scores. Negative sell-direction means price rose after selling. Report medians, positive-event fraction and coverage; no sums of overlapping hypothetical profits, no causal skill, benchmark-adjusted alpha, or trading advice. No new price downloads, schema or data changes, no NAV reconstruction or optimizer changes. No formal policy approval.

Deployment: merge after CI, rerun Update Private Performance Attribution, verify three sections, exact original BF sample and bridge identity. Private production results unknown before regeneration. Research thresholds, 7/28-day horizons and legacy vs strict mark conventions are engineering choices, not user-approved policy.
