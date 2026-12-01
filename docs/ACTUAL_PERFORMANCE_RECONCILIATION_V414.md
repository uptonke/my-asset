# Actual Portfolio Management v4.1.1–4

## v4.1.1 residual localization
Recompute all observed adjacent NAV windows with the existing attribution engine. Reconstruct each date's known holdings with its same-date-or-earlier price convention and ledger-implied cash; retain missing marks, source and quote dates. Compare direct residual with the sum of compatible adjacent residuals; no linking across incomplete or failed intervals. The 12M-minus-YTD residual contrast is explicitly compared with a separately reconstructed subperiod; subtraction is not assumed additive. Compare available captured marks only when quantity basis agrees. Captured prior-day valuations and same-date reconstruction need not agree. Do not change source records.

## v4.1.2 recorded return measurement
Geometrically compound adjacent Modified Dietz observations; disclose exact dates, period count, interval lengths and invalid denominators. No invented NAVs, no skipping failed periods. Flow-free return is exact arithmetic on recorded NAV endpoints, not an independent audited return. Current date-only schema cannot establish the valuation immediately before/after external flows; exact flow-adjusted TWR unavailable. Existing frontend approximate TWR is not replaced in this release.

## v4.1.3 money weighted return
Independent backend XIRR uses initial recorded NAV as investor outflow, terminal NAV as inflow and signed external ledger flows on (start,end]. Same-day netting, ACT/365. Log-rate search restricted to [-log(1e6),log(1e6)], bracketed root and actual XNPV residual <= NT$0.02. One sign variation guarantees at most one root. Multiple sign changes do not prove multiple roots; scanned candidates not certified, tangential or out-of-range roots may be missed. Annualized XIRR and period equivalent separately; short-window annualization not a forecast. Not an independent broker audit, and not a measure of timing alpha.

## v4.1.4 capture continuity
Audit observed adjacent valid automated captures and their pair reconciliation; segment breaks on invalid/legacy intervening records, gap >7 days or failed pair. Existing Saturday schedule only assessed from first valid automated capture through latest recorded NAV. No inference about future scheduled runs or missing historical values. Snapshot failure reasons exposed.

No model, policy, schema, ledger, NAV or capture schedule changes. Separate private report object published via existing CAS. Existing research preserved. Synthetic CI fixtures; actual residual cause requires regenerated private report and independent broker evidence.
