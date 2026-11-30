# v3.9.1 / v3.9.2

Research only. Legacy v3.9 remains the default fixed-universe, 52/4/10% baseline.

v3.9.1 reconstructs active historical membership from raw date-only ledger purchases/sales strictly before each signal, including previously sold holdings when active. Current quote identity, classifications, quarantine and retrospective ledger corrections are not archived point-in-time evidence. Independent 52+1+4 week cohort trials reset common feasible weights; no linked NAV. Report invalid folds rather than dropping securities or using future availability for selection. This does not eliminate survivorship, opportunity-set or revision bias. Current constraints applied historically, not historical policy. No unverified listing date or delisting return inferred.

v3.9.2 uses a predeclared one-factor grid: training 26/52/104 weeks, hold 4/8/12, cap 5/10/15%, cost 0.5/1/2, and equal projection vs training-only min variance initialization. All available variants evaluated on identical dates, with a partial terminal holding block or terminal hold to avoid date mismatch. Baseline requires 57 observations; 104 needs 109. Current 104-week source limit means 104-week variant unavailable unless extended data are supplied. Price-only TWD. Report all variants, distribution ranges and insufficient samples; no parameter selection, no automatic execution. Strategic target weights and total returns deferred until dated targets and verified data exist.

UI and private report version updated; no database migration. Existing CI test file extended. Synthetic tests do not establish real historical data coverage.
