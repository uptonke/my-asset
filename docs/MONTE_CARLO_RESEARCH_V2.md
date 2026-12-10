# MC 2.0–2.4 | isolated path simulation (RESEARCH_ONLY)

## 2.0 Audit of existing engine

Baseline: main.py at b1c8e517854bf1c17598178d6b441608b0903590,
simulate_jump_diffusion_tail. Existing implementation uses 13 weeks, 20,000
paths and seed 42 by default; scalar portfolio diffusion; independent asset
Poisson jumps based on asset-class policy assumptions; expected jump drag
compensated; weekly simple returns clipped to [-0.95, 3.0]. Existing variance
is historical portfolio variance, not variance net of jump risk. Compensation
addresses expected drift, not double-counted variance. Missing/short data can
return null fields and nonpositive volatility can fall back to 1% weekly.
These are limitations to audit, not a claim of a calibrated stochastic model.

Do not change main.py, chaos_meta, Daily Quant, alpha, optimizer, governance
or production metrics in this PR. Quantitative clipping sensitivity against
the legacy engine is not yet implemented; no claim of numerical equivalence.

## 2.1–2.4 Core

- Normal sample and fixed diagonal-shrinkage covariance; ill-conditioned
  matrices fail explicitly. The fixed 20% shrinkage coefficient is an
  engineering benchmark, not an optimal estimator or a reuse of a fitted
  econometrics covariance artifact.
- Multivariate standardized Student-t with common chi-square mixing and
  fixed df=5; same log-return covariance as the shrinkage Normal baseline.
- Optional independent log-return Poisson jumps, requiring explicit annual
  policy parameters per asset. Compensated in log units, not simple units.
  This is a sensitivity scenario, not fitted jumps or legacy parity.
- GARCH(1,1) Normal and per-asset GARCH-t: reuse the existing fitter on
  centered log returns in percentage points, transform variance and omega
  back to decimal units. Historical log-return shrinkage correlation is
  static; the t model uses Gaussian copula with fitted marginal dfs, not a
  Student-t copula and not DCC. No fallback if fitting fails.
- Filtered Historical Simulation: weekly EWMA 0.94, 26-week initialization,
  standardized centered residual vectors with circular moving-block
  resampling (default four weeks); update variance along each simulated path.
  This is EWMA-FHS, not GARCH-FHS.

Inputs: minimum 104 contiguous equal 7-day aligned observations ending at
explicit as-of; decimal TWD asset total returns or explicitly documented
total-return proxies; positive held weights summing to at most one. Cash
remainder has zero return. Caller must verify currency, total-return basis,
availability and PIT; the tool cannot certify these. Never commit private
input or output. No forward fill, missing asset drop, clipping, or automatic
rescaling of weights. Fixed weights rebalanced weekly without costs; no
shorts/leverage at portfolio level. Leveraged instruments may be inputs.
Not actual NAV reconstruction, actual portfolio forecasts, or trading approval.

Historical log-return drift is descriptive; Student-t log increments do not
have finite exponential moments. Report finite-sample quantiles, downside
ES and maximum drawdown, not theoretical expected terminal wealth.
VaR/ES are signed loss fractions (positive = loss); ES uses fractional
empirical tail mass. Drawdown is positive depth measured from initial wealth
and weekly peaks. Failure is explicit, including numerical overflow.
No model winner is selected. 20,000 default paths, maximum 100,000; convergence
testing and model selection are not yet implemented.

Example (local inputs, no network or database writes):
    python scripts/monte_carlo_research.py --csv private_weekly.csv \
      --weights '{"A":0.55,"B":0.35}' --as-of 2026-12-05 \
      --output private_mc.json --n-sims 20000

CSV requires date,A,B; one row per week ordered ascending. Jump model is
opt-in via --models JUMP_STRESS and --jump-policy with annual intensity,
log jump mean and log jump standard deviation for every held asset.

Tests:
    python -m unittest discover -s tests -p test_monte_carlo_research.py

## Follow-up gates (not implemented here)

- MC 2.0: replay legacy with exact inputs/seeds and compare clipping counts,
  downside metrics, and variance double counting; full parity and provenance.
- MC 2.2: integrate certified existing covariance panel and explicit
  currency/return-basis gates, without silently substituting a matrix.
- MC 2.3/2.4: real GARCH fit integration tests, residual correlation, GARCH-FHS.
- MC 2.5/2.6: same-origin walk-forward comparisons; VaR coverage and ES
  joint scoring, minimum tail count, convergence over seeds and path counts,
  parameter uncertainty, resource profiling.
- MC 2.7–3.0: DCC, tail dependence, regime switching and private CRO UI only
  after validation. No model promotion or automatic execution.

## MC 2.4.1 Acceptance and private integration

A dedicated workflow, Monte Carlo Research Acceptance, runs all MC unit
tests on PR/push and supports manual dispatch on main. The private job is
main-only and uses existing Supabase authentication to read the currently
published parent and hash-verified chunked econometrics report; it does not
write to Supabase, modify official outputs, or use secrets on PRs. It logs
only MC_ACCEPTANCE_COMPLETE/INCOMPLETE and uploads no artifacts, including
on failure. Detailed JSON can be written locally via the optional output
argument (new file, mode 0600). Example in an authenticated local checkout:

    PYTHONPATH=.:scripts python scripts/monte_carlo_acceptance.py --output /private/mc_acceptance.json

The input is the existing latest-NAV exposure (not intraday holdings),
including cash and original valuation basis; it is joined to verified
provider identities and TWD total-return proxies from the current private
panel. All active assets must have >=104 contiguous common weekly returns
ending exactly on the exposure date. Do not shift dates, drop assets or
renormalize. The source snapshot is checked for endpoint/count consistency
and concurrent read changes, not independently certified against all
historical ledger edits. Provider PIT and historical investable universe
remain uncertified. The existing fixed shrinkage estimator still needs
comparison to the separate fitted covariance research outputs.

The paired clipping diagnostic uses the same simple-return portfolio proxy,
weights, random draws and heuristic asset jump policy with/without the
legacy weekly clipping rule. It counts lower/upper clips and nonpositive
gross-return paths. If any unclipped path is economically invalid, its
unclipped tail is withheld (no survivor bias). This is a sensitivity
comparison, not a live production replay: currency/return basis, cash,
portfolio weighting and historical source may differ from the original
daily chaos_meta model. For the new log jump model, log(1+mean) and the
delta-method log sigma are illustrative policy conversions, not exact
moments or fitted parameters. Report elapsed wall time; no resource
benchmark or per-model convergence claims.

CI includes real GARCH Normal/t fitting on seeded synthetic GARCH data,
panel adapter failure tests, clipping sensitivity and all-seven-model
smoke testing. The adapter fixture mocks the existing full panel validator;
the actual private path invokes it. Real-data acceptance is conditional
on the current private sample and model fits; a blocked result does not
authorize dropping positions or lowering history requirements. No OOS
VaR/ES acceptance or production promotion is performed.

## MC 2.4.2 Diagnostic codes

The first live private run (48014124500) passed 12 synthetic tests but
failed the private job with an intentionally generic incomplete status.
This revision emits one fixed allowlisted operational reason code after
MC_ACCEPTANCE_INCOMPLETE. Never emit asset IDs, dates, counts, weights,
metrics, exceptions, tracebacks, or raw provider/SQL messages. Unknown
messages map to UNKNOWN_FAILURE. The code identifies a failed stage or
input gate, not a certified root cause. No data gates, model assumptions,
production permissions, or persistence behavior are relaxed. The private
job must be rerun on main after review/merge to establish its actual cause.


## MC 2.4.3–2.4.6 — coverage, extended panel, eligibility, covariance

Coverage: report per-held-asset valid weeks, latest contiguous suffix, first and last
valid return, blocking date, source quality/reason and limiting assets. Earliest
available boundary is not a verified listing date. Local private JSON only.
No new source downloads, imputation, proxy substitution or asset exclusion.

Extended panel: independently validate existing 520-week panel, same observation
vintage, as-of, held IDs and currency. Each held asset needs >=26 matched valid
overlap returns with no numerical conflicts (rel_tol 1e-9, abs_tol 1e-12).
Availability differences are reported but can be recovered by selecting the
independent extended panel. Never concatenate or splice observations. Select
longer latest common suffix; canonical wins ties. No PIT certification.

Eligibility: full existing acceptance still requires 104 common weeks and all
seven original models plus valid unclipped comparison. Separate 52–103 week
static Normal/sample/shrink, Student-t and jump sensitivity lane is exploratory
and always returns PARTIAL_RESEARCH, exit 1, never passes the full gate.
Below 52 weeks, block. Both thresholds are predeclared engineering rules, not
statistically certified optimum. No asset drop or renormalization.

Covariance: existing 1.3.7.6/7 research reports store equal-weight scalar
variance predictions, not full current-holdings matrices. Reuse established
EWMA, GARCH fitter and 0/.25/.5/1 shrink intensities on held assets instead of
inverting a scalar. Static correlation uses selected common centered log returns;
marginal EWMA uses up to 104 latest per-asset returns, GARCH only with 104.
Explicit EWMA substitution for short or failed GARCH; fully substituted hybrid
is labelled DEGENERATES_TO_EWMA. Hybrid correlation shrinkage fixed at .25.
All covariance paths are Gaussian with frozen one-step covariance, not dynamic
GARCH-t/copula simulations. No matrix flooring or hidden repair. These additional
research lanes have independent statuses and do not alter original acceptance.
Different history windows and marginal models are not matched model-performance
comparisons. No OOS forecasting claims, no optimizer admission.

Public Actions remains restricted to allowlisted coarse reason codes. Detailed
coverage and conditional risk outputs are available only via authenticated local
--output. Real-data validation, UI, private persistence, factor proxy modeling
and short-history full-portfolio qualification remain unimplemented.


## MC 2.4.7–2.4.9: factor scenario, subcohort comparison, private report

Factor scenario uses the existing configured bucket benchmark, not a fitted
proxy search; 104 contiguous common factor observations, at least 26 fit
observations plus 8 holdout weeks, and at least 34 common asset/factor
observations. Reject missing proxies and detected exact self-proxies. OLS is
on weekly log returns. Conditional holdout uses realized factor returns, not
an ex ante prediction; compare a training-only intercept. Final fit is
descriptive. Joint factor vectors and centered joint residual vectors are
resampled independently, so cross-factor and cross-residual dependencies are
preserved within each vector, but cross-block dependence and volatility
clustering are not modeled. No synthetic historical return backfill or
automatic full-gate qualification. Both factor and subcohort scenarios have
independent statuses.

Eligible subset: original weights retained, excluded risky holdings frozen at
zero return (not sold, not reweighted); same full-cohort 52+ week sample, same
normal shrink covariance and same random draws. Separately compute the
104+ week eligible subset where available, not directly comparable. Neither
scenario is an investment recommendation or actual NAV reconstruction.

Private persistence is opt-in via **Update Private Performance Attribution**
workflow_dispatch input monte_carlo_research=true, on main. It builds the
research payload from the very same report and existing validated panel and
uses the existing private atomic parent/chunk publication, source CAS and
readback. No new SQL or separate grants. The compact Monte Carlo result is
in the private parent, not a public artifact; no raw simulation paths or raw
panel rows are included. Existing source invalidation applies. Failure is
isolated from existing attribution; the research section may be BLOCKED.
An ordinary report regeneration without opt-in omits the MC section; this
avoids stale carried-forward metrics. Re-run with opt-in when desired.
The authenticated Econometrics workspace displays coverage, model status,
VaR/ES, drawdown, factor holdout and frozen-subset results. Browser rendering,
private DB readback and end-to-end real-data acceptance still need checking.
The standalone Monte Carlo Research Acceptance workflow remains read-only;
short sample success and incomplete model runs now have distinct reason codes.
No 104-week qualification relaxation or trade/optimizer admission.


## MC 2.4.10–2.4.11 — diagnostics and dashboard

Private acceptance of MC 2.4.9 showed 69 common weeks, canonical selected,
extended overlap unverified/conflicting, four base and six conditional
models available, factor scenario blocked. Diagnose rather than silently
repair: collect all per-asset proxy availability/self-proxy/pair history
and rank blockers; common factor and residual eligibility; distinguish
fit/path/input failures. Keep fixed proxies and prior thresholds. The
factor scenario still fails closed if any required asset is ineligible.

For held assets, report overlap counts, canonical-only/extended-only
availability, changed returns, maximum absolute difference in bp and its
date, source-field differences and paired evidence at the largest
difference. Evidence does not identify a vendor root cause by itself.
No stitching, tolerance changes, or relaxation of selection policy.
Hybrid diagnostics distinguish EWMA short history and fit failure,
and report fallback count and original portfolio weight.

The authenticated ECON panel displays parameters, signed common-scale
VaR/ES 95% comparison bars, 95/97.5/99% risk tables, factor diagnostics,
overlap evidence and hybrid marginal sources. No raw simulation paths,
public artifacts, optimizer admission, new SQL or model changes.
The chart is descriptive, not a model ranking. Old reports remain readable
with missing new fields. Refresh the private report with opt-in
monte_carlo_research=true after merging. Public acceptance still reports
only allowlisted coarse operational categories. CI and authenticated
browser rendering must be verified; actual factor/overlap causes remain
unknown until the new private data is generated.


## MC 2.4.12–2.4.14 — direct factor, endpoint reconciliation, layout

Direct factor exposure is permitted only for the same provider symbol and
currency, with 104 contiguous paired asset/proxy TWD total-return observations
matching the existing numerical tolerance. Assign alpha=0, beta=1 and a zero
residual vector by identity, not regression. A missing identity, short history
or return mismatch blocks the scenario; no fallback to an arbitrary proxy.
Direct exposures share the same joint factor draws as the OLS assets. Holdout
statistics are not applicable to direct identities. The factor and common
residual gates still apply. No model promotion or optimizer admission.

For overlap conflicts, reconstruct each panel's local adjusted-price and FX
returns from its own consecutive weekly endpoints. If both stored TWD returns
reconcile, decompose the difference into local and FX contributions with
symmetric cross-term allocation; expose the residual. Missing endpoints and
failed return identities are separate classifications. Include evidence for
the largest discrepancy and the first missing suffix endpoint. This is an
audit, not a provider correction or independent vintage certification.
Existing overlap tolerance, selection and 104-week full gate stay unchanged.
Do not claim historical recovery until actual source evidence supports it.

UI: compact expandable comparison, explicit numeric no-wrap, short model
labels, zero-based scale if all values nonnegative, signed scale otherwise.
Show blockers near the top, prioritize blocked factor rows, collapse eligible
rows, show direct verification and endpoint evidence. No SQL changes. Refresh
private report with monte_carlo_research=true after CI and merge; actual
browser layout and direct factor eligibility still require private acceptance.


## MC 2.5.1–2.5.6 — retrospective VaR/ES walk-forward research

Two predeclared research lanes use the selected validated history panel only.
Full current holdings: fixed 52-week rolling window; Normal Sample, Normal
Shrink, Student-t Shrink, Jump Stress and Historical Simulation. Long-history
cohort: retain only current holdings with >=104 contiguous weeks ending at
the current endpoint; original weights unchanged, excluded exposure frozen at
zero return, not reinvested. Fixed 104-week rolling window; all seven core MC
models plus Historical Simulation. The current cohort and weights are known
ex post. Historical provider vintage and investable universe are uncertified:
this is a retrospective scenario with chronological estimation, not realized
portfolio returns, a PIT backtest or a genuinely archived forward forecast.

Each origin fits only its trailing training window, tests subsequent complete
1- or 13-week fixed-weight portfolio compounded return. Stride equals horizon
so realized targets do not overlap within a lane. Start at earliest eligible
origin, cap at 104 most recent scheduled origins per horizon before examining
results. 5,000 paths per model/origin, deterministic origin seeds 25100+index,
same existing MC parameters, no missing-target filling. Historical Simulation
uses all contiguous overlapping compounded training blocks, not extrapolated
tails; effective training tail mass can be less than one. No simulated path
increases realized out-of-sample sample size. Factor and frozen Hybrid
conditional covariance are deferred from this backtest: they require their
own train-only panel/parameter adapters. Current scenario outputs unchanged.

Coverage: strict realized loss > predicted VaR. Exact two-sided binomial p
assumes iid hits; Kupiec LR calculated but asymptotic p withheld unless both
expected outcome counts >=5. Christoffersen independence uses adjacent hits
only when all planned origins for the model are present, with all four
expected transition counts >=5; conditional coverage LR sum only when both
asymptotic tests available. No bridge over failed origins. Nonoverlap alone
does not establish independence. Do not infer model validity from a large p
value, especially when expected exceptions are small.

Pinball score for upper-loss quantiles; FZ0 joint loss score =
max(loss-VaR,0)/((1-confidence)*ES) + VaR/ES + log(ES)-1, requiring ES>0.
Score averages compare only intersections of valid origins across every
requested model in the window. If any ES is nonpositive or joint score
invalid, withhold FZ0 on that comparison; pinball remains separate. A
predeclared static+HS intersection for the 104-week lane is shown separately
so a dynamic fit failure cannot erase all descriptive evidence. No model
ranking, significance claim or winner. The 26-origin descriptive flag is
an engineering display threshold, not a statistical power certification.
Individual-model hit counts use own valid origins, not the matched score
subset. Model failure counts and fold forecasts remain private.

MC 2.5.6 displays results, confidence-level tables, sample counts, withheld
inference and per-origin forecasts in the authenticated existing parent
report. The opt-in Update Private Performance Attribution workflow
(monte_carlo_research=true) includes backtesting; standalone read-only
acceptance remains lightweight by default (local --backtesting optional).
New computation may increase run time and payload; actual run and browser
validation pending. A blocked backtest does not change existing MC
eligibility or prevent attribution publication. No SQL, production
forecast permission, trading authority or optimizer promotion.


## MC 2.5.7–2.5.11 — failure diagnostics and auxiliary backtests

MC 2.5.6 private acceptance: full lane 17/17 one-week and 1/1 thirteen-week
core matches; long-history lane 22/101 and 2/7. Failure causes were not
retained adequately. Do not tune model constraints to improve these counts.

Core GARCH now collects each marginal's allowlisted fit failure, rather
than aborting at the first failed asset. Keep the existing arch fit,
stationarity and finite-variance requirements. Explicitly recheck converted
path parameters, including positive omega/initial variance and nu>2 for t.
No retry grid, persistence cap, covariance repair or EWMA substitution in
a pure GARCH candidate. Separate numerical path and linear algebra failures.
Hybrid retains its preexisting disclosed EWMA substitution and the reason
for each marginal fallback. Fully substituted hybrids are not distinct
successful candidates in backtests (the EWMA 25% benchmark is separate).

At each scheduled origin an adapter slices both panel rows and timestamp
grid to at most 104 observations ending at the origin before calling the
existing factor scenario and conditional covariance research functions.
Factor OLS and direct identity verification use only this origin-censored
history; all fixed factor definitions and 104-week factor/direct gates stay
unchanged. Hybrid marginal estimation uses up to 104 past weeks and its
correlation/drift uses the core 52/104-week training window. Hybrid paths
are Gaussian with frozen one-step covariance, not dynamic GARCH paths.
The four auxiliary candidates are Factor, EWMA 25%, Hybrid Normal 25% and
Hybrid t 25%. The other three EWMA shrink sensitivities are not scored.
The 52-week core and up-to-104-week auxiliary inputs are intentionally
different information sets: matched target dates are not equal information
sets. Current-vintage fixed-cohort/weight look-ahead remains disclosed.

Preserve the original core comparison, static+HS comparison, separate all-
candidate intersection and each predeclared auxiliary-vs-HS pair. A new
candidate failure never shrinks the core comparison. Pairwise scores are
only comparable within that pair, never across different intersections.
Coverage matrix includes every scheduled origin, valid/failed forecasts,
reason frequencies, per-asset marginal failure/factor blocker counts,
hybrid substitution and degeneration counts and conditional mean fallback
weight. No imputed forecasts or dropped failed origins. No model ranking.
The authenticated MC dashboard renders the coverage matrix by default;
detailed diagnostics and scores are expandable. Private report publication
uses the same opt-in workflow, no new SQL. Repeated GARCH fits in the
auxiliary adapter may increase runtime and report size; private runtime,
model failure frequencies, browser rendering and database readback still
require actual acceptance. The research-only status and no-trade/optimizer
permissions remain unchanged.


## MC 2.6.7–2.6.10 — boundary remediation (before MC 2.6.1–2.6.6)

Private 2.5.11 one-week long-history lane had 101 planned origins,
GARCH Normal 32 valid, GARCH t 49 valid, all other ten 101 valid.
All reported marginal rejections were NONSTATIONARY_VARIANCE. Preserve the
strict candidates and their rejected forecasts; do not clip alpha/beta or
relax the existing eligibility check. VarianceEligibilityError retains
finite optimizer output without changing its original reason string. The
MC private report records rejected alpha, beta, persistence and distance
from one, and a predeclared 1e-8 proximity category; proximity alone does
not prove numerical roundoff. No raw parameters are added to public logs.
The shared econometrics source signature changes, so the next report may
invalidate previous econometrics reuse caches.

Separate likelihood benchmarks: GARCH_CONSTRAINED_NORMAL,
GARCH_CONSTRAINED_T and GARCH_IGARCH_NORMAL. Center log returns and
normalize by training RMS, initialize variance from the first up-to-26
training observations, optimize conditional likelihood using two fixed
L-BFGS-B starts and choose lowest converged training negative log
likelihood. Stationary candidates parameterize persistence in [0,.995],
with alpha/beta split in [0,1]; IGARCH parameterizes alpha+beta=1 with
positive omega and reports finite-horizon simulation only, no finite
unconditional variance. Normalized omega bounds [1e-8,10]; t df bounds
[2.05,100]; these and persistence .995 are engineering benchmark choices,
not calibrated optimum. Reject failed optimizations; no post-fit
parameter clipping or forecast substitution. Initialization and likelihood
implementation differ from the original arch estimator: these are
distinct benchmarks, not exact replicas. Constrained Student-t uses
standardized t margins with the existing Gaussian copula; correlation
basis is unchanged. Independent benchmark comparison against HS and
per-candidate paired comparisons; the old core and expanded intersections
stay unchanged. Fit cache is process-local, exact centered training
matrix/name/shape only; no persistence or cross-origin leakage.
No assumption that these candidates must complete all folds.

104/156/208 week strict GARCH sensitivity uses the same one-week targets
for each pair, same seeds and current weights, with only longer-window
eligible dates. 208 is blocked if insufficient history; no fabricated
observations. Longer-window tests do not replace original results.
Reliable coverage comparison predeclares exclusion of the two pure
GARCH candidates based on the prior observed failure pattern, leaving
the other ten; explicitly data-informed and descriptive, not independent
model selection. All candidates' failed origins still count; no winner,
PIT validation, forecast promotion or execution permission. MC 2.6.1–6
convergence, seed sensitivity, parameter uncertainty, dispersion, MCS
and dedicated model-risk dashboard remain pending. Private runtime and
actual completion rates of the new models require validation after CI.


## MC 2.6.1–2.6.6 — model risk (cumulative MC 2.6.1–2.6.10)

Opt-in authenticated report adds independent research section; it does not
change acceptance of existing simulations/backtests or trading eligibility.
Convergence: latest aligned full cohort Normal Shrink and Student-t Shrink;
latest long-history frozen cohort constrained Normal. Path counts
5k/20k/50k/100k, seeds 42/2601/2602, fixed fitted history and horizon.
Counts are nonnested, same seed labels across counts are not independent
comparisons, and three seeds are only a descriptive stability check. Report
mean, between-seed SD, SE of mean, min/max and difference versus largest
path-count mean. The largest-count mean is not ground truth. No arbitrary
convergence pass threshold or extrapolation to other models. Exact
constrained fit cache includes model, persistence cap, training matrix
digest and shape; only in process. No reuse across distinct training data.

Parameter sensitivity: joint circular block resampling of aligned historical
weekly asset vectors (block 4); refit means/covariance and, for constrained
Normal pilot, marginal GARCH on each resample. Full cohort static 100
replicates; constrained Normal long cohort pilot 32; 5k paths with fixed
simulation seed 42. Report P05/P50/P95 and SD only for complete replicates.
Synthetic resampled order is not actual dated history; dates are grid labels.
Fixed seed reduces variation from changing MC draws but does not prove pure
parameter-error separation. Percentile ranges are descriptive, not formal
calibrated confidence intervals; 32 is a low-resolution pilot. No claim
about uncertainty of other models. Cap sensitivity latest long-cohort
training data and same 5k-path seed/horizon: independently refit Normal/t
at .98/.99/.995/.999, show cap counts and risk tails. Not out-of-sample cap
selection. Original .995 default remains unchanged; no post-fit clipping.

Cross-model spread on same current full cohort/horizon: valid base,
conditional and factor scenario risk estimates, not frozen subset.
Show min/max, range, median, IQR and descriptive SD; these are not a
probability distribution across models. Models unavailable or fully
degenerate are omitted explicitly from the displayed model list.

MCS range-statistic research: fixed data-informed ten-model group and
separate HS + three boundary benchmark group; current-vintage retrospective
loss sequences only. Require complete contiguous matched scheduled origins,
n>=100 and expected nominal tail count>=5. Thresholds are engineering
eligibility, not proof of adequate power. Separate pinball and FZ0 at each
confidence and horizon, FZ0 requires positive ES throughout. Joint circular
block bootstrap of losses (1999 draws, lengths 4 and 8 origins) centers
pairwise mean differences and estimates standard errors; range statistic
max absolute standardized pair difference, eliminate largest positive
worst-pair t on rejection at alpha=.10. Report sequential raw/monotone p
values and retained sets for both lengths; no elimination on non-rejection,
block nonzero constant differences with unidentifiable studentization.
Identical losses may be retained together. No independent winner, no
cross-group ranking, no claim of formal inference from data-informed
candidate selection, no correction across score/level experiments. 95%
one-week may qualify on 101 complete origins; 97.5/99% and 13-week do not
under current sample size. No test on gaps or silently reduced sequence.

Dashboard shows seed tables, descriptive ES interval charts, dispersion,
cap grid, and MCS eligibility/results. Cumulative parent version covers
2.6.1–2.6.10; prior backtest module version remains 2.6.7–2.6.10.
Existing manual opt-in monte_carlo_research=true includes these sections.
No new SQL. Real runtime, report size, browser layout and CI are pending.


## MC 2.6.11–2.6.16 — presentation and validation governance

Model-risk mobile tables become labeled cards below 760px. Preserve all
existing detailed metrics and canonical IDs; default Chinese summaries,
short aliases and collapsible original codes/English notes. Confidence
levels are ordered 95, 97.5, 99, VaR before ES. MCS cards expose first
test p and retained counts with expandable full membership and sequential
tests; blocked cases are grouped. All-retained is non-rejection, not
equivalence. No change to MCS alpha, minimum sample or inference methods.

Dispersion is separated by a specification-defined (not results-defined)
classification: EWMA 0%, 50%, 100% and Jump Stress form a sensitivity/stress
group; all other eligible base, conditional and factor scenarios form the
primary group. All-scenario statistics remain available. Neither group is
a model recommendation or a probability confidence interval. Three-risk
summary compares 20k-path ES95 between-seed SD, historical-resample ES95
SD and cross-model ES95 range separately, not a variance decomposition.

Retrospective compute budget defaults to 104 origins per lane/horizon;
manual workflow options 104, 200, 500. This is a compute/payload budget,
not a statistical eligibility threshold. Preserve nonoverlapping phase
when truncating, expose eligible origins before budget and omitted counts.
Larger runs can exceed the existing 45-minute timeout or publication size;
no claim they are production validated. MCS still requires 100, 200, 500
complete contiguous origins at 95%, 97.5%, 99% respectively and the other
existing gates. No mixing old retrospective runs, different vendor
vintages or different portfolios to manufacture a longer sequence.

Optional separate private weekly prospective pilot: install
sql/mc_prospective_v2616.sql in the single-portfolio database, then set
repository Actions variable MC_PROSPECTIVE_ENABLED=true. Scheduled Sunday
08:30 Taipei uses the existing private workflow, independently of the
expensive MC flag. First eligible origin 2026-12-12, Saturday Taipei
23:59:59 cutoff plus 24h freshness. Database default server timestamp and
check constraint enforce the capture interval. Unique origin, no service
UPDATE/DELETE/TRUNCATE grant, RLS enabled, only server-side service-role
select and column-limited insert, no browser access or public RPC. SQL is
not automatically executed. Admins can still administer the database;
this is an operational append-only archive, not cryptographic immutability.
Each record has a SHA256 payload digest verified on paginated readback.
No historical backfill. Capture only canonical validated panel and
matching NAV date. Forecast requires automated exposure capture and 52
contiguous weeks; store origin weights and Normal Shrink/Student-t Shrink/
Historical Simulation 1/13-week forecasts, 20k paths seed 42. Missing
forecasts are not fabricated. First-observed weekly returns for verified
assets are captured with each record. The score compounds subsequent
first-captured weekly portfolio proxies using the original origin weights;
missing weeks or asset returns block that target. Thirteen-week origins
use a fixed phase from protocol start; no overlapping targets, even if
archive gaps occur. Descriptive matched pinball/FZ0 only (common FZ0
positive-ES domain). Prospective records are separate from the retrospective
10-model and boundary-group MCS. No automatic MCS on the pilot or forecast
promotion. Different origin weights imply a rolling exposure research
protocol, not actual NAV or fixed-cohort historical performance. Data
vendor inputs remain uncertified. No public output of holdings/forecasts.

Archive status is published independently of heavy MC; installing SQL and
enabling the repository variable are explicit deployment prerequisites.
The archive's first actual capture, SQL grants, browser layout, CI,
payload size and larger budget runtime need acceptance. There is no
automatic trade or Optimizer authorization. DCC development follows this
release.


## MC 2.7.1–2.7.6 — dynamic conditional correlation

Separate opt-in research module, only the 104-week long-history frozen
cohort (2–30 assets), same weights and zero-return excluded exposure.
Latest snapshot and every backtest origin use exactly 104 contiguous
weeks. Fit constrained Normal GARCH marginal likelihoods using the
existing estimator, cap .995, then filter centered log returns and drop
the first 26 observations. Standardized residual second moment is
shrunk 20% toward its diagonal, yielding the fixed target Qbar. DCC
recursion Q[t]=(1-a-b)*Qbar+a*z[t-1]*z[t-1]'+b*Q[t-1], initial
Q[0]=Qbar; R[t] is diagonal-normalized Q[t]. Gaussian correlation QML
uses three deterministic starts, a,b>=0 and a+b<=.995, no post-fit
clipping, matrix repair or hidden fallback. Report likelihood, boundary
and near-constant flags (a<=1e-6); those are descriptive diagnostics,
not tests for dynamic correlation. CCC uses normalized Qbar. A failed
common fit blocks all four paired candidates; this lane is not a
standalone CCC availability study. Existing MC results are unaffected.

Four models: CCC_NORMAL, DCC_NORMAL, CCC_T5, DCC_T5. Both innovation
families share the same estimated Normal marginal variance recursion,
drift, weights and target; t5 uses a common independent chi-square
radial draw (standardized multivariate t, df fixed at 5), not fitted
t margins or t likelihood. DCC estimation uses Gaussian QML for both
families. The fixed and dynamic candidates share random draws within
each family, path counts and batches. Update marginal and DCC states
after each simulated innovation. No clipping of wealth or shocks.
Student-t log innovations have no finite positive exponential moment;
interpret finite-sample quantiles and drawdowns only, not expected
wealth. Report invalid path failures rather than substituting values.

20k paths for snapshot by existing report defaults, 5k per backtest
origin; common seed within each comparison. DCC computational batches
of 512 and in-process reuse of exact same origin fit across horizons.
One and 13-week nonoverlapping targets; same existing retrospective
origin budget. Train-only forecasts, current-vintage history and
current cohort/weights remain retrospective. Preserve existing model
groups, MCS and prospective protocol; no DCC promotion or MCS entry.
Four-way and separate within-family common-origin scores, coverage
gates and failure counts; differences in snapshot VaR/ES and
descriptive paired loss scores do not establish statistical superiority.
Pair display uses top six weight products, last 26 fitted historical
correlations and next/last simulation-week average correlations;
not a forecast interval or PIT historical correlation. DCC QML
target shrinkage, persistence cap, df and training window are fixed
engineering choices, not validated optimum. UI reuses responsive MC
styles. CI, real-data convergence, runtime and browser acceptance
pending. No SQL or execution authorization changes.


## MC 2.7.7–2.7.11 — DCC diagnostics

- Same residuals, one-factor-at-a-time persistence caps .98/.995/.999 and shrinkage .1/.2/.4. Report convergence, boundary and in-sample NLL; no model selection.
- Full CCC, next DCC, difference and 26 retrospective DCC matrices. Historical fitted values are not PIT.
- Fixed next-DCC correlation stress: convex blends toward identity (25%) and all ones (25%, 50%), common marginal dynamics, weights and draws, two innovation families. This is not a dynamic forecast.
- Exact next-week weighted asset log-return variance bridge: each unordered pair contributes 2*w_i*w_j*sigma_i*sigma_j*(rho_DCC-rho_CCC). Report closure; never label it portfolio NAV VaR/ES attribution.
- Five seeds, matched CCC/DCC draws within each family, VaR/ES delta sample SD and range. Diagnostic scenarios use at most 5,000 paths per run; the core simulation is unchanged. Seed spread is not parameter uncertainty or a predictive interval.
- All diagnostics are research-only, snapshot-based and fail closed individually. No trading, optimizer or promotion authority.

MC 2.7.12 is intentionally deferred: prospective validation requires an immutable origin/target forecast record with model/data/weights provenance, authenticated persistence, duplicate prevention, and maturity scoring against the same frozen-weight return definition. Retrospective results must not be backfilled as prospective observations.


## MC 2.7.11a–c — specification risk and research UI

- 2.7.11a: predeclare shrinkage 0.1, 0.2 and 0.4, persistence cap 0.995. Reuse the exact 0.2 baseline fit. Each specification gets its own CCC target and DCC recursion. All share the same residual sample, marginal fits, weights and three matched seeds (at most 5,000 paths per seed). Report mean CCC/DCC tail metrics and paired deltas at every level. The range of specification means is not a confidence interval; a positive-direction flag requires every tested seed/specification to be positive, not merely the mean. No ranking or model promotion.
- 2.7.11b: shortened ticker display, heatmap legend, date selector, top ten absolute pair contributions with complete table accessible, signed share of net variance delta, next-week weighted log-return volatility, seed-range plot and explicit heuristic warning if persistence spread >= 0.25 (not a statistical test).
- 2.7.11c: reuse each core retrospective origin's marginal fit and baseline forecasts; refit the other two shrinkages using only that origin's training residuals. Limit additional comparisons to the most recent 26 scheduled core origins per horizon; do not change the core backtest budget. Each innovation family uses the common valid six-model intersection for Pinball and FZ0. Report the full scheduled denominator, failed forecasts, insufficient sample status, and identical realized loss definition. Scores are descriptive, not an ex-post selection rule. No PIT provenance or real prospective validation is claimed.
- 2.7.12 remains separate: immutable prospective recording, provenance and maturity reconciliation are not implemented in this PR.


## MC 2.7.12.1–6 — DCC prospective validation (separate opt-in protocol)

- Install `sql/mc_dcc_prospective_v2712.sql` manually in the existing single-portfolio Supabase database. After CI and merge, verify permissions, then create the repository Actions variable `MC_DCC_PROSPECTIVE_ENABLED=true`. No change to ledger/NAV or MC 2.6.16. The existing Update Private Performance Attribution Sunday 08:30 Taipei schedule performs collection without enabling the retrospective Monte Carlo flag. Manual dispatch or reusable workflow runs may also collect only inside the same freshness window. GitHub schedules can be delayed; missed windows are not backfilled.
- Protocol `MC_DCC_SHRINKAGE_LEAD1_V1`, first eligible Saturday 2026-12-12, first-capture observation between Saturday 23:59:59 Taipei and the following 24 hours, with a database-generated recorded timestamp in the same window. Single-portfolio service-only SELECT/column-level INSERT; no browser access, UPDATE/DELETE/TRUNCATE or caller-supplied recorded timestamp. Primary key prevents duplicate origins; payload hash checked on insert/read. Database owner/admin can still modify data; not cryptographic third-party timestamping or WORM storage.
- Observations and forecast eligibility are separate. Capture verified asset IDs/currencies/source and first observed TWD total-return proxies, even if the forecast cannot be computed, when the parent NAV date and panel freshness match. Forecast requires VALID_AUTOMATED_CAPTURE exposure and 104 weeks of contiguous long-history subset data (excluded exposure frozen at zero return, no renormalization). Persist ordered exact training matrix and hash, weights, source identities, exposure and panel hashes, checked-out code SHA, fitted marginal parameters, correlation targets/next state and diagnostics by specification. The historical vendor data remains uncertified PIT; a hash is not vendor certification.
- Fixed 12 candidates: shrinkage .1/.2/.4, CCC/DCC, Normal/T5, shared marginal fits and same seed 42; 20,000 paths per model per horizon. A one-week lead is simulated but excluded from wealth and drawdown. This avoids scoring the weekly interval that has already started when Sunday capture occurs (including continuously traded crypto). For origin 2026-12-12, target anchor 2026-12-19, first counted weekly return 2026-12-26; 1-week target ends 2026-12-26, 13-week ends 2027-03-20. Do not substitute the lead-zero retrospective forecasts.
- Automatically recompute maturity on each refresh from the immutable weekly registry. Fixed non-overlapping phase anchored at protocol start for each horizon; weekly constant-weight simple return compounding using the originally frozen exposure, all required first-vintage returns and matching asset identity. No actual NAV claim, no hindsight backfill, no reweighting after asset disappearance; missing origins/outcomes are counted, never bridged. Forecast outcomes use archived vendor proxy returns, not independently certified prices or actual portfolio execution.
- Pinball/FZ0 on the six-model common valid intersection separately within each innovation family, by horizon and level. Report matched exceptions and ES calibration residual; withhold coverage tests for gaps or fewer than five expected exceptions. 26 common observations is a descriptive scoring threshold, not a promotion rule; 100/200/500 observations correspond to five expected exceptions at 95/97.5/99%. No automatic model selection, trading signal, optimizer input or promotion.
- The private parent report includes only summary/score metadata; raw weights, training data and forecast archive rows remain service-only. Existing report publication can fail independently after an archive insert; reruns read the first record rather than overwrite it. Browser dashboard: DCC 前瞻模型驗證. No production database migration or first capture is performed by this PR.
