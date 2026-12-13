# Domain glossary

Shared language for development. These definitions distinguish concepts; the actual implementation and module contracts determine formulas and eligibility.

| Term | Meaning / boundary |
| --- | --- |
| NAV | Net asset value; portfolio assets less liabilities, including applicable cash; not just securities market value. |
| Ledger | Recorded financial events; do not rewrite from an unapproved research reconstruction. |
| NAV bridge | Reconciliation of valuation or methodology differences; a bridge is not automatic permission to repair history. |
| TWR | Time-weighted return, chain-linked across external cash flows under the stated valuation convention. |
| MWR / XIRR | Money-weighted return, dependent on timing and size of external cash flows. |
| Modified Dietz | Cash-flow-weighted return approximation; distinguish from strict TWR and XIRR. |
| pp / bps | Percentage points / basis points; 1 pp = 100 bps. Distinguish relative percent changes. |
| Benchmark | Defined comparison series with currency, calendar and return convention. |
| Active return / TE | Return relative to benchmark / volatility of active return, on a common sample. |
| Jensen alpha / HAC | Regression intercept under the specified model / heteroskedasticity-and-autocorrelation-consistent inference. |
| VaR / ES | Loss quantile / expected tail loss under a stated horizon, confidence and sign convention. |
| PIT | Point-in-time: only information actually available by the relevant decision date; an as-of label alone is insufficient. |
| Vintage | Preserved observation or report version with recording time and source identity. |
| Anchor | Reference date/snapshot for a calculation or comparison; must match comparable receipts. |
| OOS / prospective | Out-of-sample evaluation / forward observation under a previously fixed protocol. Not interchangeable with overlapping historical sensitivity. |
| DSR / PBO / CSCV | Deflated Sharpe Ratio / probability of backtest overfitting / combinatorially symmetric cross-validation. Diagnostic sensitivities are not formal admission. |
| RC / SPA | White Reality Check / Hansen Superior Predictive Ability tests; distinguish test family and multiplicity controls. |
| MC / OPT | Monte Carlo research / portfolio optimizer; candidate output is not approved allocation. |
| CRO / CIO | Risk-review / investment-research roles; actual permissions are defined by code and reviewed policy. |
| Receipt | Versioned evidence record binding inputs, output, identity and status; a hash-shaped string is not independent verification. |
| Readback | Independent retrieval and validation of stored/published evidence. |
| Research only | No new execution, ledger-write or promotion authority; honor existing separately authorized operations. |
| CI pass | Relevant automated checks succeeded for an identified commit; not proof of live deployment. |
| Accepted exception | Explicit owner-reviewed deviation scoped to a particular gate and target; not strict PASS. |
| DEV | Developer governance workstream; distinct from runtime AGENT capabilities. |

See [performance attribution](docs/PERFORMANCE_ATTRIBUTION.md), [research governance](docs/ECON_RESEARCH_GOVERNANCE_V174.md), [AGENT release gate](docs/AGENT_V2_RELEASE_GATE.md) and [architecture index](docs/development/ARCHITECTURE.md).
