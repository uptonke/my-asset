import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
const require=createRequire(path.join(process.env.UI_DEPS,'package.json'));
const {chromium}=require('playwright');
const root=path.resolve(process.env.UI_ROOT||'.'), out=path.resolve(process.env.UI_OUTPUT||'ui-results');
fs.mkdirSync(out,{recursive:true});
const deps=path.join(process.env.UI_DEPS,'node_modules');
const hasEcon=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('id="research-econometrics"');
const hasPerfControl=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('id="perf-report-control"');
const hasPerf102=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('!perfDispatchAuthorized');
const hasStat093=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('aria-label="圖表情境 rf"');
const hasResearchDashboard=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('id="econ-research-dashboard-v1711"');
const hasAgent=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('id="research-agent"');
const hasWeeklyBrief=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('id="aos-weekly-brief"');
const hasCloudDaily=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('id="cloud-daily"');
const hasCloudTasks=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('id="cloud-tasks"');
const hasCloudReview=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('id="cloud-review"');
if(!process.env.UI_ROOT)assert.ok(hasCloudDaily,'Candidate must contain cloud daily reader');
const hasLite=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('id="aos-lite-test"');
const hasAgentTabs=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('agent1711');
if(!process.env.UI_ROOT)assert.ok(hasEcon,'Candidate must contain ECON workspace');
const hasCloseout=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('id="audt-closeout"');
const hasCompactAudit=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('audt-compact-kpis');
const hasResponsive=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('id="terminal-skip-main"');
const hasIa=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('id="port-nav-change"');
const hasUiReadiness=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('data-portfolio-readiness');
const hasNavPolish=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('class="nav-change-mobile"');
const hasVisual130=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('100-ui-visual-system.css?v=ui-v130');
const hasVisual140=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('101-ui-workspace-refinement.css?v=ui-v140');
const hasFinal200=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('UI 2.0.0 RC1</span>');
const hasUi500=fs.readFileSync(path.join(root,'index.html'),'utf8').includes('UI 5.0.0</span>');
const hasNavCloseout=hasUi500||hasVisual130||fs.readFileSync(path.join(root,'index.html'),'utf8').includes('UI v4.7.9.8</span>');
const origin='http://localhost:4173';
const hasDetail=fs.existsSync(path.join(root,'assets/js/agent-cro-selection-v191.mjs'));
const hasStatGovernance=fs.existsSync(path.join(root,'assets/js/agent-statistical-governance-v192.mjs'));
const hasNavSampleAudit=fs.existsSync(path.join(root,'assets/js/agent-nav-sample-audit-v193.mjs'));
const hasNavResearchLanes=fs.existsSync(path.join(root,'assets/js/agent-nav-research-lanes-v194.mjs'));
const hasCashReconciliation=fs.existsSync(path.join(root,'assets/js/agent-cash-reconciliation-v195.mjs'));
const hasNavRemediation=fs.existsSync(path.join(root,'assets/js/agent-nav-remediation-v196.mjs'));
const hasUncertainty=fs.existsSync(path.join(root,'assets/js/agent-stat-uncertainty-v197.mjs'));
const hasAutoGuard=fs.existsSync(path.join(root,'assets/js/agent-autonomous-guard-v1910.mjs'));
const fixtureHealth={nav_date:'2026-01-10',verified_weeks:1,gate:'ELIGIBLE',coverage:{RETURN:'PARTIAL_CERTIFIED_WINDOW'},
 cross_module_preview:Object.fromEntries(['PORT','HOLD','MON','LEDG','PERF','ATTR','RISK','RCTL','MKT','ECON','OPT','AGENT','ALOC','AUDT'].map(m=>[m,{registered:1,candidates:1,blocked:0,unavailable:0,status:'CANDIDATE_ONLY'}])),
 cro_review_preview:{version:'CRO_REVIEW_V191',legacy_count:1,matched_count:1,mismatch_count:0,review_count:1,focus_count:1,overlap:0,legacy_focus:['RET_MWR'],review_focus:['ALOC_BAND_BREACH_COUNT']}};
const fixtureReceipt={mode:'DRY_RUN',lane:'SHADOW',run_id:'1',run_attempt:1,finished_at:'2026-01-11T00:00:00Z',status:'PASS',reason:'SHADOW_DRY_RUN_PASS',
 health:{...fixtureHealth,health_compaction:'HASHES_OMITTED'},research_detail_v191:{version:'CRO_RESEARCH_DETAIL_V1918',nav_date:'2026-01-10',health:fixtureHealth,
 selection:{contract:'CRO_REVIEW_SELECTION_V191',provider_permission:false,execution_permission:false,eligible_count:2,
 legacy_details:[{id:'RET_MWR',value:2,unit:'%',basis:'CERTIFIED_CONTIGUOUS_NAV_PANEL',quality:'RECOMPUTED_RESEARCH',sample_weeks:1}],
 review_details:[{id:'ALOC_BAND_BREACH_COUNT',value:3,unit:'',basis:'CAPTURED_POLICY_SCREEN',quality:'REPORT_BOUND_RESEARCH',sample_weeks:null}]}}};
// Preserve the historical receipt fixture for base-version acceptance.
if(hasStatGovernance){
 const diagnostic=(id,value,unit,n,reason)=>({id,value,unit,sample_count:n,minimum:52,status:'DIAGNOSTIC_ONLY',
  reason,annualized:true,uncertainty:'INSUFFICIENT_OR_UNVERIFIED'});
 fixtureReceipt.research_detail_v191.selection.eligible_count=1;
 fixtureReceipt.research_detail_v191.selection.statistical_governance={
  version:'CRO_STATISTICAL_GOVERNANCE_V192',
  rows:[diagnostic('RET_MWR',2,'%',1,'SHORT_ANNUALIZATION'),
   diagnostic('RET_DIETZ',30,'%',2,'SHORT_ANNUALIZATION'),
   diagnostic('EFF_SHARPE',-3,'',2,'INSUFFICIENT_SAMPLE')],
  legacy_focus_eligible:[],prior_review_focus:['ALOC_BAND_BREACH_COUNT','RET_MWR'],
  governed_review_focus:['ALOC_BAND_BREACH_COUNT']
 };
}
if(hasNavSampleAudit){
 const anchor='2026-01-10',OK='RECORDED_AUTOMATED_RECONCILED';
 const anchors=Array.from({length:53},(_,i)=>[new Date(Date.parse(anchor)-i*604800000).toISOString().slice(0,10),
  [0,1,2,4,5].includes(i)?OK:i===3?'ANCHOR_NOT_AUTOMATED':'NAV_MISSING']);
 const nav_break={date:anchors[3][0],reason:anchors[3][1]};
 fixtureHealth.verified_weeks=2;
 fixtureHealth.nav_break=nav_break;
 fixtureReceipt.health.verified_weeks=2;
 fixtureReceipt.health.nav_break=nav_break;
 const selection=fixtureReceipt.research_detail_v191.selection;
 selection.legacy_details[0].sample_weeks=2;
 selection.statistical_governance.rows[0].sample_count=2;
 fixtureHealth.nav_sample_audit={version:'CRO_NAV_SAMPLE_AUDIT_V193',nav_date:anchor,anchors,
  verified_weeks:2,risk_weeks:2,psr_weeks:null,alpha_weeks:null,first_break:anchors[3],
  remaining_26:24,remaining_52:50,certified_anchors:5,missing_anchors:47,duplicate_anchors:0,
  recorded_uncertified_anchors:1,unused_certified_endpoint_pairs:1};
}
if(hasNavResearchLanes){
 const a=fixtureHealth.nav_sample_audit,rf=1.5;
 const bases=['CERTIFIED_ACTUAL','RECORDED_HISTORICAL','RECONSTRUCTED_HISTORICAL'];
 const actual=[.02,-.01],recorded=[.02,-.01,.005,null,.01],recon=[.018,-.009,.004,.003];
 const rows=Array.from({length:52},(_,i)=>[a.anchors[i][0],actual[i]??null,recorded[i]??null,recon[i]??null,
  i<recon.length?'OK':'DAILY_GAP',i<3?[.5,-.2,0][i]:null]);
 const mean=xs=>xs.reduce((x,y)=>x+y,0)/xs.length;
 const lane=(basis,xs,valid,qualification)=>{
  const n=xs.length,avg=mean(xs),sd=Math.sqrt(xs.reduce((x,y)=>x+(y-avg)**2,0)/(n-1)),linked=xs.reduce((x,y)=>x*(1+y),1);
  return {basis,valid_intervals:valid,start:a.anchors[n][0],end:a.nav_date,weeks:n,linked_dietz_pct:100*(linked-1),
   annualized_dietz_pct:100*(linked**(365.25/(7*n))-1),annualized_vol_pct:sd*Math.sqrt(52)*100,
   sharpe:(avg-Math.expm1(Math.log1p(rf/100)/52))/sd*Math.sqrt(52),qualification};
 };
 const lanes=[lane(bases[0],actual,2,'ACTUAL_POLICY_ONLY'),lane(bases[1],recorded.slice(0,3),4,'DIAGNOSTIC_ONLY'),
  lane(bases[2],recon,4,'DIAGNOSTIC_ONLY')];
 const comparisons=[[1,2],[1,3],[2,3]].map(([i,j])=>{
  const ds=rows.filter(r=>r[i]!==null&&r[j]!==null).map(r=>100*(r[j]-r[i]));
  return {left:bases[i-1],right:bases[j-1],matched_weeks:ds.length,mean_diff_pp:mean(ds),mean_abs_diff_pp:mean(ds.map(Math.abs)),max_abs_diff_pp:Math.max(...ds.map(Math.abs))};
 });
 fixtureHealth.nav_research_lanes={version:'CRO_NAV_LANES_V194',nav_date:a.nav_date,rf_pct:rf,reconstruction_source:'VERIFIED_ECON_DETAIL',
  detail_sha256:'a'.repeat(64),rows,lanes,comparisons,nav_residuals:{matched_endpoints:3,mean_abs_nav_diff_pct:.7/3,max_abs_nav_diff_pct:.5},
  research_only:true,execution_permission:false,ranking_permission:false};
 const g=fixtureReceipt.research_detail_v191.selection.statistical_governance.rows;
 g.find(r=>r.id==='RET_DIETZ').value=lanes[0].annualized_dietz_pct;
 g.find(r=>r.id==='EFF_SHARPE').value=lanes[0].sharpe;
}
if(hasCashReconciliation){
 const l=fixtureHealth.nav_research_lanes,baseline=l.rows.map(r=>r[3]),recorded=l.rows.map(r=>r[2]);
 const mask='U'.repeat(329)+'N'.repeat(7)+'P'.repeat(29),dateAt=i=>new Date(Date.parse(l.nav_date)-(364-i)*86400000).toISOString().slice(0,10);
 const p=baseline.flatMap((x,j)=>x!==null&&recorded[j]!==null?[100*(x-recorded[j])]:[]);
 const {weeks,linked_dietz_pct,annualized_dietz_pct,annualized_vol_pct,sharpe}=l.lanes[2];
 const scenarios=['BASELINE','OFFSET_PLUS_5000','OFFSET_PLUS_10000','WINDOW_MINIMUM_OFFSET'].map((id,i)=>({
  id,shift_twd:[0,5000,10000,100][i],negative_days:i===0?7:0,returns:baseline.slice(),weeks,linked_dietz_pct,annualized_dietz_pct,annualized_vol_pct,sharpe,
  latest_nav_twd:10050+[0,5000,10000,100][i],latest_nav_diff_twd:50+[0,5000,10000,100][i],valid_weeks:4,recorded_pairs:p.length,recorded_mae_pp:p.reduce((a,b)=>a+Math.abs(b),0)/p.length,baseline_pairs:4,baseline_mean_diff_pp:0
 }));
 fixtureHealth.cash_reconciliation={version:'CRO_CASH_RECONCILIATION_V195',nav_date:l.nav_date,detail_sha256:l.detail_sha256,
  anchor_date:dateAt(329),opening_offset_twd:-20,minimum_cash_twd:-100,latest_recorded_nav_twd:10000,daily_mask:mask,negative_days:7,
  episodes:[[dateAt(329),dateAt(335),7]],triggers:[{date:dateAt(329),net_flow_twd:-100,flows_twd:[0,0,0,0,0,-100,0],event_count:1,closing_cash_twd:-100}],
  diagnostics:{ledger_events:3,duplicate_candidate_groups:0,duplicate_candidate_excess:0,unknown_type_events:0,currency_mismatch_events:0,currency_unverified_events:0,
   unverified_settlement_events:3,unverified_fx_events:3,bridge_max_error_twd:0,decimal_max_error_twd:0,cent_rounding_max_delta_twd:0,
   cutoff_pairs:1,prior_mae_twd:10,eod_mae_twd:12,audt_status:'UNAVAILABLE',audt_intervals:0,audt_timing_pairs:0},
  scenarios,research_only:true,execution_permission:false,ranking_permission:false,ledger_write_permission:false};
}
if(hasNavRemediation){
 const l=fixtureHealth.nav_research_lanes,c=fixtureHealth.cash_reconciliation,end=Date.parse(l.nav_date),DAY=86400000,WEEK=7*DAY;
 const {metrics}=await import(path.join(root,'assets/js/agent-nav-research-lanes-v194.mjs'));
 const dateAt=i=>new Date(end-(364-i)*DAY).toISOString().slice(0,10),weekAt=i=>new Date(end-i*WEEK).toISOString().slice(0,10);
 const windowFor=xs=>{
  const segments=[];for(let i=0;i<xs.length;i++){if(xs[i]===null)continue;const start=i;while(i+1<xs.length&&xs[i+1]!==null)i++;segments.push([start,i+1]);}
  const describe=p=>({start:p?weekAt(p[1]):null,end:p?weekAt(p[0]):null,...metrics(p?xs.slice(...p):[],l.rf_pct)});
  const longest=segments.slice().sort((a,b)=>(b[1]-b[0])-(a[1]-a[0])||a[0]-b[0])[0];
  return {valid_weeks:xs.filter(x=>x!==null).length,latest:describe(segments[0]?.[0]===0?segments[0]:null),longest:describe(longest)};
 };
 const gap=dateAt(335),capture=dateAt(336),bucket=Date.parse(gap)/1000;
 const proof={version:'2.4.13',policy:'crypto_usd_spot_utc_v2412',source:'Coinbase Exchange spot USD',cross_check_source:'Kraken spot USD',
  instrument_id:'BTC-USD',currency:'USD',basis:'completed_utc_spot_close',expected_session:gap,bucket_start_utc:bucket,bucket_end_utc:bucket+86400,
  venue_limit:.005,reference_limit:.01,overlap_count:6,venue_max_gap:.001,reference_max_gap:.002,target_gap:0,coinbase_close:335,kraken_close:335};
 const days=Array.from({length:8},(_,j)=>[10000+10*j,j===7?0:-100,0]);
 const preview_returns=c.scenarios.map((s,j)=>{const xs=s.returns.slice();if(j>0)xs[4]=Math.round(170/(9900+s.shift_twd)*1e10)/1e10;return xs;});
 const scenarios=c.scenarios.map((s,j)=>{
  const xs=preview_returns[j],old=s.returns,before=windowFor(old),after=windowFor(xs);
  const pairs=xs.flatMap((x,i)=>x!==null&&l.rows[i][2]!==null?[Math.abs(100*(x-l.rows[i][2]))]:[]);
  const {start:unusedStart,end:unusedEnd,...latest}=after.latest;
  return {id:s.id,shift_twd:s.shift_twd,before,after,restored_weeks:j?[weekAt(4)]:[],
   comparison:{...latest,valid_weeks:after.valid_weeks,recorded_pairs:pairs.length,recorded_mae_pp:pairs.length?pairs.reduce((a,b)=>a+b,0)/pairs.length:null,
    baseline_pairs:before.valid_weeks,baseline_mean_diff_pp:before.valid_weeks?0:null}};
 });
 fixtureHealth.nav_remediation={version:'CRO_NAV_REMEDIATION_V196',nav_date:l.nav_date,detail_sha256:l.detail_sha256,
  gap_count:1,gaps:[[gap,'BTC-USD','MISSING_PRICE']],patches:[{date:gap,capture_date:capture,captured_at:capture+'T02:30:00Z',
   mark_twd:10060,cash_twd:-100,symbols:['BTC-USD'],proofs:[proof],basis:'CAPTURED_FULL_DAY_MARKS_HYBRID'}],intervals:[[4,days]],
  cash_root:{post_anchor_days:36,zero_offset_negative_days:0,offset_only_negative_days:7,largest_residuals:[[capture,100,0,1]],
   capture_components:[[capture,100,1,9,90,0]],independent_cash_evidence:false},
  source_windows:['CERTIFIED_ACTUAL','RECORDED_HISTORICAL','RECONSTRUCTED_HISTORICAL'].map((basis,i)=>({basis,...windowFor(l.rows.map(r=>r[i+1]))})),
  preview_returns,scenarios,research_only:true,execution_permission:false,ranking_permission:false,ledger_write_permission:false,pit_permission:false};
}
if(hasUncertainty){
 const {buildUncertainty}=await import(path.join(root,'assets/js/agent-stat-uncertainty-v197.mjs'));
 fixtureReceipt.stat_uncertainty_v197=buildUncertainty(fixtureReceipt.research_detail_v191,fixtureReceipt);
}
if(hasAutoGuard){
 const {STAT_RULES}=await import(path.join(root,'assets/js/agent-statistical-governance-v192.mjs'));
 const d=fixtureReceipt.research_detail_v191,review=d.health.cro_review_preview,g=d.selection.statistical_governance;
 const eligible=new Set(g.rows.filter(x=>x.status==='ELIGIBLE_RESEARCH').map(x=>x.id));
 const score=(engine,ids,scope)=>{const blocked=ids.filter(x=>Object.hasOwn(STAT_RULES,x)&&!eligible.has(x));return {engine,scope,focus_ids:ids,contract_valid:true,statistical_blocked_ids:blocked,statistical_gate_pass:!blocked.length,policy_focus_count:ids.filter(x=>x.startsWith('ALOC_')||x.startsWith('AUDT_')).length}};
 const scores=[score('RULE_V3',review.legacy_focus,'LEGACY_NATIVE'),score('CRO_V192',review.review_focus,'GOVERNED_NATIVE')];
 const perms={research_only:true,execution_permission:false,ranking_permission:false,ledger_write_permission:false,pit_permission:false};
 const q={version:'CRO_DECISION_QUALITY_V198',nav_date:d.nav_date,run_id:fixtureReceipt.run_id,run_attempt:1,commit:'a'.repeat(40),input_sha256:'b'.repeat(64),trial_key:'c'.repeat(64),
 input:{nav_date:d.nav_date,source_manifest_sha256:'d'.repeat(64),rows:d.selection.legacy_details.map(x=>[x.id,'RETURN',x.id,x.value,x.unit]),rule_focus_ids:review.legacy_focus},
 scores,pairs:[{left:'RULE_V3',right:'CRO_V192',basis:'DIFFERENT_NATIVE_UNIVERSES',overlap:review.legacy_focus.filter(x=>review.review_focus.includes(x)).length}],
 gemini:{status:'NO_SAVED_RUN'},numeric_claims:'NOT_APPLICABLE_STRUCTURED_IDS',causal_claims:'NOT_APPLICABLE_STRUCTURED_IDS',performance_quality:'NOT_MEASURED',...perms};
 fixtureReceipt.decision_quality_v198=q;
 const c={nav_date:d.nav_date,registered_at:fixtureReceipt.finished_at,trial_key:q.trial_key,input_sha256:q.input_sha256,run_id:q.run_id,run_attempt:1,commit:q.commit,focus:scores.map(x=>({engine:x.engine,focus_ids:x.focus_ids}))};
 const windows=[[4,'2026-02-14','2026-02-22'],[13,'2026-04-18','2026-04-26']].map(([h,end,earliest])=>({cohort_run_id:q.run_id,cohort_attempt:1,cohort_nav_date:d.nav_date,horizon_weeks:h,anchor_date:'2026-01-17',end_date:end,earliest_review:earliest,status:'PENDING',actual_linked_dietz_pct:null,focus_stability:[],focus_stability_basis:'EXACT_FUTURE_NAV_COHORT_ONLY'}));
 fixtureReceipt.prospective_v199={version:'CRO_PROSPECTIVE_V199',nav_date:d.nav_date,run_id:q.run_id,run_attempt:1,quality_trial_key:q.trial_key,as_of:fixtureReceipt.finished_at,registration:c,cohorts:[c],cohort_count:1,new_observations:[],windows,history_limit:400,rolling_weeks:26,evaluation_basis:'FIRST_AVAILABLE_CERTIFIED_ACTUAL_CONTEXT_NOT_ENGINE_RETURN',engine_oos_performance:'NOT_IDENTIFIED_NO_COMPARABLE_ACTIONS',archived_proxy:{status:'LIMIT_OR_READ_UNAVAILABLE',rows:[]},...perms};
 fixtureReceipt.started_at='2026-01-10T23:59:00Z';
 fixtureReceipt.autonomous_guard_v1910={version:'CRO_AUTONOMOUS_GUARD_V1910',run_id:q.run_id,run_attempt:1,trigger:'manual',slot_date:d.nav_date,nav_date:d.nav_date,worker_status:'PASS',worker_reason:'SHADOW_DRY_RUN_PASS',fresh_nav:true,
 module_states:Object.fromEntries(['CORE_DETAIL','NAV_AUDIT','NAV_LANES','CASH_RECONCILIATION','NAV_REMEDIATION','UNCERTAINTY','DECISION_QUALITY','PROSPECTIVE'].map(k=>[k,true])),
 status:'COMPLETE_RESEARCH_RECEIPT',provider_permission:false,automatic_retry_permission:false,...perms};
}
const report={version:'v1.0',financial_econometrics:{version:'1.6.10',storage:'SPLIT_V1',report_id:'synthetic-econ',status:'RESEARCH_ONLY'},nav_as_of:'2026-01-10',generated_at:'2026-01-10T12:30:00Z',
 pnl:{'1W':{status:'RESEARCH_ONLY',start:'2026-01-03',end:'2026-01-10',dietz_return_pct:2.5,actual_pnl_twd:250,external_flow_twd:0,unexplained_twd:0,rows:[]},'1M':{status:'RESEARCH_ONLY',dietz_return_pct:-1.25,actual_pnl_twd:-125,rows:[]}},
 portfolio_policy_monitoring:{status:'DEVIATION_REVIEW',exposure_status:'CAPTURED_RESEARCH_ONLY',active_policy:{version_id:'synthetic-only'},rows:[{bucket:'cash',actual_pct:10,target_pct:5,risk_share_pct:-2,min_pct:0,max_pct:5,deviation_pp:5,band_status:'ABOVE_MAX',risk_minus_capital_pp:-12}]},
 decision_attribution:{nav_bridge:{status:'RESEARCH_ONLY',approved:{status:'INCOMPLETE_SPLIT',complete_weeks:0,original_bf_weeks:0},illustrative:{status:'RESEARCH_ONLY',complete_weeks:30,original_bf_weeks:30,risk:{tracking_error_annual_pct:10,contributions:[{effect:'bridge_endpoint_gap',tracking_error_contribution_pp:2,share_of_tracking_error_pct:20}]}}}},
 point_in_time:{valid_count:1,adjacent_pair_count:0,windows:{},snapshots:[{date:'2026-01-10',status:'CAPTURED'},{date:'2025-12-27',status:'LEGACY'},{date:'2025-12-20',status:'INVALID'}]},
 attribution_quality_gate:{status:'RESEARCH_ONLY',screen_pass_intervals:2,eligible_intervals:4,expected_intervals:5,periods:[],reasons:[]}};
if(hasCloseout)report.actual_portfolio_audit={status:'REVIEW_REQUIRED',findings:[],remediation:{version:'v4.9.18',status:'REVIEW_REQUIRED',nav_as_of:'2026-01-10',open_by_priority:{P0:1,P1:0},verified_checks:[],cases:[{priority:'P0',scope:'CAPTURE',route:'SOURCE',resolution_state:'OPEN',action:'核對',retest:'複驗',evidence:{},additional_research_evidence:{fingerprint_checks:{ledger_fingerprint:'FAIL'}}}],closeout:{status:'RESEARCH_CLOSEOUT_ONLY',legacy_open_count:1,waiting_sample_count:0,research_reconciled_count:0,fingerprint_review_count:1}},source_quality_guard:{status:'NO_DETECTED_REGRESSION',absolute_coverage:{price_benchmark_pct:90,complete_pnl_pct:100},absolute_limits:{min_price_benchmark_coverage_pct:90},alerts:[],regressions:[]},strict_pit_snapshot:{status:'OBSERVATION_TIME_SCREEN_PASS',strict_unmapped_pct:0.9,retrospective_unmapped_pct:0.9,mapped_equity_pct:70,non_equity_pct:29.1,captured_at:'2026-01-10T10:41:00Z',strict_snapshot_selection:[{ticker:'QQQ',held:true,as_of:'2026-01-09',fetched_at:'2026-01-09T21:32:00Z',retrospective_after_capture:true}]},cutoff_audit:{validated_pair_pnl:[{start:'2026-01-03',end:'2026-01-10',baseline_residual_twd:2674.17,aligned_residual_twd:-0.09,materiality_twd:500,material:false,pnl:{rows:[]}}]},cutoff_attribution:{price:{eligible_intervals:1,screen_pass_intervals:1,periods:[]},adjusted:{status:'WAITING_POLICY_EFFECTIVE_HISTORY',eligible_intervals:0}},historical_nav_anomalies:{flagged_count:1,sample_count:3,rows:[{date:'2025-12-27',gap_twd:25000,gap_pct:4.1,robust_z:7.8,flags:['ROBUST_GAP_OUTLIER']}]},capture_fingerprint_diagnostics:{rows:[{date:'2025-12-20',status:'REVIEW_REQUIRED',original_status:'INVALID',checks:{ledger_fingerprint:'FAIL',cash_match:'PASS'}}]}};
// Same synthetic NAV fixture for base and candidate; never use private amounts.
const navFixture={status:'PARTIAL',start:'2026-01-03',end:'2026-01-10',target_start:'2026-01-03',start_lag_days:0,
 start_nav_twd:10000,end_nav_twd:9750,nav_change_twd:-250,actual_pnl_twd:-250,dietz_return_pct:-2.5,
 components_twd:{unexplained_twd:25,fx_twd:1.25,price_twd:-276.20,interaction_twd:-0.05,net_external_flow_twd:0,execution_vs_close_twd:0,unallocated_asset_pnl_twd:0,recorded_other_cashflow_twd:0},
 security_rows:[{ticker:'TEST',bucket:'cash',pnl_twd:-275,status:'DECOMPOSED',price_twd:-276.20,fx_twd:1.25,interaction_twd:-0.05,execution_vs_close_twd:0}],
 bucket_pnl_twd:{cash:-275},cashflow_totals_twd:{},missing:[],identity_error_twd:0,residual_materiality_twd:10};
const residualDustFixture={...navFixture,status:'RESEARCH_ONLY',
 components_twd:{...navFixture.components_twd,price_twd:-251.1999999999,unexplained_twd:-1e-10},
 security_rows:[{...navFixture.security_rows[0],price_twd:-251.1999999999,pnl_twd:-249.9999999999}],
 bucket_pnl_twd:{cash:-249.9999999999}};
report.nav_change_attribution={version:'v4.7.6',status:'PARTIAL',windows:{'1W':navFixture,'LATEST':residualDustFixture},custom_basis:'ADJACENT_OBSERVED_MONEY_SUM',custom_intervals:[navFixture]};
const seed={ledger_data:[],history_data:[],stock_meta:{},settings:{exchangeRate:32.5,liquidityBufferRatio:0,sheetUrl:''},performance_attribution:report};
const vendor=[
 ['vue@3/','vue/dist/vue.global.prod.js'],['npm/chart.js','chart.js/dist/chart.umd.js'],
 ['chartjs-chart-matrix@','chartjs-chart-matrix/dist/chartjs-chart-matrix.min.js'],
 ['PapaParse/','papaparse/papaparse.min.js'],['localforage/','localforage/dist/localforage.min.js'],['mathjs/','mathjs/lib/browser/math.js']];
const researchId='00000000-0000-4000-8000-000000000171';
const researchSummary={version:'ECON_DASHBOARD_V1711',status:'RESEARCH_ONLY',research_only:true,execution_permission:false,ranking_permission:false,model_promotion_permission:false,pit_permission:false,inference_permission:false,historical_search_complete:false,holdout_status:'CONTAMINATED_HOLDOUT',report_id:researchId,commit:'a'.repeat(40),source_sections_sha256:'b'.repeat(64),
 formal:{dsr:'BLOCKED_INCOMPLETE_TRIAL_REGISTRY',pbo:'BLOCKED_NO_ADMITTED_TRIAL_FAMILY',rc:'BLOCKED_NO_ADMITTED_TRIAL_FAMILY',spa:'BLOCKED_NO_ADMITTED_TRIAL_FAMILY'},
 registry:{status:'READINESS_DIAGNOSTIC',reason:null,count:2,independent_trial_count:null,families:[{lane:'optimizer',status:'EXPORTED_RECORDS_INDEXED',count:2,status_counts:{OK:1,HOLD_INFEASIBLE:1}}]},
 forward:{status:'REGISTERED',admission:'COLLECTING',protocol:'ECON_PANEL_FORWARD_48_V1',protocol_sha256:'c'.repeat(64),registered_at:'2026-12-13T13:00:00Z',as_of:'2026-12-13T13:00:00Z',start:'2026-12-19',last_signal:'2027-11-13',end:'2028-02-05',scheduled_archive_weeks:60,week_counts:{PENDING:60},next_pending:'2026-12-19',missing_dates:[],pre_registration_archive_count:2,trial_definitions:15,horizons:[1,4,12].map(horizon=>({horizon,scheduled:48,counts:{PENDING:48}})),complete_loss_family:false,untouched_holdout_certified:false,inference_permission:false},
 robustness:{status:'RETROSPECTIVE_DIAGNOSTIC',reason:null,tests:[{horizon:1,test:'RC',raw_p:0,holm_p:1}],origins:[]},
 placebo:{status:'RETROSPECTIVE_DIAGNOSTIC',reason:null,horizons:[]},
 calendar:{status:'READINESS_DIAGNOSTIC',reason:null,rate_status:'AVAILABLE',formal_blockers:['CONTAMINATED_HOLDOUT'],scenarios:[{cost_multiplier:1,scheduled_weeks:172,valid_net_weeks:172,valid_excess_weeks:172,longest_net_weeks:172,longest_excess_weeks:172,conditional_status:'RETROSPECTIVE_PROXY_DIAGNOSTIC',conditional_pbo:.25,partitions:[{blocks:8,used_weeks:168,valid_splits:70,conditional_pbo:.25,status:'RETROSPECTIVE_DIAGNOSTIC'}],dsr:[{method:'buy_hold',grid:[{assumed_independent_trials:10,dispersion_scale:1,conditional_dsr:.99}]}]}]}};
const researchRaw=JSON.stringify(researchSummary);
const researchEnvelope={report_id:researchId,recorded_at:'2026-12-13T13:00:00Z',summary_text:researchRaw,summary_sha256:createHash('sha256').update(researchRaw).digest('hex'),archive_status:'ARCHIVED',receipt_bytes:Buffer.byteLength(researchRaw)+512,capacity:{full_limit_bytes:64000000,full_used_bytes:16000000,block_bytes:14000000,receipt_bytes:1000000,legacy_bytes:1000000,unique_blocks:10,full_receipts:2,latest_full_new_bytes:500000,index_encoded_saved_bytes:400000,monitor_limit_bytes:8000000,monitor_used_before_bytes:0,monitor_receipts_before:0}};
const mock=`window.supabase={createClient(){const seed=${JSON.stringify(seed)};return {
 auth:{getSession:async()=>({data:{session:{user:{id:'synthetic-ui'}}},error:null}),getUser:async()=>({data:{user:{id:'synthetic-ui'}},error:null}),signOut:async()=>({error:null})},
 from(table){window.__uiAuditCalls=window.__uiAuditCalls||{};const auditKey='table:'+table;window.__uiAuditCalls[auditKey]=(window.__uiAuditCalls[auditKey]||0)+1;if(table==='agent_research_telemetry_v1861'&&${hasDetail}){
 let mode=null;return {select(){return this},eq(k,v){if(k==='mode')mode=v;return this},order(){return this},limit:async()=>({data:mode==='DRY_RUN'?[${JSON.stringify(fixtureReceipt)}]:[],error:null})};
 }if(table!=='portfolio_db'){
 if(!['cro_review_history_v140','cro_decision_log_v160','cro_ledger_link_v164','cro_counterfactual_registry_v172'].includes(table))throw Error('Unexpected mock table '+table);
 window.__uiAgentReads=window.__uiAgentReads||{};window.__uiAgentReads[table]=(window.__uiAgentReads[table]||0)+1;
 return {select(){return this},eq(){return this},order(){return this},limit:async()=>({data:[],error:null}),insert(){window.__uiAgentWrites=(window.__uiAgentWrites||0)+1;throw Error('Unexpected research write')}};
 }return {
 select(){return this},eq(){return this},single:async()=>{if(window.__uiHoldPortfolio){await new Promise(resolve=>window.__uiReleasePortfolio=resolve);window.__uiHoldPortfolio=false;}const mode=sessionStorage.getItem('ui-mock-portfolio-read');if(mode==='fail')return {data:null,error:{message:'Synthetic cloud read failure'}};return {data:{...seed,...(mode==='missing'?{ledger_data:null}:{}),...(sessionStorage.getItem('ui-mock-stat-market')==='zero'?{macro_meta:{market_rf:0,market_rm:0,market_sm:0}}:{}),settings:{...seed.settings,...JSON.parse(localStorage.getItem('ui-mock-settings')||'{}')}},error:null};},
 update(row){if(row.settings)localStorage.setItem('ui-mock-settings',JSON.stringify(row.settings));return {eq(){return this},select(){return this},single:async()=>({data:{id:1},error:null})}},
 upsert:async row=>{localStorage.setItem('ui-mock-settings',JSON.stringify(row.settings));return {error:null}}}},
 rpc:(name,args)=>{if(name==='aos_daily_latest_v1')return {abortSignal:async()=>({data:{day:'2025-01-02',status:'DELIVERED',report:'個人研究日報｜2025-01-02（臺北）\\n合成測試 <b>純文字</b>'},error:null})};if(name==='aos_task_alerts_v1')return {abortSignal:async()=>{
  if(args.revision)window.__savedAlert=args;
  return {data:{revision:'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',limits:args.limits||{},bands:false},error:null};
 }};
 if(name==='aos_task_submit_v1')return {abortSignal:async()=>({data:{request_id:args.request_id,kind:args.kind,day:'2025-01-02',queued_at:'2025-01-02T01:00:00Z',started_at:null,finished_at:null,status:'QUEUED'},error:null})};
 const cloudReportBody=()=>'個人持倉研究報告\\n合成測試 <b>純文字</b>'+(window.__uiLongHoldings?'\\n風險提醒｜未啟用。可在授權根目錄建立 <投資組合代號>.alerts.json 設定個人門檻。\\n標的  計價幣別  市值（TWD）  持倉占比  單檔下跌 1% 的減少額（TWD）\\n  SAMPLE  TWD  55,000.00  12.34%  550.00':'');
 if(name==='aos_task_review_v1')return {abortSignal:async()=>{const raw=cloudReportBody();const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw));const sha=Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('');if(args.decision){window.__savedReview=args;const rec={schema_version:'AOS_RESEARCH_REVIEW_V1',task_id:args.task_id,scope:'RESEARCH_ONLY',state:args.decision==='APPROVE'?'APPROVED':'RETURNED',report_sha256:args.report_sha256,review_id:args.review_id,reason:args.reason,reviewed_at:new Date(Date.parse(args.expires_at)-1000).toISOString(),expires_at:args.expires_at};window.__savedReviewReceipt=rec;window.__reviewWrites=(window.__reviewWrites||0)+1;if(window.__lostReview)throw Error('timeout');return {data:rec,error:null};}if(window.__savedReviewReceipt&&window.__savedReviewReceipt.task_id===args.task_id&&window.__savedReviewReceipt.report_sha256===sha)return {data:window.__savedReviewReceipt,error:null};return {data:{schema_version:'AOS_RESEARCH_REVIEW_V1',task_id:args.task_id,scope:'RESEARCH_ONLY',state:'AWAITING_REVIEW',report_sha256:sha},error:null};}};
 if(name==='aos_task_read_v1'){const delivered={request_id:'11111111-1111-4111-8111-111111111111',kind:'HOLDINGS',day:'2025-01-02',queued_at:'2025-01-02T01:00:00Z',started_at:'2025-01-02T01:00:10Z',finished_at:'2025-01-02T01:01:00Z',status:'DELIVERED'};return {abortSignal:async()=>({data:args?.request_id?{...delivered,request_id:args.request_id,report:cloudReportBody()}:[delivered],error:null})}}window.__uiAuditCalls=window.__uiAuditCalls||{};const auditKey='rpc:'+name;window.__uiAuditCalls[auditKey]=(window.__uiAuditCalls[auditKey]||0)+1;if(name==='get_econ_dashboard_v1711'){window.__uiEconDashboardRequests=(window.__uiEconDashboardRequests||0)+1;const d=${JSON.stringify(researchEnvelope)};if(window.__uiEconDashboardTamper)d.summary_sha256='0'.repeat(64);return Promise.resolve({data:d,error:null})}if(name==='get_econometrics_detail_v132'){window.__uiEconRequests=(window.__uiEconRequests||0)+1;const req=Promise.resolve({data:null,status:504,error:{code:'57014'}});req.abortSignal=()=>req;return req;}return Promise.resolve({data:null,error:{message:'Synthetic RPC unavailable: '+name}})}
 }}};`;
const terminalMock=hasLite?mock.replace("session:{user:{id:'synthetic-ui'}}",
 "session:{user:{id:'synthetic-ui'},access_token:window.__uiLiteToken}"):mock;
const browser=await chromium.launch({headless:true});
const errors=[];
try{
 for(const [label,width,height] of [['desktop',1440,900],['mobile',390,844]]){
  const context=await browser.newContext({viewport:{width,height},deviceScaleFactor:1,timezoneId:'Asia/Taipei',locale:'zh-TW',reducedMotion:'reduce'});
  const page=await context.newPage();
  page.on('pageerror',e=>errors.push(label+': '+e.message));
  page.on('console',msg=>{if(msg.type()==='error'&&/Vue warn|Unhandled error during execution/.test(msg.text()))errors.push(label+': '+msg.text())});
  await context.route('**/*',async route=>{
   const url=new URL(route.request().url());
   if(url.origin===origin){
    const p=decodeURIComponent(url.pathname);
    if(p.startsWith('/data/'))return route.fulfill({json:{}});
    if(p==='/'||p==='/index.html'||p==='/hq.html'||p.startsWith('/assets/')||p.startsWith('/scripts/')){
     const file=path.resolve(root,'.'+(p==='/'?'/index.html':p));
     if(file.startsWith(root+path.sep)&&fs.existsSync(file)&&fs.statSync(file).isFile())return route.fulfill({path:file});
    }
    return route.fulfill({status:404,body:''});
   }
   if(url.href.includes('@supabase/supabase-js@2'))return route.fulfill({contentType:'application/javascript',body:terminalMock});
   const dep=vendor.find(([match])=>url.href.includes(match));
   if(dep)return route.fulfill({contentType:'application/javascript',path:path.join(deps,dep[1])});
   if(url.hostname==='cdnjs.cloudflare.com'&&url.pathname.endsWith('.css'))return route.fulfill({contentType:'text/css',body:''});
   return route.abort('blockedbyclient'); // never contact actual accounts or APIs
  });
  if(hasUiReadiness)await page.addInitScript(()=>{if(!sessionStorage.getItem('ui-readiness-initialized')){sessionStorage.setItem('ui-readiness-initialized','1');window.__uiHoldPortfolio=true;}});
  await page.goto(origin);
  if(hasUiReadiness){
   await page.waitForFunction(()=>typeof window.__uiReleasePortfolio==='function');
   const hero=page.locator('.terminal-hero[data-portfolio-readiness="loading"]');
   await hero.waitFor({state:'attached'});
   assert.deepEqual((await hero.locator('strong').allTextContents()).map(x=>x.trim()),['—','—','—','—'],'pending cloud read is not zero');
   await page.evaluate(()=>window.__uiReleasePortfolio());
  }
  if(fs.existsSync(path.join(root,'assets/js/agent-evidence-v190.mjs')) && fs.existsSync(path.join(root,'scripts/agent_evidence_worker_v190.mjs'))){
   const anchor='2026-01-10',now='2026-01-11T00:00:00Z';
   const p={as_of:anchor,generated_at:'2026-01-10T12:00:00Z',source_version:'RECORDED_AUTOMATED_RECONCILED',source_sha256:'a'.repeat(64)};
   const registry={PORT_NAV:{id:'PORT_NAV',value:100,unit:'TWD'},PORT_CASH:{id:'PORT_CASH',value:20,unit:'TWD'}};
   for(const cash of [20,120]){
    registry.PORT_CASH.value=cash;
    const input={anchor,now,registry,provenance:{PORT_NAV:p,PORT_CASH:p}};
    const worker=spawnSync(process.execPath,[path.join(root,'scripts/agent_evidence_worker_v190.mjs')],{input:JSON.stringify(input),encoding:'utf8'});
    assert.equal(worker.status,0,worker.stderr);
    const browserResult=await page.evaluate(async input=>{
     const m=await import('/assets/js/agent-evidence-v190.mjs');
     return m.buildEvidencePreview(input.registry,input.provenance,{anchor:input.anchor,now:input.now});
    },input);
    assert.deepEqual(browserResult,JSON.parse(worker.stdout),'browser and worker identical normalized input');
    assert.equal(browserResult.ranking_rows.length,0);
   }
  }
  if(hasDetail){
   const anchor='2026-01-10',now='2026-01-11T00:00:00Z',id='ALOC_BAND_BREACH_COUNT';
   const input={anchor,now,registry:{[id]:{id,value:3,unit:''}},provenance:{[id]:{as_of:anchor,generated_at:'2026-01-10T12:00:00Z',source_version:'POLICY_MONITOR_V44',source_sha256:'b'.repeat(64)}},legacy:{rows:[],rule_focus_ids:[]}};
   const cases=[{input}];
   if(hasStatGovernance){
    // Separate cases avoid shared performance-family dedup masking eligibility.
    for(const [metric,value,unit,group,reason] of [
     ['EFF_SHARPE',-3,'','EFFICIENCY','INSUFFICIENT_SAMPLE'],
     ['RET_DIETZ',30,'%','RETURN','SHORT_ANNUALIZATION']
    ])for(const n of [2,52]){
     const source={as_of:anchor,generated_at:'2026-01-10T12:00:00Z',source_version:'CRO_SERVER_V183_RECOMPUTED',source_sha256:'a'.repeat(64),
      sample_start:new Date(Date.parse(anchor)-n*7*86400000).toISOString().slice(0,10),sample_end:anchor,sample_weeks:n,statistical_n:n};
     cases.push({metric,n,reason,input:{...input,registry:{...input.registry,[metric]:{id:metric,value,unit}},
      provenance:{...input.provenance,[metric]:source},legacy:{rows:[[metric,group,metric,value,unit]],rule_focus_ids:[metric]}}});
    }
   }
   for(const test of cases){
    const worker=spawnSync(process.execPath,[path.join(root,'scripts/agent_evidence_worker_v190.mjs')],{input:JSON.stringify(test.input),encoding:'utf8'});
    assert.equal(worker.status,0,worker.stderr);
    const result=await page.evaluate(async input=>{
     const evidence=await import('/assets/js/agent-evidence-v190.mjs'),review=await import('/assets/js/agent-cro-review-v191.mjs'),selection=await import('/assets/js/agent-cro-selection-v191.mjs');
     const pv=evidence.buildEvidencePreview(input.registry,input.provenance,{anchor:input.anchor,now:input.now});
     const cr=review.reviewComparison(pv,input.legacy),s=selection.buildSelectionPreview(pv,input.legacy,cr);
     return {contract:s.contract,provider_permission:s.provider_permission,execution_permission:s.execution_permission,eligible_count:s.rows.length,
      ...(Object.hasOwn(s,'statistical_governance')?{statistical_governance:s.statistical_governance}:{}),
      legacy_details:s.legacy_details,review_details:s.review_details};
    },test.input);
    assert.deepEqual(result,JSON.parse(worker.stdout).cro_selection,'CRO selection browser/worker parity');
    assert.equal(result.provider_permission,false);
    assert.equal(result.execution_permission,false);
    if(hasStatGovernance){
     const g=result.statistical_governance;
     assert.equal(g?.version,'CRO_STATISTICAL_GOVERNANCE_V192');
     if(test.metric){
      const row=g.rows.find(r=>r.id===test.metric),eligible=test.n===52;
      assert.equal(row?.sample_count,test.n);
      assert.equal(row.minimum,52);
      assert.equal(row.status,eligible?'ELIGIBLE_RESEARCH':'DIAGNOSTIC_ONLY');
      assert.equal(row.reason,eligible?'MINIMUM_MET':test.reason);
      assert.ok(g.prior_review_focus.includes(test.metric),'legacy challenger must contain test metric before gate');
      assert.equal(g.governed_review_focus.includes(test.metric),eligible);
      assert.equal(g.legacy_focus_eligible.includes(test.metric),eligible);
      assert.equal(result.review_details.some(r=>r.id===test.metric),eligible);
      assert.equal(result.eligible_count,eligible?2:1);
      assert.ok(result.legacy_details.some(r=>r.id===test.metric),'original RULE_V3 remains intact');
     }else assert.deepEqual(g.rows,[]);
    }else assert.equal(Object.hasOwn(result,'statistical_governance'),false);
   }
  }
  await page.locator('#terminal-fx').waitFor({state:'visible'});
  await page.getByText('系統初始化中（Supabase 同步中）...',{exact:true}).waitFor({state:'hidden'});
  if(hasUiReadiness){
   const hero=page.locator('.terminal-hero[data-portfolio-readiness="ready"]');
   await hero.waitFor({state:'visible'});
   assert.match(await hero.locator('.terminal-hero-primary strong').innerText(),/^NT\$\s*0(?:\.0+)?$/,'loaded empty ledger is a genuine zero');
  }
  const versionRecord=page.locator('footer details.ui-version-details');
  if(await versionRecord.count()){
    assert.equal(await versionRecord.evaluate(node=>node.open),false);
    await versionRecord.locator('summary').press('Enter');
    await versionRecord.locator('.terminal-ui-version').waitFor({state:'visible'});
  }
  const uiVersion=await page.locator('.terminal-ui-version').innerText();
  if(await versionRecord.count()){
    await versionRecord.locator('summary').press('Enter');
    assert.equal(await versionRecord.evaluate(node=>node.open),false);
    await page.evaluate(()=>window.scrollTo(0,0));
  }
  if(hasUi500)assert.equal(uiVersion,'UI 5.0.0');
  else if(hasFinal200)assert.equal(uiVersion,'UI 2.0.0 RC1');
  else if(hasVisual140)assert.equal(uiVersion,'UI 1.4.0');
  else if(hasVisual130)assert.equal(uiVersion,'UI 1.3.0');
  else if(hasNavCloseout)assert.equal(uiVersion,'UI v4.7.9.8');
  else if(hasNavPolish)assert.equal(uiVersion,'UI v4.7.9');
  else assert.match(uiVersion,/^UI v4\.6\./);
  const nav=[['summary','#portfolio-overview','PORT'],['performance','#research-performance','PERF'],['risk-attribution','#research-risk','RISK'],['allocation-policy','#research-allocation','ALOC'],['decision-attribution','#research-decision','ATTR'],['governance','#research-quality','AUDT']];
  async function selectTab(tab,code){
   if(label==='mobile'){await page.locator('#terminal-mobile-view').selectOption(tab);assert.equal(await page.locator('#terminal-mobile-view').inputValue(),tab);}
   else {
    const button=page.locator('.terminal-nav-button').filter({has:page.locator('.terminal-function-code',{hasText:new RegExp('^'+code+'$')})});
    await button.click();
    assert.equal(await button.getAttribute('aria-current'),'page');
    assert.equal(await page.locator('.terminal-nav-button[aria-current="page"]').count(),1);
   }
  }
  for(const [tab,selector,code] of nav){
   await selectTab(tab,code);
   await page.locator(selector).waitFor({state:'visible'});
   await page.evaluate(()=>window.scrollTo(0,0));
   const overflow=await page.evaluate(()=>{
     const w=window.innerWidth,scrollWidth=document.documentElement.scrollWidth;
     if(scrollWidth<=w+2)return null;
     return {width:w,scrollWidth,offenders:[...document.querySelectorAll('#app *')].filter(el=>{
       if(el.closest('.ws-scroll,.overflow-x-auto,.research-table-scroll') && !el.matches('.ws-scroll,.overflow-x-auto,.research-table-scroll'))return false;
       const r=el.getBoundingClientRect();return r.width>0&&r.right>w+2;
     }).slice(0,12).map(el=>({tag:el.tagName,id:el.id,className:String(el.className).slice(0,130),right:Math.round(el.getBoundingClientRect().right)}))};
   });
   assert.equal(overflow,null,label+' '+code+' document overflow '+JSON.stringify(overflow));
   if(code==='PORT'&&hasVisual130){
    const theme=await page.locator('#app').evaluate(el=>{
     const style=getComputedStyle(el);
     const hero=el.querySelector('.terminal-hero-primary');
     const selected=el.querySelector('.terminal-nav-button.is-current');
     return {canvas:style.backgroundColor,hero:getComputedStyle(hero).backgroundColor,
      heroRadius:getComputedStyle(hero).borderTopLeftRadius,
      selectedColor:getComputedStyle(selected).color,selectedShadow:getComputedStyle(selected).boxShadow};
    });
    assert.equal(theme.canvas,hasUi500?'rgb(13, 17, 23)':'rgb(11, 18, 32)');
    assert.equal(theme.hero,hasUi500?'rgb(18, 25, 35)':'rgb(17, 27, 43)');
    assert.equal(theme.heroRadius,'8px');
    assert.equal(theme.selectedColor,hasUi500?'rgb(227, 236, 250)':'rgb(217, 173, 87)');
    assert.notEqual(theme.selectedShadow,'none');
   }
   if(code==='PORT'&&hasNavPolish){
    const card=page.locator('.nav-change-overview');
    assert.equal(await card.evaluate(el=>el.previousElementSibling?.matches(document.getElementById('port-nav-change')?'#portfolio-overview':'.terminal-hero')),true);
    assert.match(await card.innerText(),/−250/);
    if(hasNavCloseout){
      const layout=await card.evaluate(el=>{
        const hero=document.querySelector('.terminal-overview-page>.terminal-hero'),shortcuts=document.querySelector('.terminal-overview-page>.terminal-shortcuts'),history=document.getElementById('portfolio-overview');
        const box=n=>{const r=n.getBoundingClientRect();return {top:r.top,bottom:r.bottom,height:r.height};};
        const cards=[...el.querySelectorAll('.nav-change-overview-grid > .ws-card')].map(n=>{const c=getComputedStyle(n);return {border:c.borderTopWidth,style:c.borderTopStyle,background:c.backgroundColor,top:box(n).top};});
        return {hero:box(hero),nav:box(el),shortcuts:box(shortcuts),history:box(history),cards};
      });
      assert.ok(layout.hero.height>0&&layout.hero.bottom<=layout.nav.top+1,label+' NAV must appear below hero '+JSON.stringify(layout));
      if(hasIa)assert.ok(layout.hero.bottom<=layout.shortcuts.top+1&&layout.shortcuts.bottom<=layout.history.top+1&&layout.history.bottom<=layout.nav.top+1,label+' overview result-first visual order');
      else assert.ok(layout.nav.bottom<=layout.shortcuts.top+1&&layout.shortcuts.bottom<=layout.history.top+1,label+' overview visual order');
      assert.equal(layout.cards.length,2);
      for(const c of layout.cards){assert.equal(c.border,'1px');assert.equal(c.style,'solid');assert.equal(c.background,'rgb(17, 27, 43)');}
      if(label==='mobile')assert.ok(layout.cards[0].top<layout.cards[1].top,'mobile stacked attribution cards');
      else assert.ok(Math.abs(layout.cards[0].top-layout.cards[1].top)<2,'desktop side-by-side attribution cards');
    }
   }
   if(code==='PERF'){
    if(hasIa){assert.equal(await page.getByRole('navigation',{name:'績效快速導覽'}).count(),1);assert.ok(await page.getByRole('navigation',{name:'績效快速導覽'}).evaluate(el=>Boolean(el.compareDocumentPosition(document.getElementById('perf-nav-change'))&Node.DOCUMENT_POSITION_FOLLOWING)));}
    if(hasPerfControl){await page.getByRole('button',{name:'生成私人績效報告',exact:true}).waitFor({state:'visible'});assert.equal(await page.locator('#perf-report-control a').getAttribute('href'),'https://github.com/uptonke/my-asset/actions/workflows/update-private-performance-attribution.yml');if(hasUiReadiness){await page.waitForFunction(blocked=>{const b=[...document.querySelectorAll('#perf-report-control button')];return b.length===3&&b[0].disabled===blocked&&b.slice(1).every(x=>!x.disabled);},hasPerf102);assert.match(await page.locator('#perf-control-readiness').innerText(),hasPerf102?/正式派送未授權/:/伺服器確認/);}}
    const period=page.locator('#perf-pnl-period');
    assert.equal(await period.inputValue(),'1W');
    assert.match(await page.locator('.perf-kpis').innerText(),/2\.50%/);
    await period.selectOption('1M');
    assert.match(await page.locator('.perf-kpis').innerText(),/-1\.25%/);
    assert.match(await page.locator('.perf-kpis').innerText(),/125/);
    await period.selectOption('1W');
    if(hasNavPolish){
      const panel=page.locator('#perf-nav-change');
      await panel.locator('.nav-change-kpis').waitFor({state:'visible'});
      const chart=panel.locator(label==='mobile'?'.nav-change-mobile':'.nav-change-desktop');
      await chart.waitFor({state:'visible'});
      if(hasPerfControl&&label!=='mobile'){const svg=chart.locator('svg');const bounds=await svg.boundingBox(),parent=await chart.boundingBox();assert.ok(bounds&&parent&&bounds.width>=parent.width*.95&&bounds.height>100,'waterfall uses full width and visible height');}
      if(hasVisual140){
        if(label==='mobile'){
          const axis=chart.locator('.nav-change-mobile-axis');
          assert.equal(await axis.evaluate(el=>getComputedStyle(el).color),'rgb(185, 200, 218)');
        }else{
          const grid=chart.locator('.nav-change-gridline').first();
          assert.equal(await grid.evaluate(el=>getComputedStyle(el).stroke),'rgb(51, 65, 85)');
          const tick=chart.locator('svg g>text[text-anchor="end"]').first();
          assert.equal(await tick.evaluate(el=>getComputedStyle(el).fill),'rgb(185, 200, 218)');
        }
      }
      assert.equal(await panel.locator('.nav-change-kpis > .ws-card').count(),4);
      assert.equal(await panel.locator('.nav-change-kpis').evaluate(el=>getComputedStyle(el).gridTemplateColumns.split(' ').length),label==='mobile'?2:4);
      assert.equal(await panel.locator(label==='mobile'?'.nav-change-desktop':'.nav-change-mobile').isVisible(),false);
      assert.match(await panel.innerText(),/−0\.05/);
      assert.match(await panel.innerText(),/現金類資產/);
      assert.match(await panel.innerText(),/期間無帳載現金流/);
      assert.equal(await panel.locator('.nav-change-kpis .nav-change-down').count(),2);
      assert.equal(await page.locator('#perf-security-summary[open]').count(),0);
      if(hasNavCloseout){
        const residual=panel.locator('.nav-change-mini').filter({has:page.locator('span',{hasText:/^未解釋差額$/})});
        assert.equal(await residual.locator('strong').innerText(),'+25');
        await panel.locator('#nav-change-period').selectOption('LATEST');
        assert.equal(await residual.locator('strong').innerText(),'0');
        assert.equal(await panel.locator('.nav-change-step-track .nav-change-step-residual').count(),0);
        assert.equal(await panel.locator('rect.nav-change-fill-residual').count(),0);
        await panel.locator('#nav-change-period').selectOption('1W');
        assert.equal(await residual.locator('strong').innerText(),'+25');
      }
      await panel.locator('#nav-change-period').selectOption('CUSTOM');
      assert.equal(await panel.locator('#nav-change-start').inputValue(),'2026-01-03');
      assert.equal(await panel.locator('#nav-change-end').inputValue(),'2026-01-10');
      assert.match(await panel.locator('.nav-change-kpis').innerText(),/−250/);
      await panel.locator('#nav-change-period').selectOption('1W');
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+2),'NAV attribution overflow with data');
    }
   }
   if(code==='ALOC'){
    const row=page.locator('.aloc-comparison tbody tr').first();
    assert.match(await row.innerText(),/-2\.00%/);
    assert.match(await row.innerText(),/ABOVE_MAX/);
    if(hasVisual140){
      const tick=page.locator('.aloc-comparison .ui-axis span').first();
      assert.equal(await tick.evaluate(el=>getComputedStyle(el).color),'rgb(185, 200, 218)');
    }
   }
   if(code==='ATTR'){
    if(hasIa){const before=await page.locator('#attr-period').count()?await page.locator('#attr-period').inputValue():null;await page.getByRole('button',{name:'直達逐筆交易證據',exact:true}).click();assert.equal(await page.locator('#attr-trade-explorer').evaluate(el=>document.activeElement===el),true);assert.match(await page.locator('#attr-trade-explorer').innerText(),/獨立於期間/);if(before!==null)assert.equal(await page.locator('#attr-period').inputValue(),before);}
    assert.match(await page.locator('.attr-bridge-lanes').innerText(),/INCOMPLETE_SPLIT/);
    assert.match(await page.locator('.attr-bridge-lanes').innerText(),/2\.000/);
   }
   if(code==='AUDT'){
    if(hasIa)assert.ok(await page.locator('#audt-priority-worklist').evaluate(el=>Boolean(el.compareDocumentPosition(document.getElementById('audt-legacy-detail'))&Node.DOCUMENT_POSITION_FOLLOWING)));
    if(hasCompactAudit){
      assert.equal(await page.locator('.audt-compact-kpis > .ws-card').count(),6);
      assert.equal(await page.locator('#research-quality .ws-overview > .audt-kpis').count(),0);
      assert.equal(await page.locator('.audt-compact-kpis').evaluate(el=>getComputedStyle(el).gridTemplateColumns.split(' ').length),label==='mobile'?2:3);
      assert.equal(await page.locator('#audt-aligned[open]').count(),1);
      for(const id of ['audt-strict','audt-cash','audt-fingerprint','audt-legacy-detail','audt-remediation'])assert.equal(await page.locator('#'+id+'[open]').count(),0);
      assert.ok(await page.locator('#audt-aligned').evaluate(el=>!!(el.compareDocumentPosition(document.getElementById('audt-legacy-detail'))&Node.DOCUMENT_POSITION_FOLLOWING)));
      await page.locator('#audt-closeout button').filter({hasText:'原始稽核'}).click();
      assert.equal(await page.locator('#audt-legacy-detail[open]').count(),1);
    }
    assert.equal(await page.locator('.audt-month h5').first().innerText(),'2026-01 · 1 筆');
    await page.locator('#audt-snapshot-filter').selectOption('INVALID');
    assert.equal(await page.locator('.audt-month .ws-snapshot').count(),1);
    await page.locator('.audt-month .ws-snapshot summary').click();
    assert.equal(await page.locator('.audt-month .ws-snapshot[open]').count(),1);
    await page.locator('#audt-snapshot-filter').selectOption('ALL');
    if(hasCloseout){
      assert.match(await page.locator('#audt-closeout').innerText(),/RESEARCH_CLOSEOUT_ONLY/);
      if(hasCompactAudit){
        await page.locator('#audt-closeout button').filter({hasText:'ETF 時間核對'}).click();
        await page.locator('#audt-closeout button').filter({hasText:'快照指紋'}).click();
        await page.locator('#audt-closeout button').filter({hasText:'待辦案件'}).click();
      }
      assert.match(await page.locator('#audt-strict').innerText(),/0\.90%/);
      assert.match(await page.locator('#audt-strict').innerText(),/較晚取得/);
      assert.match(await page.locator('#audt-aligned').innerText(),/-0\.09/);
      assert.match(await page.locator('#audt-aligned').innerText(),/\+2,674\.17/);
      assert.match(await page.locator('#audt-fingerprint').innerText(),/帳本指紋[\s\S]*FAIL/);
      assert.match(await page.locator('#audt-remediation').innerText(),/尚待處理/);
      await page.locator('#audt-closeout button').filter({hasText:'快照指紋'}).click();
      assert.equal(await page.locator('#audt-fingerprint[open]').count(),1);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+2),'AUDT closeout overflow');
      await page.locator('#audt-remediation .audt-evidence').first().locator('..').locator('summary').click();
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+2),'AUDT expanded evidence overflow');
      if(hasCompactAudit){
        for(const id of ['audt-strict','audt-fingerprint','audt-remediation','audt-legacy-detail'])await page.locator('#'+id+' > summary').click();
      }
      await page.evaluate(()=>window.scrollTo(0,0));
    }
   }
   await page.evaluate(()=>document.fonts.ready);
   await page.screenshot({path:path.join(out,label+'-'+code+'.png'),animations:'disabled'});
  }
  assert.equal(await page.evaluate(()=>window.__uiEconRequests||0),0,'ECON must not load on unrelated pages');
  assert.equal(await page.evaluate(()=>window.__uiEconDashboardRequests||0),0,'Research dashboard must be lazy');
  if(hasEcon){
   await selectTab('econometrics','ECON');
   await page.locator('#research-econometrics').waitFor({state:'visible'});
   await page.locator('#financial-econometrics-v11[open]').waitFor({state:'visible'});
   await page.getByText(process.env.UI_ROOT ? /研究明細不可用|HTTP 504/ : /HTTP 504 · 57014/).waitFor({state:'visible'});
   if(!process.env.UI_ROOT){
     const controls=page.getByRole('button',{name:'操作與設定',exact:true});
     const toolbar=page.locator('.terminal-toolbar'),settings=page.locator('.terminal-settings-strip');
     assert.equal(await controls.getAttribute('aria-expanded'),'false');
     assert.ok(!await toolbar.isVisible() && !await settings.isVisible());
     await controls.press('Enter');
     assert.ok(await toolbar.isVisible() && await settings.isVisible());
     await controls.press('Space');
     assert.ok(!await toolbar.isVisible() && !await settings.isVisible());
   }
   assert.equal(await page.evaluate(()=>window.__uiEconRequests||0),1,'one lazy request on entry');
   assert.equal(await page.locator('#research-risk #financial-econometrics-v11').count(),0);
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+2),'ECON document overflow');
   await page.locator('#financial-econometrics-v11').getByRole('button',{name:'載入／重試'}).click();
   await page.waitForFunction(()=>window.__uiEconRequests===2);
   if(hasResearchDashboard){
     const dashboard=page.locator('#econ-research-dashboard-v1711');
     const directNav=await page.locator('[data-econ-page="econ-governance"]').count();
     if(!process.env.UI_ROOT) assert.equal(directNav,1);
     if(!directNav) await dashboard.locator(':scope > summary').click();
     else {
       for(const key of ['econ-mc','econ-archive','econ-dcc','econ-governance']){
         if(label==='mobile') await selectTab(key);
         else await page.locator('[data-econ-page="'+key+'"]').click();
         await page.locator('#financial-econometrics-v11').waitFor({state:'hidden'});
         if(key==='econ-archive') await page.getByText('目前沒有可顯示的 MC 前瞻封存資料。',{exact:true}).waitFor({state:'visible'});
         else assert.equal(await page.locator('#research-econometrics > details[open]:visible').count(),1);
         if(key!=='econ-governance') assert.equal(await page.evaluate(()=>window.__uiEconDashboardRequests||0),0);
         assert.equal(await page.evaluate(()=>window.__uiEconRequests),2);
       }
     }
     await dashboard.getByTestId('econ-research-count').waitFor({state:'visible'});
     assert.equal(await dashboard.getByTestId('econ-research-count').textContent(),'2');
     assert.equal(await dashboard.getByTestId('econ-research-pbo').textContent(),'25.00%');
     assert.equal(await dashboard.getByTestId('econ-research-capacity').textContent(),'25.00%');
     assert.ok((await dashboard.getByTestId('econ-research-source').textContent()).includes('獨立歷史研究快照；非目前報告'));
     assert.equal(await page.evaluate(()=>window.__uiEconDashboardRequests||0),1);
     assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+2),'Research dashboard document overflow');
     await page.evaluate(()=>{window.__uiEconDashboardTamper=true});
     await dashboard.getByRole('button',{name:'載入／更新研究快照'}).click();
     await dashboard.getByText('研究治理快照不可用或未通過核證；請重試。',{exact:true}).waitFor({state:'visible'});
     assert.equal(await dashboard.getByTestId('econ-research-count').count(),0,'Tampered snapshot must not display');
     await page.evaluate(()=>{window.__uiEconDashboardTamper=false});
     await dashboard.getByRole('button',{name:'載入／更新研究快照'}).click();
     await dashboard.getByTestId('econ-research-count').waitFor({state:'visible'});
     if(!directNav) await dashboard.locator(':scope > summary').click();
     else await selectTab('econometrics','ECON');
   }
   await page.evaluate(()=>window.scrollTo(0,0));
   await page.screenshot({path:path.join(out,label+'-ECON.png'),animations:'disabled'});
   await selectTab('risk-attribution','RISK');
   await page.locator('#research-risk').waitFor({state:'visible'});
   await page.locator('#research-econometrics').waitFor({state:'hidden'});
   await page.locator('a[href="#research-econometrics"]').click();
   await page.locator('#research-econometrics').waitFor({state:'visible'});
   await page.locator('#research-econometrics .management-back').click();
   await page.locator('#portfolio-overview').waitFor({state:'visible'});
  }
  if(hasAgent){
   await selectTab('agent','AGENT');
   const agent=page.locator('#research-agent');
   if(await agent.locator('#agent-run-research').count()){await agent.locator('#agent-run-research').waitFor({state:'visible'});assert.match(await agent.locator('.agent-unified').innerText(),/尚未執行整合研究/);}
   await agent.waitFor({state:'visible'});
   assert.equal(await page.locator('.terminal-content > section:visible').count(),1);
   assert.equal(await page.locator('.cro-intelligence-shell').count(),1,'one CRO instance only');
   for(const id of ['agent-review','agent-decisions','agent-outcomes','agent-counterfactual']){
    if(hasAgentTabs)await agent.locator('[data-agent-section="'+id.slice(6)+'"]').click();
    await agent.locator('#'+id).waitFor({state:'visible'});
    if(hasAgentTabs)assert.equal(await agent.locator('.agent-section:visible').count(),1,'one visible AGENT tab');
    assert.equal(await page.locator('#'+id).count(),1);
    assert.equal(await agent.locator('#'+id).evaluate(el=>Boolean(el.closest('details'))),false,'AGENT section must not be hidden in legacy details');
   }
   if(hasDetail){
    await agent.locator('[data-agent-section="autonomous"]').click();
    const panel=agent.locator('#agent-cro-review-v191');
    await panel.getByText('配置區間偏離數：3',{exact:true}).waitFor({state:'visible'});
    assert.match(await panel.innerText(),/獨立明細已核對/);
    assert.match(await panel.innerText(),/Gemini 未啟用/);
    if(hasStatGovernance){
     const governance=panel.locator('#agent-statistical-governance-v192');
     await governance.waitFor({state:'visible'});
     assert.match(await panel.innerText(),/CRO 1\.9\.2/);
     const sharpe=governance.locator('tr').filter({hasText:'歷史 Sharpe'});
     const dietz=governance.locator('tr').filter({hasText:'年化 Modified Dietz 報酬'});
     assert.match(await sharpe.innerText(),/2\s*\/\s*52\s*週/);
     assert.match(await sharpe.innerText(),/樣本不足，僅診斷/);
     assert.match(await dietz.innerText(),/2\s*\/\s*52\s*週/);
     assert.match(await dietz.innerText(),/短期年化，不得排序/);
     assert.match(await governance.innerText(),/最低樣本數是研究政策，不是統計顯著性/);
     assert.match(await governance.innerText(),/新排序：ALOC_BAND_BREACH_COUNT/);
     assert.match(await panel.innerText(),/可用候選 1 項/);
     if(hasNavSampleAudit){
      const audit=panel.locator('#agent-nav-sample-audit-v193');
      await audit.waitFor({state:'visible'});
      assert.equal(await audit.locator('tbody tr').count(),53);
      assert.match(await audit.innerText(),/2 \/ 52 週/);
      assert.match(await audit.innerText(),/5 \/ 53/);
      assert.match(await audit.innerText(),/距 52 週尚差 50 週/);
      assert.match(await audit.locator('tbody tr').nth(3).innerText(),/非自動核證估值/);
      assert.match(await audit.locator('tbody tr').nth(5).innerText(),/雙端核證；斷點前未納入/);
      assert.equal(await audit.getByRole('progressbar').getAttribute('aria-valuenow'),'2');
      const verified=await page.evaluate(async receipt=>{
       const {decorateReceipt}=await import('/assets/js/agent-cro-selection-v191.mjs');
       const valid=decorateReceipt(receipt);
       // Treat the original and tampered receipts as independent input snapshots.
       const tampered=structuredClone(receipt);
       tampered.research_detail_v191.health.nav_sample_audit.verified_weeks=52;
       const invalid=decorateReceipt(tampered);
       return [valid.health.nav_sample_audit?.verified_weeks,invalid.health.nav_sample_audit_error,
        invalid.health.nav_sample_audit==null,invalid.detail_status];
      },JSON.parse(JSON.stringify(fixtureReceipt)));
      assert.deepEqual(verified,[2,'AUDIT_BLOCKED',true,'VERIFIED']);
      if(hasNavResearchLanes){
       const lanes=panel.locator('#agent-nav-research-lanes-v194');
       await lanes.waitFor({state:'visible'});
       const tables=lanes.locator('table');
       assert.equal(await tables.nth(0).locator('tbody tr').count(),3);
       assert.match(await tables.nth(0).locator('tbody tr').nth(0).innerText(),/核證實際 NAV/);
       assert.match(await tables.nth(0).locator('tbody tr').nth(1).innerText(),/3 \/ 4/);
       assert.match(await tables.nth(0).locator('tbody tr').nth(2).innerText(),/僅診斷；禁止排序/);
       assert.equal(await tables.nth(1).locator('tbody tr').count(),3);
       assert.match(await lanes.innerText(),/禁止跨缺口串接/);
       await lanes.locator('summary').click();
       assert.equal(await tables.nth(2).locator('tbody tr').count(),52);
       const result=await page.evaluate(async receipt=>{
        const {decorateReceipt}=await import('/assets/js/agent-cro-selection-v191.mjs');
        const good=decorateReceipt(structuredClone(receipt));
        const bad=structuredClone(receipt);
        bad.research_detail_v191.health.nav_research_lanes.lanes[1].weeks=52;
        const blocked=decorateReceipt(bad);
        return [good.health.nav_research_lanes?.lanes[1].weeks,blocked.health.nav_research_lanes_error,
         blocked.health.nav_research_lanes==null,blocked.detail_status,blocked.health.nav_sample_audit?.verified_weeks];
       },JSON.parse(JSON.stringify(fixtureReceipt)));
       assert.deepEqual(result,[3,'LANES_BLOCKED',true,'VERIFIED',2]);
       if(hasCashReconciliation){
        const cash=panel.locator('#agent-cash-reconciliation-v195');
        await cash.waitFor({state:'visible'});
        assert.equal(await cash.locator('[aria-label="歷史現金每日狀態"] span').count(),365);
        assert.equal(await cash.locator('table').nth(0).locator('tbody tr').count(),1);
        assert.equal(await cash.locator('table').nth(1).locator('tbody tr').count(),4);
        assert.match(await cash.innerText(),/7 \/ 36/);
        assert.match(await cash.innerText(),/不新增入金/);
        assert.match(await cash.innerText(),/未證明漏登、重複或分類錯誤/);
        const isolated=await page.evaluate(async receipt=>{
         const {decorateReceipt}=await import('/assets/js/agent-cro-selection-v191.mjs');
         const good=decorateReceipt(structuredClone(receipt));
         const bad=structuredClone(receipt);
         bad.research_detail_v191.health.cash_reconciliation.scenarios[0].returns[0]=.99;
         const blocked=decorateReceipt(bad);
         return [good.health.cash_reconciliation?.negative_days,blocked.health.cash_reconciliation_error,
          blocked.health.cash_reconciliation==null,blocked.detail_status,blocked.health.nav_research_lanes?.lanes[1].weeks];
        },JSON.parse(JSON.stringify(fixtureReceipt)));
        assert.deepEqual(isolated,[7,'CASH_RESEARCH_BLOCKED',true,'VERIFIED',3]);
        if(hasNavRemediation){
         const remediation=panel.locator('#agent-nav-remediation-v196');
         await remediation.waitFor({state:'visible'});
         assert.match(await remediation.innerText(),/Coinbase 335 USD／Kraken 335 USD/);
         assert.match(await remediation.innerText(),/不更改週初／週末估值/);
         assert.match(await remediation.locator('table').nth(4).locator('tbody tr').nth(3).innerText(),/4 → 5/);
         const verified=await page.evaluate(async receipt=>{
          const {decorateReceipt}=await import('/assets/js/agent-cro-selection-v191.mjs');
          const good=decorateReceipt(structuredClone(receipt));
          const bad=structuredClone(receipt);
          bad.research_detail_v191.health.nav_remediation.preview_returns[3][4]=.99;
          const blocked=decorateReceipt(bad);
          const badProof=structuredClone(receipt);
          badProof.research_detail_v191.health.nav_remediation.patches[0].proofs[0].target_gap=.1;
          const rejected=decorateReceipt(badProof);
          return [good.health.nav_remediation?.scenarios[3].after.latest.weeks,blocked.health.nav_remediation_error,
           blocked.health.nav_remediation==null,blocked.health.cash_reconciliation?.negative_days,rejected.health.nav_remediation==null];
         },JSON.parse(JSON.stringify(fixtureReceipt)));
         assert.deepEqual(verified,[5,'REMEDIATION_BLOCKED',true,7,true]);
         if(hasUncertainty){
          const stat=panel.locator('#agent-stat-uncertainty-v197');
          await stat.waitFor({state:'visible'});
          assert.equal(await stat.locator('table').nth(0).locator('tbody tr').count(),7);
          assert.match(await stat.locator('table').nth(0).locator('tbody tr').nth(0).innerText(),/樣本不足/);
          assert.match(await stat.innerText(),/DSR：缺少完整試驗紀錄/);
          assert.match(await stat.innerText(),/Holm 家族 7 軌/);
          const outcome=await page.evaluate(async receipt=>{
           const {decorateReceipt}=await import('/assets/js/agent-cro-selection-v191.mjs');
           const ok=decorateReceipt(structuredClone(receipt));
           const bad=structuredClone(receipt);
           bad.stat_uncertainty_v197.rows[0].weeks=52;
           const blocked=decorateReceipt(bad);
           return [ok.health.stat_uncertainty.rows.length,blocked.health.stat_uncertainty_error,
             blocked.health.stat_uncertainty==null,blocked.health.nav_remediation!=null,blocked.detail_status];
          },JSON.parse(JSON.stringify(fixtureReceipt)));
          assert.deepEqual(outcome,[7,'RECEIPT_VALIDATION_FAILED',true,true,'VERIFIED']);
          if(hasAutoGuard){
           await panel.locator('#agent-decision-quality-v198').waitFor({state:'visible'});
           await panel.locator('#agent-prospective-v199').waitFor({state:'visible'});
           const guard=agent.locator('#agent-autonomous-guard-v1910');
           await guard.waitFor({state:'visible'});
           assert.match(await guard.innerText(),/研究模組完整/);
           const center=agent.locator('#agent-research-center-v1911');
           await center.waitFor({state:'visible'});
           assert.match(await center.innerText(),/COMPLETE_RESEARCH_RECEIPT/);
           assert.match(await center.innerText(),/情境觀察不是 AI 投資績效/);
           assert.match(await center.innerText(),/設定狀態未確認/);
           assert.equal(await center.locator('a[href^="#agent-"]').count(),5);
           for(const link of await center.locator('a[href^="#agent-"]').all()){
            const href=await link.getAttribute('href');
            assert.equal(await agent.locator(href).count(),1);
           }
           assert.ok(await center.evaluate(el=>el.scrollWidth<=el.clientWidth+2),'research center overflow');
           assert.equal(await page.evaluate(()=>window.__uiAgentWrites||0),0,'research overview must not write');
           const negative=await page.evaluate(async receipt=>{
            const {decorateReceipt}=await import('/assets/js/agent-cro-selection-v191.mjs');
            const reject=mutate=>{const r=structuredClone(receipt);mutate(r);return decorateReceipt(r).guard_display?.status;};
            return [
             reject(r=>r.autonomous_guard_v1910.provider_permission=true),
             reject(r=>r.autonomous_guard_v1910.execution_permission=true),
             reject(r=>r.autonomous_guard_v1910.run_id='999'),
             reject(r=>r.autonomous_guard_v1910.slot_date='2026-01-03'),
             reject(r=>r.autonomous_guard_v1910.module_states.PROSPECTIVE=false),
             reject(r=>r.decision_quality_v198.run_id='999'),
             reject(r=>r.autonomous_guard_v1910.automatic_retry_permission=true)
            ];
           },JSON.parse(JSON.stringify(fixtureReceipt)));
           assert.deepEqual(negative,Array(7).fill('RECEIPT_VALIDATION_FAILED'));
           assert.match(await panel.locator('#agent-prospective-v199').innerText(),/2026-02-22/);
           const checks=await page.evaluate(async receipt=>{
            const {decorateReceipt}=await import('/assets/js/agent-cro-selection-v191.mjs');
            const ok=decorateReceipt(structuredClone(receipt));
            const bad=structuredClone(receipt);bad.prospective_v199.windows[0].anchor_date='2026-01-10';
            const rejected=decorateReceipt(bad);
            return [ok.guard_display?.status,ok.health.prospective?.cohort_count,rejected.health.prospective_error,rejected.guard_display?.status];
           },JSON.parse(JSON.stringify(fixtureReceipt)));
           assert.deepEqual(checks,['COMPLETE_RESEARCH_RECEIPT',1,'RECEIPT_VALIDATION_FAILED','RECEIPT_VALIDATION_FAILED']);
          }
         }
        }
       }
      }
     }
    }
    await agent.locator('[data-agent-section="counterfactual"]').click();
   }
   const draft=agent.locator('#agent-counterfactual textarea');
   await draft.fill('Synthetic unsaved scenario draft');
   if(hasAgentTabs){
    await agent.locator('[data-agent-section="review"]').click();
    await agent.locator('#agent-review').waitFor({state:'visible'});
    await page.waitForFunction(()=>['cro_review_history_v140','cro_decision_log_v160','cro_ledger_link_v164','cro_counterfactual_registry_v172'].every(k=>window.__uiAgentReads?.[k]>0));
    await page.waitForFunction(()=>{
     const root=document.querySelector('#research-agent');
     return root&&root.textContent.includes('無已保存歷史')&&root.textContent.includes('已讀取最近 0 筆（最多 50 筆）；不補登歷史。')&&root.textContent.includes('已讀取近期決策與帳本關聯。')&&root.textContent.includes('已讀取最近 0 筆事前登錄（最多 50）。');
    });
    assert.equal(await page.evaluate(()=>window.__uiAgentWrites||0),0,'auto-read must not write');
    await agent.locator('[data-agent-section="counterfactual"]').click();
   }else await agent.locator('a[href="#agent-counterfactual"]').click();
   assert.equal(await draft.inputValue(),'Synthetic unsaved scenario draft');
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+2),'AGENT document overflow');
   await selectTab('analytics:risk','RCTL');
   await agent.waitFor({state:'hidden'});
   assert.equal(await page.locator('.terminal-content > section:visible').count(),1);
   assert.equal(await page.locator('.terminal-content > section:visible .cro-intelligence-shell').count(),0);
   await page.getByText('④ 舊版量化統計與情境沙盒',{exact:true}).click();
   assert.equal(await page.locator('.terminal-content > section:visible .cro-intelligence-shell').count(),0);
   await page.getByRole('button',{name:'前往 AGENT',exact:true}).click();
   await agent.waitFor({state:'visible'});
   assert.equal(await draft.inputValue(),'Synthetic unsaved scenario draft','route navigation must preserve unsaved input');
   if(label==='mobile')assert.equal(await page.locator('#terminal-mobile-view').inputValue(),'agent');
   else assert.equal(await page.locator('.terminal-nav-button[aria-current="page"] .terminal-function-code').innerText(),'AGENT');
   await draft.fill('');
   if(hasAgentTabs)await agent.locator('[data-agent-section="review"]').click();
   await page.evaluate(()=>window.scrollTo(0,0));
   if(hasIa)assert.ok(await agent.locator('#agent-priority-evidence').evaluate(el=>Boolean(el.compareDocumentPosition(document.querySelector('#research-agent .agent-unified'))&Node.DOCUMENT_POSITION_FOLLOWING)));
   await page.screenshot({path:path.join(out,label+'-AGENT.png'),animations:'disabled'});
   if(hasCloudDaily){
    const daily=agent.locator('#cloud-daily');
    await daily.getByText('查看最新日報').click();
    await daily.locator('pre').waitFor();
    assert.match(await daily.innerText(),/非今日.*已交付/);
    assert.match(await daily.locator('pre').innerText(),/<b>純文字<\/b>/);
    assert.ok(await daily.evaluate(el=>el.scrollWidth<=el.clientWidth));
    await daily.evaluate(el=>el.scrollIntoView({block:'center'}));
    await page.screenshot({path:path.join(out,label+'-daily.png'),animations:'disabled'});
    await daily.getByText('關閉').click();
    assert.equal(await daily.locator('pre').count(),0);
   }
   if(hasCloudTasks){
    const tasks=agent.locator('#cloud-tasks');
    page.once('dialog',dialog=>dialog.accept());
    await tasks.getByText('送出雲端研究').click();
    await tasks.locator('#cloud-tasks-status').filter({hasText:'已受理'}).waitFor();
    await tasks.getByText('查詢最近 20 筆').click();
    await tasks.getByText('查看報告').waitFor();
    await tasks.getByText('查看報告').click();
    await tasks.locator('pre').waitFor();
    assert.match(await tasks.locator('pre').innerText(),/<b>純文字<\/b>/);
    assert.ok(await tasks.evaluate(el=>el.scrollWidth<=el.clientWidth));
    await page.evaluate(()=>{window.__uiLongHoldings=true;});
    await tasks.getByText('查看報告').click();
    const report=tasks.locator('pre');
    await report.filter({hasText:'SAMPLE'}).waitFor();
    const overflow=await tasks.evaluate(el=>{
     const pre=el.querySelector('pre');
     return {panel:el.scrollWidth-el.clientWidth,report:pre.scrollWidth-pre.clientWidth};
    });
    console.log(label,'long holdings overflow (px)',overflow);
    if(!process.env.UI_ROOT){
     assert.deepEqual(overflow,{panel:0,report:0});
     assert.doesNotMatch(await report.innerText(),/alerts\.json/);
     if(label==='mobile')assert.match(await report.innerText(),/持倉占比 12\.34%/);
     await tasks.getByRole('button',{name:'風險提醒設定'}).click();
     await tasks.getByText('雲端提醒未啟用。',{exact:true}).waitFor();
     await tasks.getByLabel('單檔占比上限（%）').fill('0');
     await tasks.getByLabel('集中度 HHI 上限（0 至 1）').fill('0.25');
     page.once('dialog',dialog=>dialog.accept());
     await tasks.getByText('儲存雲端門檻').click();
     await tasks.getByText('已儲存。雲端提醒已啟用。').waitFor();
     assert.deepEqual(await page.evaluate(()=>window.__savedAlert),{kind:'HOLDINGS',revision:'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',limits:{max_single_pct:0,max_hhi:0.25}});
     assert.ok(await tasks.evaluate(el=>el.scrollWidth<=el.clientWidth));
     await tasks.locator('.cloud-alerts').screenshot({path:path.join(out,label+'-cloud-alerts.png')});
     await tasks.getByText('收起設定').click();
     assert.equal(await tasks.locator('input').count(),0);
     if(hasCloudReview){
      const review=tasks.locator('#cloud-review');
      await review.locator('#cloud-review-status').filter({hasText:'待審閱'}).waitFor();
      assert.equal(await review.getByRole('button',{name:'退回此報告'}).isDisabled(),true);
      await review.getByLabel('退回原因').selectOption('CHECK_SOURCE');
      assert.equal(await review.getByRole('button',{name:'退回此報告'}).isDisabled(),false);
      const approve=review.getByRole('button',{name:'核准此報告'});
      const sendBack=review.getByRole('button',{name:'退回此報告'});
      await review.screenshot({path:path.join(out,label+'-cloud-review.png')});
      page.once('dialog',dialog=>dialog.dismiss());
      await sendBack.click();
      assert.equal(await page.evaluate(()=>window.__reviewWrites||0),0);
      if(label==='mobile'){
       page.once('dialog',dialog=>dialog.accept());
       await sendBack.click();
       await review.locator('#cloud-review-status').filter({hasText:/已退回.*查來源/}).waitFor();
      }else{
       await review.getByLabel('退回原因').selectOption('');
       await page.evaluate(()=>{window.__lostReview=true;});
       page.once('dialog',dialog=>dialog.accept());
       await approve.click();
       await review.getByRole('button',{name:'以原決定核對回執'}).click();
       await review.locator('#cloud-review-status').filter({hasText:/已核對原決定回執.*已核准/}).waitFor();
      }
      assert.equal(await page.evaluate(()=>window.__reviewWrites),1);
      const savedReview=await page.evaluate(()=>window.__savedReview);
      assert.equal(savedReview.task_id,'11111111-1111-4111-8111-111111111111');
      assert.equal(savedReview.decision,label==='mobile'?'RETURN':'APPROVE');
      assert.equal(savedReview.reason,label==='mobile'?'CHECK_SOURCE':null);
      assert.match(savedReview.report_sha256,/^[0-9a-f]{64}$/);
      assert.equal(await review.getByRole('button',{name:'核准此報告'}).count(),0);
      assert.ok(await tasks.evaluate(el=>el.scrollWidth<=el.clientWidth));
     }
    }
    await tasks.locator('pre').evaluate(el=>el.scrollIntoView({block:'center'}));
    await page.screenshot({path:path.join(out,label+'-cloud-tasks.png'),animations:'disabled'});
    await tasks.getByText('關閉').click();
    assert.equal(await tasks.locator('pre').count(),0);
    assert.equal(await tasks.locator('#cloud-review').count(),0);
   }
   if(hasLite){
    const {invoke,token}=await import('../aos_gemini_lite_fixture.mjs');
    const button=agent.locator('#aos-lite-test');
    const endpoint='https://yrccanqxzrcoknzabifz.supabase.co/functions/v1/aos-gemini-lite';
    const actions=[];
    await page.route(endpoint,async route=>{
     const req=route.request();
     if(req.method()==='OPTIONS')return route.fulfill({status:204,headers:{
      'Access-Control-Allow-Origin':origin,'Access-Control-Allow-Methods':'POST',
      'Access-Control-Allow-Headers':'authorization, apikey, content-type'
     }});
     assert.equal(req.headers().authorization,token);
     actions.push(req.postDataJSON().action);
     const {packet,status}=await invoke({input:req.postData(),headers:{origin:'https://uptonke.github.io'}});
     await route.fulfill({status,json:packet,headers:{'Access-Control-Allow-Origin':origin}});
    });
    await page.evaluate(value=>{window.__uiLiteToken=value;},token.slice(7));
    page.once('dialog',dialog=>label==='desktop'?dialog.accept():dialog.dismiss());
    await button.click();
    const expected=label==='desktop'?'連線成功':'已取消';
    await agent.locator('#aos-lite-status').filter({hasText:expected}).waitFor({state:'visible',timeout:5000});
    assert.deepEqual(actions,label==='desktop'?['prepare','generate']:['prepare']);
    assert.ok(await button.isEnabled());
    await page.unroute(endpoint);
    await page.evaluate(()=>{delete window.__uiLiteToken;});
   }
   // The legacy details stays available for RCTL but restore its initial collapsed state.
   await selectTab('analytics:risk','RCTL');
   await page.getByText('④ 舊版量化統計與情境沙盒',{exact:true}).click();
  }
  for(const [tab,code] of [['monitor','MON'],['holdings','HOLD'],['advanced','MKT'],['analytics:risk','RCTL'],['analytics:optimizer','OPT'],['ledger','LEDG']]){
   await selectTab(tab,code);
   const route=tab.split(':')[0];
   const sections=page.locator('.terminal-content > section');
   const source=fs.readFileSync(path.join(root,'index.html'),'utf8');
   const routes=[...source.matchAll(/<section[^>]*v-show="currentTab === '([^']+)'"/g)].map(m=>m[1]);
   assert.ok(routes.includes(route),'known route '+route);
   await sections.nth(routes.indexOf(route)).waitFor({state:'visible'});
   assert.equal(await page.locator('.terminal-content > section:visible').count(),1);
   if(hasIa){
    if(code==='MON'){await page.getByRole('button',{name:'警報明細',exact:true}).click();assert.equal(await page.locator('#mon-alert-center').evaluate(el=>document.activeElement===el),true);}
    if(code==='HOLD'){const details=page.locator('#holdings-quant-details');await details.locator('#quant-meta-inline-panel-v10').waitFor({state:'attached',timeout:20000});assert.equal(await details.evaluate(el=>el.open),false);assert.ok(await details.evaluate(el=>el.previousElementSibling.matches('.holdings-terminal-shell')));await details.locator('summary').click();assert.equal(await details.evaluate(el=>el.open),true);await details.locator('summary').click();}
    if(code==='RCTL'||code==='OPT'){assert.ok(await page.locator('#synthetic-risk-engine-v03').evaluate(el=>Boolean(el.compareDocumentPosition(document.getElementById('mc-optimizer-research-v205'))&Node.DOCUMENT_POSITION_FOLLOWING)));assert.ok(source.indexOf('id="optimizer-decision-summary"')<source.indexOf('① 目標權重、來源依據與人工票據'));}
    if(code==='LEDG'){assert.equal(await page.locator('#ledger-initial-guidance').isVisible(),true);assert.equal(await page.getByRole('button',{name:'確認送出',exact:true}).isDisabled(),true);await page.getByRole('button',{name:'查閱流水帳',exact:true}).click();assert.equal(await page.locator('#ledger-records').evaluate(el=>document.activeElement===el),true);}
   }
   await page.evaluate(()=>window.scrollTo(0,0));
   await page.screenshot({path:path.join(out,label+'-'+code+'.png'),animations:'disabled'});
  }
  if(label==='desktop'){
   // Exercise each real change event and wait for its debounced cloud write before
   // editing the next field. This avoids racing the app's asynchronous save queue.
   const settingsCases=[['terminal-fx','33.25','exchangeRate',33.25],['terminal-buffer','7','liquidityBufferRatio',7],['terminal-sheet','https://docs.google.com/spreadsheets/d/synthetic-test/edit','sheetUrl','https://docs.google.com/spreadsheets/d/synthetic-test/edit']];
   for(const [id,value,key,expected] of settingsCases){
    const field=page.locator('#'+id);
    await field.focus();
    await field.fill(value);
    await field.blur(); // native change on commit; no synthetic direct store mutation
    try{
     await page.waitForFunction(({key,expected})=>JSON.parse(localStorage.getItem('ui-mock-settings')||'{}')[key]===expected,{key,expected});
     assert.equal(await field.inputValue(),value);
    }catch(error){
     console.error('Synthetic settings commit failed',id,await field.inputValue(),await page.evaluate(()=>JSON.parse(localStorage.getItem('ui-mock-settings')||'{}')));
     await page.screenshot({path:path.join(out,label+'-settings-failure.png')});
     throw error;
    }
   }
   const saved=await page.evaluate(()=>JSON.parse(localStorage.getItem('ui-mock-settings')||'{}'));
   for(const [, ,key,expected] of settingsCases)assert.equal(saved[key],expected);
   await page.reload();
   await page.getByText('系統初始化中（Supabase 同步中）...',{exact:true}).waitFor({state:'hidden'});
   for(const [id,value] of [['terminal-fx','33.25'],['terminal-buffer','7'],['terminal-sheet','https://docs.google.com/spreadsheets/d/synthetic-test/edit']])assert.equal(await page.locator('#'+id).inputValue(),value);
  }
  if(hasStat093){
   // Run after existing screenshots/settings checks; base has no separate
   // scenario controls. The fixture never accesses live services.
   const scenario=k=>page.getByRole('spinbutton',{name:'圖表情境 '+k,exact:true});
   const model=k=>page.getByRole('spinbutton',{name:'模型參數 '+k,exact:true});
   async function openMarket(){
    await page.getByText('系統初始化中（Supabase 同步中）...',{exact:true}).waitFor({state:'hidden'});
    await selectTab('advanced','MKT');
    await scenario('rf').waitFor({state:'visible'});
    if(hasPerfControl){
     for(const k of ['rf','rm','sm']){
      // Measure both controls in one layout snapshot: viewport-relative boxes
      // from separate protocol calls can differ when scroll anchoring moves the page.
      const layout=await page.evaluate(key=>{
       const a=document.querySelector('[aria-label="圖表情境 '+key+'"]'),b=document.querySelector('[aria-label="模型參數 '+key+'"]');
       if(!a||!b)return null;
       const rect=el=>{const {x,y,width,height}=el.getBoundingClientRect();return {x,y,width,height};};
       return {a:rect(a),b:rect(b),sameParent:a.parentElement===b.parentElement,rows:[getComputedStyle(a).gridRowStart,getComputedStyle(b).gridRowStart],scrollY:window.scrollY};
      },k);
      assert.ok(layout&&layout.sameParent&&layout.rows[0]===layout.rows[1]&&layout.a.width>0&&layout.b.width>0&&layout.a.height>0&&layout.b.height>0&&Math.abs(layout.a.y-layout.b.y)<4&&layout.b.x>=layout.a.x+layout.a.width-1,`scenario and model controls must be side by side (${label}/${k}): ${JSON.stringify(layout)}`);
     }
    }
   }
   await openMarket();
   if(hasVisual130){
    await page.waitForFunction(()=>window.Chart?.getChart(document.getElementById('smlChart')));
    const theme=await page.evaluate(()=>({color:window.Chart.defaults.color,border:window.Chart.defaults.borderColor,size:window.Chart.defaults.font.size}));
    assert.deepEqual(theme,{color:'#b9c8da',border:'#334155',size:12});
   }
   for(const k of ['rf','rm','sm'])assert.equal(await scenario(k).inputValue(),'');
   await page.evaluate(()=>sessionStorage.setItem('ui-mock-stat-market','zero'));
   await page.reload();await openMarket();
   for(const k of ['rf','rm','sm'])assert.equal(await scenario(k).inputValue(),'0');
   assert.equal(await model('rf').inputValue(),'1.5');
   assert.equal(await model('rm').inputValue(),'10');
   assert.equal(await model('sm').inputValue(),'15');
   await page.waitForFunction(()=>{
    const s=window.Chart?.getChart(document.getElementById('smlChart'))?.data.datasets[2]?.data;
    const c=window.Chart?.getChart(document.getElementById('cmlChart'))?.data.datasets[2]?.data;
    return s?.length===2&&s.every(p=>p.y===0)&&c?.length===0;
   });
   await scenario('rf').fill('2.5');
   assert.equal(await model('rf').inputValue(),'1.5');
   await page.waitForFunction(()=>{
    const p=window.Chart?.getChart(document.getElementById('smlChart'))?.data.datasets[2]?.data;
    return p?.length===2&&p[0].y===2.5;
   });
   await scenario('rf').fill('');
   assert.equal(await scenario('rf').inputValue(),'');
   await page.waitForFunction(()=>window.Chart?.getChart(document.getElementById('smlChart'))?.data.datasets[2]?.data?.length===0);
   await page.reload();await openMarket();
   assert.equal(await scenario('rf').inputValue(),'0','reload resets manual clear to current macro');
   await page.evaluate(()=>sessionStorage.removeItem('ui-mock-stat-market'));
   await page.reload();await openMarket();
   for(const k of ['rf','rm','sm'])assert.equal(await scenario(k).inputValue(),'');
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+2),'STAT scenario control overflow');
   console.log('STAT V093 real Vue controls / synthetic macro hydration passed: '+label);
  }
  if(hasResponsive && label==='desktop'){
   const extra=path.join(out,'responsive');fs.mkdirSync(extra,{recursive:true});
   const allRoutes=[['summary','PORT'],['holdings','HOLD'],['monitor','MON'],['ledger','LEDG'],['performance','PERF'],['decision-attribution','ATTR'],['risk-attribution','RISK'],['analytics:risk','RCTL'],['advanced','MKT'],['econometrics','ECON'],['analytics:optimizer','OPT'],['agent','AGENT'],['allocation-policy','ALOC'],['governance','AUDT']];
   for(const [vw,vh] of [[1920,1080],[2560,1440],[1024,768],[768,1024],[430,932],[320,700]]){
    await page.setViewportSize({width:vw,height:vh});
    const routes=vw>=1800?allRoutes:allRoutes.filter(x=>['PORT','HOLD','LEDG','PERF'].includes(x[1]));
    for(const [tab,code] of routes){
     if(vw<1024){
      const mobileNav=page.locator('#terminal-mobile-view');
      await mobileNav.selectOption(tab);
      assert.equal(await mobileNav.inputValue(),tab,vw+' '+code+' selected mobile route');
     }else await selectTab(tab,code);
     await page.locator('.terminal-content > section:visible').waitFor({state:'visible'});
     await page.evaluate(async()=>{window.scrollTo(0,0);await document.fonts.ready;await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));});
     const size=await page.evaluate(()=>({viewport:window.innerWidth,height:window.innerHeight,document:document.documentElement.scrollWidth}));
     assert.equal(size.viewport,vw,vw+' '+code+' viewport width');
     assert.equal(size.height,vh,vw+' '+code+' viewport height');
     assert.ok(size.document<=size.viewport+2,vw+' '+code+' horizontal document overflow '+JSON.stringify(size));
     if(code==='PORT'){
      if(!process.env.UI_ROOT){
       const hq=page.getByRole('link',{name:'HQ 研究總部'});
       assert.equal((await hq.innerText()).trim(),vw===320||vw===1024?'HQ':'HQ 研究總部');
       const box=await hq.boundingBox();
       assert.ok(box.x>=0 && box.x+box.width<=vw && box.y>=0 && box.y+box.height<=vh, 'HQ switch visible at '+vw);
      }
      const skip=page.locator('#terminal-skip-main');await skip.focus();await skip.press('Enter');
      assert.equal(await page.locator('#terminal-main').evaluate(el=>document.activeElement===el),true,'keyboard skip target');
      await page.evaluate(()=>window.scrollTo(0,0));
     }
     if(code==='LEDG'){
      const columns=await page.locator('.ledger-responsive-grid').evaluate(el=>getComputedStyle(el).gridTemplateColumns.split(' ').length);
      assert.equal(columns,vw>=1600?3:vw>=768?2:1,'ledger columns');
      assert.equal(await page.getByRole('button',{name:'確認送出',exact:true}).isDisabled(),true,'ledger submit remains guarded');
     }
     if(code==='HOLD'&&vw<768)assert.equal(await page.locator('#holdings-empty-mobile').isVisible(),true,'mobile empty holdings state');
     if(code==='HOLD'&&vw>=1024){
      const body=page.locator('#holdingsBodyScroll');await body.focus();
      assert.equal(await body.evaluate(el=>document.activeElement===el),true,'holdings keyboard scroll focus');
      const empty=page.locator('#holdings-empty-desktop');
      assert.equal(await empty.isVisible(),true,'empty synthetic ledger has explicit body row');
      const dimensions=await body.evaluate(el=>({client:el.clientWidth,scroll:el.scrollWidth,height:el.clientHeight,table:el.querySelector('table').getBoundingClientRect().width,header:document.querySelector('#holdingsHeaderScroll table').getBoundingClientRect().width}));
      assert.ok(dimensions.height>0&&dimensions.scroll>dimensions.client,vw+' wide financial table remains scrollable '+JSON.stringify(dimensions));
      assert.ok(Math.abs(dimensions.table-dimensions.header)<=1,vw+' aligned header/body width '+JSON.stringify(dimensions));
      await body.evaluate(el=>{el.scrollLeft=200;});
      await page.waitForFunction(()=>{const b=document.getElementById('holdingsBodyScroll'),h=document.getElementById('holdingsHeaderScroll');return b.scrollLeft>0&&Math.abs(b.scrollLeft-h.scrollLeft)<=1;});
      assert.equal(await page.locator('.holdings-fake-header-anchor').evaluate(el=>getComputedStyle(el).position),'sticky');
      await body.evaluate(el=>{el.scrollLeft=0;});
      await page.waitForFunction(()=>document.getElementById('holdingsHeaderScroll').scrollLeft===0);
     }
     await page.evaluate(()=>{document.activeElement?.blur();window.scrollTo(0,0);});
     await page.screenshot({path:path.join(extra,vw+'x'+vh+'-'+code+'.png'),animations:'disabled'});
    }
   }
   await page.setViewportSize({width,height});
   console.log('UI 1.2.0 responsive matrix: synthetic desktop, tablet and phone routes checked');
  }
  if(label==='desktop'&&!process.env.UI_ROOT&&fs.existsSync(path.join(root,'tests/ui/research-os-v481/incumbent-probe.mjs'))){
   const {collectIncumbentEvidence}=await import(path.join(root,'tests/ui/research-os-v481/incumbent-probe.mjs'));
   const guestMock=mock.replace("getSession:async()=>({data:{session:{user:{id:'synthetic-ui'}}},error:null})","getSession:async()=>({data:{session:null},error:null})").replace("getUser:async()=>({data:{user:{id:'synthetic-ui'}},error:null})","getUser:async()=>({data:{user:null},error:null}),signInWithPassword:async()=>({error:{message:'Synthetic denied'}})");
   assert.ok(guestMock.includes("message:'Synthetic denied'")&&guestMock.includes('session:null'));
   await collectIncumbentEvidence({page,selectTab,out,root,guestMock});
   if(fs.existsSync(path.join(root,'tests/ui/research-os-v481/populated-probe.mjs'))){
    const {collectPopulatedEvidence}=await import(path.join(root,'tests/ui/research-os-v481/populated-probe.mjs'));
    await collectPopulatedEvidence({context:page.context(),out,root,seed,mock});
   }
  }
  if(hasUiReadiness){
   for(const mode of ['missing','fail']){
    await page.evaluate(m=>sessionStorage.setItem('ui-mock-portfolio-read',m),mode);
    await page.reload();
    await page.getByText('系統初始化中（Supabase 同步中）...',{exact:true}).waitFor({state:'hidden'});
    await selectTab('summary','PORT');
    const state=mode==='missing'?'missing':'unavailable';
    const hero=page.locator('.terminal-hero[data-portfolio-readiness="'+state+'"]');
    await hero.waitFor({state:'visible'});
    assert.deepEqual((await hero.locator('strong').allTextContents()).map(x=>x.trim()),['—','—','—','—'],mode+' must not display a false zero');
    if(mode==='fail'){
     assert.match(await page.locator('#portfolio-overview .management-notice').first().innerText(),/無法判定私人報告/);
     await selectTab('performance','PERF');
     assert.deepEqual(await page.locator('#perf-report-control button').evaluateAll(bs=>bs.map(b=>b.disabled)),[true,true,true]);
     assert.match(await page.locator('#perf-control-readiness').innerText(),/不可用/);
    }
   }
   console.log('Overview readiness and report control synthetic states: '+label);
  }
  if(!process.env.UI_ROOT){
   const toHQ=page.getByRole('link',{name:'HQ 研究總部'});
   assert.ok(await toHQ.isVisible());
   assert.equal((await toHQ.boundingBox()).height,(await page.locator('.terminal-toolbar .tool-btn-red').boundingBox()).height);
   assert.equal(await page.evaluate(()=>performance.getEntriesByType('resource').some(r=>r.name.includes('/assets/hq/'))),false);
   await toHQ.click();
   await page.waitForURL(origin+'/hq.html');
   await page.click('#pending');
   await page.click('#detail [data-id="13"]');
   await page.click('[data-command="approve"]');
   assert.equal(await page.innerText('#detail .state'),'已完成');
   await page.getByRole('link',{name:'投資終端機'}).click();
   await page.waitForURL(origin+'/index.html');
   await toHQ.click();
   await page.click('#agents');
   await page.click('#detail [data-id="13"]');
   assert.equal(await page.innerText('#detail .state'),'已完成');
   console.log('Terminal → HQ → Terminal → HQ with simulated decision retained: '+label);
   const models=['NORMAL_SHRINK','STUDENT_T_SHRINK','HISTORICAL_SIMULATION'];
   const rows=[1,13].flatMap(horizon=>models.flatMap(model=>[.95,.975,.99].map(level=>({
    horizon,model,level,var:{previous_pct:2,current_pct:2.5,delta_pp:.5},es:{previous_pct:4,current_pct:3.75,delta_pp:-.25}
   }))));
   const weekly={status:'COMPARABLE',version:'MC 2.4',weights_changed:true,previous:'2026-12-12',
    current:'2026-12-19',rows,panel_sha256:['a'.repeat(64),'b'.repeat(64)]};
   const archive={status:'ARCHIVED',protocol:'MC_STATIC_HS_ROLLING52_V1',research_only:true,execution_permission:false,
    first_origin:weekly.previous,last_origin:weekly.current,archived_weeks:2,scores:[],weekly_comparison:weekly};
   const brief={version:'AOS_WEEKLY_BRIEF_V1',research_only:true,execution_permission:false,
    alerts:{status:'ALERT_UNVERIFIED',evidence:'CRO｜合成集中度提醒'},
    status:'PARTIAL',nav_as_of:weekly.current,body:'CIO｜合成資料\n待關注｜無法核對市場基準\n'+ 'a'.repeat(64)};
   const payload={...seed,performance_attribution:{...report,nav_as_of:weekly.current,monte_carlo_prospective:archive,aos_weekly_brief:brief}};
   await page.evaluate(()=>sessionStorage.removeItem('ui-mock-portfolio-read'));
   await page.route(url=>url.href.includes('@supabase/supabase-js@2'),route=>route.fulfill({
    contentType:'application/javascript',body:terminalMock.replace(JSON.stringify(seed),()=>JSON.stringify(payload))
   }));
   await page.goto(hasWeeklyBrief?origin+'/index.html#aos-weekly-brief':origin);
   await page.locator('.terminal-hero[data-portfolio-readiness="ready"]').waitFor({state:'visible'});
   if(hasWeeklyBrief){
    const panel=page.locator('#aos-weekly-brief[open]');
    await panel.waitFor({state:'visible'});
    assert.match(await panel.innerText(),/部分交付/);
    if(!process.env.UI_ROOT)assert.match(await panel.innerText(),/有提醒，部分未核對[\s\S]*合成集中度提醒/);
    assert.match(await panel.innerText(),/待關注/);
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2));
    await panel.screenshot({path:path.join(out,label+'-aos-weekly.png'),animations:'disabled'});
   }
   await selectTab('econometrics','ECON');
   if(label==='mobile') await selectTab('econ-archive');
   else await page.locator('[data-econ-page="econ-archive"]').click();
   const comparison=page.locator('#mc-weekly-comparison');
   await comparison.waitFor({state:'visible'});
   assert.equal(await comparison.locator('tbody tr').count(),18);
   assert.match(await comparison.innerText(),/\+0\.50 百分點/);
   assert.match(await comparison.innerText(),/-0\.25 百分點/);
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2));
   await comparison.screenshot({path:path.join(out,label+'-mc-weekly.png'),animations:'disabled'});
   const firstGroup=comparison.locator('details').first();
   await firstGroup.locator('summary').press('Enter');
   assert.equal(await firstGroup.evaluate(el=>el.open),false);
  }
  await context.close();
 }
 assert.deepEqual(errors,[],'Browser execution errors');
 console.log('UI acceptance: synthetic browser navigation, financial display, settings mock persistence and screenshots passed');
}finally{await browser.close();}
