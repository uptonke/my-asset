"""Private econometrics research report, phases 1.0 and 1.1.

The existing attribution publisher is the only authorized persistence path.
No public optimizer artifacts are changed by this module.
"""
from collections import Counter
import json
from pathlib import Path
from jsonschema import Draft202012Validator, ValidationError
from econometrics_panel import build_panel,validate_panel,pit_training_rows
from econometrics_diagnostics import build_diagnostics,validate_diagnostics
from econometrics_extensions import align_benchmark_history,panel_cohorts,cross_asset_summary
from econometrics_models import build_models,validate_models,interval_phase_status
from econometrics_volatility import build_volatility,validate_volatility
from econometrics_advanced_volatility import build_advanced,validate_advanced
from econometrics_validation_dashboard import build_dashboard,validate_dashboard
from econometrics_panel_regression import build_regression,validate_regression
from econometrics_research_extensions import model_outliers,panel_extensions,validate_extensions
from econometrics_mundlak_sensitivity import build_mundlak_sensitivity,validate_mundlak_sensitivity
from econometrics_panel_factor import build_panel_factor_research,validate_panel_factor_research
from econometrics_walkforward import build_walkforward,validate_walkforward,build_loss_tests
from econometrics_economic_validation import build_economic
from econometrics_panel_oos import build_panel_oos,validate_panel_oos
from econometrics_oos_extensions import build_oos_extensions,validate_oos_extensions
from econometrics_benchmark_recovery import build_benchmark_recovery,validate_benchmark_recovery
from econometrics_calendar_economic import build_calendar_economic,validate_calendar_economic
from econometrics_economic_extensions import build_economic_extensions,validate_economic_extensions
from econometrics_risk_economic import build_risk_economic,validate_risk_economic
from econometrics_joint_risk import build_joint,validate_joint
from econometrics_repair_diagnostics import build_repair_diagnostics,validate_repair_diagnostics
from econometrics_historical_research import extended_history,daily_nav,validate_history
from econometrics_history_audits import vintage_audit,cash_evidence,cash_audit,validate_audits
from econometrics_extended_cov_cash import extended_covariance,capture_mark_evidence,cash_root_audit,validate_root_experiments
from econometrics_rolling_covariance import gap_source_evidence,gap_audit,rolling_covariance,persistence_audit
from econometrics_nav_followups import cutoff_reconciliation,precision_audit,dual_basis,validate_followups
from econometrics_covariance_extensions import covariance_extensions
from econometrics_existing_alpha_overlap import score_evidence,holdings_evidence,alpha_validation,overlap_regression,validate_extensions as validate_score_covariance_extensions
from econometrics_prospective import blank as blank_prospective,validate_status as validate_prospective
from econometrics_prospective_economic import blank as blank_prospective_economic,validate as validate_prospective_economic
from econometrics_lifecycle import initial as initial_lifecycle,validate as validate_lifecycle
from econometrics_pit_audit import blank as blank_pit_audit,validate_audit
from econometrics_runtime import timed,prepare_incremental,validate_reuse_metadata,CURRENT,abandon_current_reuse,safe_reuse_reason
from econometrics_runtime_parallel import prewarm

def validate_report(report):
    schema=Path(__file__).resolve().parents[1]/'schemas/econometrics/private_report.schema.json'
    try:Draft202012Validator(json.loads(schema.read_text(encoding='utf-8'))).validate(report)
    except ValidationError as exc:raise ValueError('Private econometrics schema: '+exc.message[:160]) from exc
    if report.get("version")!="1.5.20" or report.get("research_only") is not True:
        raise ValueError("Invalid econometrics report")
    for k in ("execution_permission","trade_signal_enabled","production_optimizer_enabled","official_expected_returns_enabled","model_promotion_enabled"):
        if report.get(k) is not False:raise ValueError("Unsafe econometrics flag: "+k)
    timed('validate.panel',validate_panel,report["panel"])
    timed('validate.runtime_reuse',validate_reuse_metadata,report['runtime_reuse'],report['panel'],report['cross_asset_summary'])
    diag=report["diagnostics"]
    timed('validate.diagnostics',validate_diagnostics,diag,report["panel"])
    if report["phases"]["1.1.2"]!=diag["status"]:raise ValueError("Diagnostic revision phase mismatch")
    if diag.get("research_only") is not True or diag.get("execution_permission") is not False:raise ValueError("Unsafe diagnostic contract")
    ids={a["asset_id"] for a in report["panel"]["assets"]}
    keys=set()
    for r in diag["series"]:
        key=(r["asset_id"],r["series"])
        if key[0] not in ids or key in keys:raise ValueError("Invalid diagnostic key")
        keys.add(key)
        if r["sample_size"]<diag["minimum_sample"] and (r.get("stationarity") or r.get("dependence") is not None):
            raise ValueError("Insufficient sample test leakage")
    if report["governance"]["historical_pit_training_rows"]!=0 or report["governance"]["forecast_permission"] is not False:
        raise ValueError("PIT admission boundary violated")
    for k in ("benchmark_alignment","panel_cohorts","cross_asset_summary","vintage_archive"):
        if report[k].get("execution_permission") is not False:raise ValueError("Unsafe extension: "+k)
    if report["vintage_archive"].get("historical_pit_training_rows")!=0 or report["vintage_archive"].get("historical_universe_certified") is not False:raise ValueError("Invalid archive admission")
    validate_audit(report["pit_evidence_audit"],report["panel"])
    if report["phases"]["1.0.4"]!="PARTIAL":raise ValueError("PIT certification remains blocked")
    timed('validate.models',validate_models,report['time_series_models'],report['panel'],report['cross_asset_summary'])
    if report['phases']['1.2']!=report['time_series_models']['status'] or report['phases']['1.2.1']!=report['time_series_models']['status'] or report['phases']['1.2.2']!=interval_phase_status(report['time_series_models']):raise ValueError('Model phase mismatch')
    timed('validate.volatility',validate_volatility,report['volatility_models'],report['panel'],report['cross_asset_summary'])
    if report['phases']['1.3']!=report['volatility_models']['status']:raise ValueError('Volatility phase mismatch')
    timed('validate.advanced',validate_advanced,report["advanced_volatility"],report["panel"],report["cross_asset_summary"])
    for phase,key in (("1.3.5","diagnostics"),("1.3.6","tail_backtesting"),("1.3.7","covariance")):
        if report["phases"][phase]!=report["advanced_volatility"][key]["status"]:raise ValueError("Advanced volatility phase mismatch")
    timed('validate.dashboard',validate_dashboard,report['model_validation_dashboard'],report['panel'],report['time_series_models'],report['volatility_models'])
    timed('validate.regression',validate_regression,report['panel_regression'],report['panel'],report['cross_asset_summary'])
    if report['phases']['1.3.3']!=report['model_validation_dashboard']['status'] or report['phases']['1.4']!=report['panel_regression']['status']:raise ValueError('Research phase mismatch')
    timed('validate.extensions',validate_extensions,report,report['panel'],report['cross_asset_summary'],report['time_series_models'],report['volatility_models'])
    timed('validate.mundlak',validate_mundlak_sensitivity,report["mundlak_sensitivity"],report["panel"],report["cross_asset_summary"])
    timed('validate.panel_factor',validate_panel_factor_research,report['panel_factor_research'],report['panel'],report['cross_asset_summary'])
    for phase,key in (("1.4.5","fama_macbeth"),("1.4.6","multi_horizon"),("1.4.7","factor_power")):
        if report['phases'][phase]!=report['panel_factor_research'][key]['status']:raise ValueError('Panel factor phase mismatch')
    timed('validate.walkforward',validate_walkforward,report["walkforward"],report["panel"],report["cross_asset_summary"])
    if report["walkforward_loss_tests"]!=timed('validate.loss_tests',build_loss_tests,report['walkforward']):raise ValueError("Loss tests mismatch")
    if report["economic_validation"]!=timed('validate.economic',build_economic,report['panel'],report['walkforward']):raise ValueError("Economic simulation mismatch")
    timed("validate.panel_oos",validate_panel_oos,report["panel_oos"],report["panel"],report["cross_asset_summary"])
    timed("validate.oos_extensions",validate_oos_extensions,report["oos_extensions"],report["panel"],report["cross_asset_summary"],report["panel_oos"],report["benchmark_alignment"])
    timed("validate.benchmark_recovery",validate_benchmark_recovery,report["benchmark_recovery"],report["panel"],report["panel_oos"],report["oos_extensions"],report["panel_factor_research"],report["panel_robustness"])
    timed("validate.calendar_economic",validate_calendar_economic,report["calendar_economic"],report["panel"],report["cross_asset_summary"],report["panel_oos"],report["benchmark_recovery"])
    timed("validate.economic_extensions",validate_economic_extensions,report["economic_extensions"],report["panel"],report["panel_oos"])
    timed("validate.risk_economic",validate_risk_economic,report["risk_economic"],report["panel"],report["cross_asset_summary"],report["panel_oos"])
    timed("validate.joint_risk",validate_joint,report["joint_risk"],report["panel"],report["panel_oos"])
    timed("validate.historical_research",validate_history,report["extended_history"],report["daily_nav_reconstruction"],report["panel"])
    timed("validate.history_audits",validate_audits,report)
    timed("validate.root_experiments",validate_root_experiments,report)
    timed("validate.followups",validate_followups,report)
    timed("validate.score_covariance_extensions",validate_score_covariance_extensions,report)
    for phase,key in (("1.0.10","extended_history"),("1.0.11","daily_nav_reconstruction"),
                      ("1.0.10.1","historical_vintage_audit"),("1.0.11.1","historical_cash_audit"),
                      ("1.3.7.2","extended_covariance_revalidation"),("1.0.11.2","cash_root_cause_audit"),
                      ("1.3.7.3","covariance_gap_audit"),("1.3.7.4","rolling_covariance"),("1.3.7.5","garch_persistence_audit"),("1.0.11.3","valuation_cutoff_audit"),("1.0.11.4","ledger_precision_audit"),("1.0.11.5","dual_basis_nav"),
                      ("1.3.7.6","hybrid_covariance"),("1.3.7.7","shrinkage_covariance"),("1.4.8","existing_alpha_validation"),("1.4.9","overlap_regression")):
        if report["phases"][phase]!=report[key]["status"]:raise ValueError("Historical research phase mismatch")
    timed("validate.repair_diagnostics",validate_repair_diagnostics,report["repair_diagnostics"],report["panel"],report["cross_asset_summary"],report["advanced_volatility"],report["panel_oos"])
    for phase,key in (("1.3.7.1","covariance"),("1.5.17.1","beta_coverage"),("1.5.17.2","beta_revalidation")):
        if report["phases"][phase]!=report["repair_diagnostics"][key]["status"]:raise ValueError("Repair phase mismatch")
    validate_prospective(report["prospective"])
    validate_prospective_economic(report["prospective_economic"],report["prospective"])
    timed("validate.lifecycle",validate_lifecycle,report["model_lifecycle"],report)
    if any(report["phases"].get(k)!=v for k,v in report["model_lifecycle"]["phases"].items()):raise ValueError("Lifecycle phase mismatch")
    if report["phases"].get("1.6")!=report["model_lifecycle"]["status"]:raise ValueError("Lifecycle summary mismatch")
    if report["phases"]["1.5.21"]!=report["prospective_economic"]["status"]:raise ValueError("Prospective economic phase mismatch")
    if report["phases"]["1.5.18.1"]!=report["joint_risk"]["status"] or report["phases"]["1.5.20"]!=report["prospective"]["status"]:raise ValueError("Joint/prospective phase mismatch")
    for phase,key in (("1.5.16","volatility"),("1.5.17","beta"),("1.5.18","constrained"),("1.5.19","regime")):
        if report["phases"][phase]!=report["risk_economic"][key]["status"]:raise ValueError("Risk economic phase mismatch")
    for phase,key in (("1.5.11","turnover"),("1.5.12","relative"),("1.5.13","risk"),("1.5.14","attribution"),("1.5.15","sensitivity")):
        if report["phases"][phase]!=report["economic_extensions"][key]["status"]:raise ValueError("Economic extension phase mismatch")
    for phase,key in (("1.0.8","calendar"),("1.0.9","inception"),("1.5.6.3","extended_regime"),("1.5.10","sort_backtest")):
        if report["phases"][phase]!=report["calendar_economic"][key]["status"]:raise ValueError("Calendar economic phase mismatch")
    for phase,key in (("1.0.5","recovery"),("1.0.6","isolation"),("1.0.7","coverage"),("1.5.6.2","revalidation")):
        if report["phases"][phase]!=report["benchmark_recovery"][key]["status"]:raise ValueError("Benchmark recovery phase mismatch")
    for phase,key in (("1.5.6.1","regime_audit"),("1.5.7","ablation"),("1.5.8","ranking"),("1.5.9","stability")):
        if report["phases"][phase]!=report["oos_extensions"][key]["status"]:raise ValueError("OOS extensions phase mismatch")
    for phase,key in (("1.5.4","holdout"),("1.5.5","walkforward"),("1.5.6","regime")):
        if report["phases"][phase]!=report["panel_oos"][key]["status"]:raise ValueError("Panel OOS phase mismatch")
    for phase,key in (("1.4.4","mundlak_sensitivity"),("1.5.1","walkforward"),("1.5.2","walkforward_loss_tests"),("1.5.3","economic_validation")):
        if report["phases"][phase]!=report[key]["status"]:raise ValueError("Research phase mismatch")
    if report["phases"]["1.5"]!="PARTIAL":raise ValueError("Certified validation remains blocked")
    return True

def _build_report(nav,raw_tx,adjusted,market,bmarket,governance,captured,*,weeks=208,observed_at=None,min_sample=52,diagnostic_lags=None,extended_inputs=None,load_research_artifacts=False):
    research_bmarket,alignment=timed('build.benchmark_alignment',align_benchmark_history,market,bmarket,governance)
    panel=timed('build.panel',build_panel,nav,raw_tx,adjusted,market,research_bmarket,governance,captured,weeks=weeks,observed_at=observed_at)
    for a in panel["assets"]:
        if a["kind"]=="benchmark":
            row=next((r for r in alignment["rows"] if r["bucket"]==a["bucket"]),{})
            if row.get("status")=="REUSED_FULL_ASSET_SERIES":a["source"]="whole verified asset series: "+str(row.get("source_ticker"))
    cohorts=timed('build.cohorts',panel_cohorts,panel)
    if diagnostic_lags is None:
        config=Path(__file__).resolve().parents[1]/"config/econometrics_diagnostics.json"
        diagnostic_lags=json.loads(config.read_text(encoding="utf-8"))["lags"]
    diag=timed('build.diagnostics',build_diagnostics,panel,min_sample=min_sample,lags=diagnostic_lags)
    cross=timed('build.cross_asset',cross_asset_summary,panel,diag)
    runtime_reuse=timed('build.incremental_plan',prepare_incremental,panel,cross)
    timed('build.parallel_prewarm',prewarm,panel,cross)
    models=timed('build.models',build_models,panel,cross)
    volatility=timed('build.volatility',build_volatility,panel,cross)
    advanced=timed('build.advanced',build_advanced,panel,cross)
    dashboard=timed('build.dashboard',build_dashboard,panel,models,volatility)
    regression=timed('build.regression',build_regression,panel,cross)
    outliers=timed('build.outliers',model_outliers,panel,models,volatility)
    cov,cre,robustness=timed('build.panel_extensions',panel_extensions,panel,cross)
    mundlak=timed('build.mundlak',build_mundlak_sensitivity,panel,cross)
    factor=timed('build.panel_factor',build_panel_factor_research,panel,cross)
    walk=timed('build.walkforward',build_walkforward,panel,cross)
    loss_tests=timed('build.loss_tests',build_loss_tests,walk)
    economic=timed('build.economic',build_economic,panel,walk)
    panel_oos=timed('build.panel_oos',build_panel_oos,panel,cross)
    oos_ext=timed('build.oos_extensions',build_oos_extensions,panel,cross,panel_oos,alignment)
    recovery=timed('build.benchmark_recovery',build_benchmark_recovery,governance.get('alignment',{}),panel,panel_oos,oos_ext,factor,robustness)
    cal_econ=timed('build.calendar_economic',build_calendar_economic,panel,cross,panel_oos,recovery)
    econ_ext=timed('build.economic_extensions',build_economic_extensions,panel,panel_oos)
    risk_econ=timed('build.risk_economic',build_risk_economic,panel,cross,panel_oos)
    joint=timed('build.joint_risk',build_joint,panel,panel_oos)
    repair=timed('build.repair_diagnostics',build_repair_diagnostics,panel,cross,advanced,panel_oos)
    history=timed('build.extended_history',extended_history,panel,nav,raw_tx,governance,captured,extended_inputs)
    daily=timed('build.daily_nav_reconstruction',daily_nav,nav,raw_tx,adjusted,market)
    vintage=timed('build.vintage_audit',vintage_audit,panel,history)
    cash=timed('build.cash_audit',cash_audit,daily,cash_evidence(raw_tx,market,captured))
    extended_cov=timed('build.extended_covariance',extended_covariance,history,advanced)
    cash_root=timed('build.cash_root_audit',cash_root_audit,cash,capture_mark_evidence(captured))
    gap_evidence=gap_source_evidence(history,extended_cov,extended_inputs[0] if isinstance(extended_inputs,(tuple,list)) else None)
    gaps=timed('build.covariance_gap_audit',gap_audit,history,extended_cov,gap_evidence)
    rolling=timed('build.rolling_covariance',rolling_covariance,history,extended_cov)
    persistence=timed('build.garch_persistence_audit',persistence_audit,rolling)
    cutoff=timed('build.valuation_cutoff_audit',cutoff_reconciliation,daily,cash)
    precision=timed('build.ledger_precision_audit',precision_audit,cash)
    dual=timed('build.dual_basis_nav',dual_basis,daily)
    hybrid,shrinkage=timed('build.covariance_extensions',covariance_extensions,history,rolling)
    ae=timed('build.score_evidence',score_evidence) if load_research_artifacts else {"status":"UNAVAILABLE","shallow":None,"revisions":[]}
    he=timed('build.holdings_evidence',holdings_evidence,panel) if load_research_artifacts else {"snapshots":[],"rejected_counts":{}}
    alpha=timed('build.existing_alpha_validation',alpha_validation,panel,ae)
    overlap=timed('build.overlap_regression',overlap_regression,panel,he)
    prospective=blank_prospective()
    prospective_economic=blank_prospective_economic()
    allowed=pit_training_rows(panel,panel["observed_at"])
    if allowed:raise ValueError("Unexpected PIT admission in current-vintage adapter")
    counts=dict(Counter(r["status"] for r in diag["series"]))
    c=panel["coverage"]
    gov={"status":"RESEARCH_ONLY","historical_pit_training_rows":0,"forecast_permission":False,"economic_validation_permission":False,
         "approval_status":"NOT_SUBMITTED","blocking_reasons":["HISTORICAL_MARKET_VINTAGE_UNVERIFIED","HISTORICAL_INVESTABLE_UNIVERSE_UNVERIFIED","NO_CERTIFIED_PIT_MODEL_OOS_VALIDATION","NO_COST_AWARE_ECONOMIC_VALIDATION"],
         "integration_contract":{"feature_store":"scripts/build_forecast_feature_store.py (latest daily features remain unchanged)",
             "alpha_sandbox":"scripts/build_alpha_research_sandbox.py (committed historical score revisions only; no backfill or certified PIT)",
             "canonical_market":"scripts/build_performance_attribution.py::load_market / performance_market_data / performance_coverage / performance_portfolio_risk",
             "universe":"scripts/performance_oos_extensions.py::ledger_universe; retrospective membership only",
             "walk_forward":"scripts/cost_walk_forward.py / performance_dynamic_oos.py (future statistical adapters; currently blocked)",
             "optimizer":"No econometrics input to production expected returns, weights or optimizer",
             "governance":"Private research status; existing public optimizer governance/approval chain unchanged"}}
    summary="\n".join(["# Financial Econometrics 1.0.1–1.5.20","",
        "- Status: RESEARCH_ONLY (historical vintage not certified)",
        "- NAV as of: "+panel["nav_as_of"],"- Frequency: Saturday decisions, Friday-or-earlier marks",
        "- Asset series: "+str(c["asset_count"]),"- Grid observations: "+str(c["observations"]),
        "- Balanced total-return dates (all retrospective assets): "+str(len(c["balanced_total_return_dates"])),
        "- Original archived price observations: "+str(c["archived_price_observations"]),"- Certified historical PIT training rows: 0","- Diagnostic status counts: "+str(counts),
        "- Diagnostics revision: 1.1.2; configured lags: "+str(diag["requested_lags"]),"- Time-series revision: 1.2.2; complete candidate grid: "+str(len(models["orders"])),"- Prediction interval phase: "+interval_phase_status(models),"- Retrospective model status counts: "+str(models["status_counts"]),"- Retrospective volatility status counts: "+str(volatility["status_counts"]),"- Advanced volatility 1.3.5: "+advanced["diagnostics"]["status"],"- Conditional VaR/ES 1.3.6: "+advanced["tail_backtesting"]["status"],"- Conditional covariance 1.3.7: "+advanced["covariance"]["status"],"- Panel regression status: "+regression["status"],"- Panel complete-case observations: "+str(regression["sample"]["observations"]),"- Covariance diagnostics: "+cov["status"],"- Mundlak: "+cre["status"],"- Panel robustness: "+robustness["status"],"- Fama–MacBeth 1.4.5: "+factor["fama_macbeth"]["status"],"- Multi-horizon panel 1.4.6: "+factor["multi_horizon"]["status"],"- IC / Rank IC / proxy alpha 1.4.7: "+factor["factor_power"]["status"],"- Retrospective walk-forward: "+walk["status"],"- Matched loss tests: "+loss_tests["status"],"- Hypothetical economic sensitivity: "+economic["status"],"- Fixed panel holdout 1.5.4: "+panel_oos["holdout"]["status"],"- Purged panel walk-forward 1.5.5: "+panel_oos["walkforward"]["status"],"- Regime-dependent validation 1.5.6: "+panel_oos["regime"]["status"],"- Regime coverage 1.5.6.1: "+oos_ext["regime_audit"]["status"],"- Benchmark recovery 1.0.5: "+recovery["recovery"]["status"],"- Source isolation 1.0.6: "+recovery["isolation"]["status"],"- Benchmark history coverage 1.0.7: "+recovery["coverage"]["status"],"- Regime revalidation 1.5.6.2: "+recovery["revalidation"]["status"],"- Calendar audit 1.0.8: "+cal_econ["calendar"]["status"],"- Inception coverage 1.0.9: "+cal_econ["inception"]["status"],"- Extended regimes 1.5.6.3: "+cal_econ["extended_regime"]["status"],"- Delayed cost-aware sort 1.5.10: "+cal_econ["sort_backtest"]["status"],"- Turnover-aware 1.5.11: "+econ_ext["turnover"]["status"],"- Benchmark-relative 1.5.12: "+econ_ext["relative"]["status"],"- Risk-adjusted 1.5.13: "+econ_ext["risk"]["status"],"- Exposure and active attribution 1.5.14: "+econ_ext["attribution"]["status"],"- Economic sensitivity 1.5.15: "+econ_ext["sensitivity"]["status"],"- Volatility matching 1.5.16: "+risk_econ["volatility"]["status"],"- Relative beta matching 1.5.17: "+risk_econ["beta"]["status"],"- Constrained portfolio sort 1.5.18: "+risk_econ["constrained"]["status"],"- Regime economics 1.5.19: "+risk_econ["regime"]["status"],"- Joint risk 1.5.18.1: "+joint["status"],"- Covariance failure audit 1.3.7.1: "+repair["covariance"]["status"],"- Beta coverage 1.5.17.1: "+repair["beta_coverage"]["status"],"- Beta revalidation 1.5.17.2: "+repair["beta_revalidation"]["status"],"- Prospective 1.5.20: "+prospective["status"],"- Feature ablation 1.5.7: "+oos_ext["ablation"]["status"],"- OOS ranking 1.5.8: "+oos_ext["ranking"]["status"],"- Coefficient stability 1.5.9: "+oos_ext["stability"]["status"],"- Forecast / optimizer / execution permission: false","",
        "No price or current-feature imputation. No market vintage or universe certification. Portfolio series uses linked recorded Dietz returns, not price levels."])
    report={"version":"1.5.20","status":"RESEARCH_ONLY","research_only":True,"execution_permission":False,"trade_signal_enabled":False,
            "production_optimizer_enabled":False,"official_expected_returns_enabled":False,"model_promotion_enabled":False,
            "panel":panel,"runtime_reuse":runtime_reuse,"diagnostics":diag,"governance":gov,"summary_markdown":summary,
            "benchmark_alignment":alignment,"benchmark_recovery":recovery,"calendar_economic":cal_econ,"economic_extensions":econ_ext,"risk_economic":risk_econ,"joint_risk":joint,"repair_diagnostics":repair,"prospective":prospective,"panel_cohorts":cohorts,"cross_asset_summary":cross,"time_series_models":models,"volatility_models":volatility,"advanced_volatility":advanced,"model_validation_dashboard":dashboard,"panel_regression":regression,"model_failure_diagnostics":outliers,"panel_covariance_diagnostics":cov,"panel_mundlak":cre,"panel_robustness":robustness,"mundlak_sensitivity":mundlak,"panel_factor_research":factor,"walkforward":walk,"walkforward_loss_tests":loss_tests,"economic_validation":economic,"panel_oos":panel_oos,"oos_extensions":oos_ext,
            "pit_evidence_audit":blank_pit_audit(panel),
            "vintage_archive":{"version":"1.0.3","status":"NOT_ATTEMPTED","execution_permission":False,"historical_universe_certified":False,"historical_pit_training_rows":0},
            "phases":{"1.0":"PARTIAL","1.0.1":"RESEARCH_ONLY","1.0.2":"RESEARCH_ONLY","1.0.3":"NOT_ATTEMPTED","1.0.4":"PARTIAL","1.0.5":recovery["recovery"]["status"],"1.0.6":recovery["isolation"]["status"],"1.0.7":recovery["coverage"]["status"],"1.0.8":cal_econ["calendar"]["status"],"1.0.9":cal_econ["inception"]["status"],"1.1":diag["status"],"1.1.1":"RESEARCH_ONLY","1.1.2":diag["status"],"1.2":models["status"],"1.2.1":models["status"],"1.2.2":interval_phase_status(models),"1.3":volatility["status"],"1.3.3":dashboard["status"],"1.3.4":outliers["status"],"1.3.5":advanced["diagnostics"]["status"],"1.3.6":advanced["tail_backtesting"]["status"],"1.3.7":advanced["covariance"]["status"],"1.4":regression["status"],"1.4.1":cov["status"],"1.4.2":cre["status"],"1.4.3":robustness["status"],"1.4.4":mundlak["status"],"1.4.5":factor["fama_macbeth"]["status"],"1.4.6":factor["multi_horizon"]["status"],"1.4.7":factor["factor_power"]["status"],"1.5":"PARTIAL","1.5.1":walk["status"],"1.5.2":loss_tests["status"],"1.5.3":economic["status"],"1.5.4":panel_oos["holdout"]["status"],"1.5.5":panel_oos["walkforward"]["status"],"1.5.6":panel_oos["regime"]["status"],"1.5.6.1":oos_ext["regime_audit"]["status"],"1.5.6.2":recovery["revalidation"]["status"],"1.5.6.3":cal_econ["extended_regime"]["status"],"1.5.7":oos_ext["ablation"]["status"],"1.5.8":oos_ext["ranking"]["status"],"1.5.9":oos_ext["stability"]["status"],"1.5.10":cal_econ["sort_backtest"]["status"],"1.5.11":econ_ext["turnover"]["status"],"1.5.12":econ_ext["relative"]["status"],"1.5.13":econ_ext["risk"]["status"],"1.5.14":econ_ext["attribution"]["status"],"1.5.15":econ_ext["sensitivity"]["status"],"1.5.16":risk_econ["volatility"]["status"],"1.5.17":risk_econ["beta"]["status"],"1.5.18":risk_econ["constrained"]["status"],"1.5.19":risk_econ["regime"]["status"],"1.5.18.1":joint["status"],"1.5.20":prospective["status"],"1.3.7.1":repair["covariance"]["status"],"1.5.17.1":repair["beta_coverage"]["status"],"1.5.17.2":repair["beta_revalidation"]["status"],"1.6":"PARTIAL"}}
    report["prospective_economic"]=prospective_economic
    report["phases"]["1.5.21"]=prospective_economic["status"]
    report["extended_history"]=history
    report["daily_nav_reconstruction"]=daily
    report["historical_vintage_audit"]=vintage
    report["historical_cash_audit"]=cash
    report["extended_covariance_revalidation"]=extended_cov
    report["cash_root_cause_audit"]=cash_root
    report["covariance_gap_audit"]=gaps
    report["rolling_covariance"]=rolling
    report["garch_persistence_audit"]=persistence
    report["valuation_cutoff_audit"]=cutoff
    report["ledger_precision_audit"]=precision
    report["dual_basis_nav"]=dual
    report["hybrid_covariance"]=hybrid
    report["shrinkage_covariance"]=shrinkage
    report["existing_alpha_validation"]=alpha
    report["overlap_regression"]=overlap
    report["phases"].update({"1.3.7.6":hybrid["status"],"1.3.7.7":shrinkage["status"],"1.4.8":alpha["status"],"1.4.9":overlap["status"]})
    report["summary_markdown"]+="\n"+"\n".join(["1.3.7.6: "+hybrid["status"],"1.3.7.7: "+shrinkage["status"],"1.4.8: "+alpha["status"],"1.4.9: "+overlap["status"]])
    report["phases"].update({"1.3.7.3":gaps["status"],"1.3.7.4":rolling["status"],"1.3.7.5":persistence["status"],"1.0.11.3":cutoff["status"],"1.0.11.4":precision["status"],"1.0.11.5":dual["status"]})
    report["summary_markdown"]+="\n"+"\n".join(["1.3.7.3: "+gaps["status"],"1.3.7.4: "+rolling["status"],"1.3.7.5: "+persistence["status"],"1.0.11.3: "+cutoff["status"],"1.0.11.4: "+precision["status"],"1.0.11.5: "+dual["status"]])
    report["phases"].update({"1.3.7.2":extended_cov["status"],"1.0.11.2":cash_root["status"]})
    report["summary_markdown"]+="\n- Extended covariance 1.3.7.2: "+extended_cov["status"]+"\n- Cash root audit 1.0.11.2: "+cash_root["status"]
    report["phases"].update({"1.0.10":history["status"],"1.0.11":daily["status"],
                             "1.0.10.1":vintage["status"],"1.0.11.1":cash["status"]})
    report["summary_markdown"]+="\n- Historical vintage audit 1.0.10.1: "+vintage["status"]+"\n- Historical cash audit 1.0.11.1: "+cash["status"]
    report["summary_markdown"]+="\n- Extended history 1.0.10: "+history["status"]+"\n- Reconstructed daily NAV 1.0.11: "+daily["status"]
    report['model_lifecycle']=timed('build.lifecycle_initial',initial_lifecycle,report)
    report['phases'].update(report['model_lifecycle']['phases'])
    report['phases']['1.6']=report['model_lifecycle']['status']
    timed('validate.initial_report',validate_report,report)
    return report


def build_report(*args,**kwargs):
    runtime=CURRENT.get()
    if runtime is not None:
        runtime.validation_failure_stage=None
        runtime.validation_failure_reason=None
    try:return _build_report(*args,**kwargs)
    except Exception as exc:
        if runtime is None or runtime.prior is None or not runtime.reused:raise
        # Only previously consumed prior data may justify a fallback.
        # The fit/diagnostic caches contain current-run computations only.
        stage=runtime.validation_failure_stage or "BUILD_OTHER"
        reason=runtime.validation_failure_reason or safe_reuse_reason(exc)
        runtime.reuse_reasons["fallback:"+stage+":"+reason]+=1
        runtime.incremental_fallbacks+=1
        runtime.incremental_status="FULL_REBUILD"
        abandon_current_reuse(runtime)
        print("ECON_INCREMENTAL_FALLBACK_FULL_REBUILD",stage,reason,flush=True)
        runtime.prior=None
        runtime.reusable={}
        runtime.prior_predictions={}
        runtime.validation_failure_stage=None
        runtime.validation_failure_reason=None
        return _build_report(*args,**kwargs)
