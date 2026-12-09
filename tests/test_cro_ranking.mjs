import fs from 'node:fs';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {TextEncoder} from 'node:util';
import {performance} from 'node:perf_hooks';
const source=fs.readFileSync('assets/js/src/app.bundle.source.js','utf8');
assert.equal(source,fs.readFileSync('assets/js/app.bundle.js','utf8'));
const a=source.indexOf('// BEGIN CRO reliability helpers v1.1.0'),b=source.indexOf('// END CRO ranking v1.3.0');
assert.ok(a>=0&&b>a);
const production=source.slice(source.indexOf('async function generateQuantInsight()'),source.indexOf('function generateAutoViews()'));
const ctx=vm.createContext({AbortController,setTimeout,clearTimeout,Date,JSON,Promise,console,TextEncoder,performance});
vm.runInContext(source.slice(a,b)+'\nthis.api={croRegistry,croRankRules,croFocusCandidates,croValidateSelection,croCompareRanks,croContext,croContextLines,croCompact,croCompression,croUsage,croV130Render,croFrequencyAudit,croPeriodSharpe,croFixedWeekly,croWeeklyRisk,croProtectedNav,croAlphaFrequency,croArchiveMatches,croHacLines,weeklySharpeHac,croCommonEligible,croInferenceDashboard};',ctx);
const {croRegistry,croRankRules,croFocusCandidates,croValidateSelection,croCompareRanks,croContext,croContextLines,croCompact,croCompression,croUsage,croV130Render}=ctx.api;
const base={
 report_metadata:{not_an_execution_order:true},
 return_metrics:{strict_twr_available:false,modified_dietz_return_annualized:'8.25%',money_weighted_return_mwr_xirr_annualized:'10.50%',capm_alpha_proxy:'1.20%',
  realized_jensen_vs_spy:{alpha_annualized_pct:2.3,hac_t_stat:.4,hac_p_value:.66,ci95_annualized_pct:[-5,9],n:40},
  realized_jensen_vs_twii:{alpha_annualized_pct:.4,hac_t_stat:.1,hac_p_value:.9,ci95_annualized_pct:[-3,4],n:40},realized_jensen_benchmark_alpha_spread_pp:1.9},
 risk_efficiency:{historical_psr_sample_n:40,historical_psr:'63.25%',historical_psr_benchmark_sharpe:0,historical_sharpe:'.31',historical_psr_min_track_record_95_obs:500,portfolio_volatility:'12.0%',sortino_ratio:0.4,treynor_ratio:0.2},
 portfolio_xray:{usd_exposure_pct:'70%',pc1_explained:'29%',etf_lookthrough_status:'partial_missing_funds',etf_supported_sleeve_pct_of_portfolio:62,etf_mapped_underlying_pct_of_portfolio:50,etf_supported_sleeve_equity_coverage_pct:80,etf_top_underlying:[{ticker:'AAA',portfolioWeightPct:2}],etf_pairwise_constituent_overlap:[{fundA:'ETF1',fundB:'ETF2',overlapPct:42}],etf_missing_funds:['ETF3'],etf_stale_funds:[],etf_nonofficial_source_funds:[]},
 regime_rebalance_monitor:{overweight_trim_candidates:1,underweight_add_candidates_actionable:1,underweight_add_candidates_blocked_by_buffer:1,planned_trim_total_pp:2,planned_add_total_pp:2,rule_threshold_pp:3,buffer_floor_pct:'0%',buffer_floor_status:'DISABLED_ZERO_FLOOR',buffer_blocking_risk_buys:'NO',target_cash_pct:0,self_financing_within_005pp:true,target_vector_complete:true,
 rebalance_alerts_with_direction:[{ticker:'AAA',direction:'TRIM',execution_status:'ACTIONABLE',planned_trade_pct:-2,signed_drift_pp:3,current_weight_pct:13,target_weight_pct:10,post_trade_weight_pct:11},{ticker:'BBB',direction:'ADD',execution_status:'ACTIONABLE',planned_trade_pct:2,signed_drift_pp:-4,current_weight_pct:6,target_weight_pct:10,post_trade_weight_pct:8},{ticker:'CCC',direction:'ADD',execution_status:'BLOCKED_BY_CRO',planned_trade_pct:0}]},
 tail_crash_radar_1w:{crisis_sample_count:8,downside_sample_count:15,crisis_correlation:.33,downside_beta:1.04,tail_ci_level_pct:95,crisis_correlation_ci95_block_bootstrap:[-.9,.92],downside_beta_ci95_block_bootstrap:[.52,1.62]},
 same_horizon_tail_comparison:{horizon_weeks:13,historical_horizon_weeks:13,historical_sample_count:25,historical_current_weight_var95:'-2.1%',historical_current_weight_es95:'-3.1%',jump_stress_var95:'-8%',jump_stress_es95:'-15%',jump_stress_probability_below_threshold:'5%',jump_stress_threshold:'-10%'},
 evt_tail_1d_robust:{return_frequency:'daily',horizon_days:1,daily_sample_count:400,evt_shape_xi:.12,evt_shape_xi_ci95_block_bootstrap:[-.1,.3],evt_var95:'-.8%',evt_es95:'-1.2%',evt_threshold:'-.5%',evt_exceedance_count:50,threshold_valid_count:4,xi_sign_stability:'all_positive'}
};
const f=croRegistry(base),candidates=croFocusCandidates(f),rules=Array.from(croRankRules(f));
assert.equal(rules.length,3);
assert.equal(rules[0],'REB_BLOCK');
assert.deepEqual(Array.from(croRankRules(f)),rules);
assert.deepEqual(Array.from(croValidateSelection(JSON.stringify({contract:'CRO_EVIDENCE_SELECTION_V120',focus_ids:rules}),candidates)),rules);
const compare=croCompareRanks(rules,['RET_DIETZ','TAIL_HES','EVT_XI'],f);
assert.ok(compare.id_overlap<=3&&compare.group_overlap>=compare.id_overlap);
const compact=croCompact(candidates);
assert.deepEqual(JSON.parse(JSON.stringify(compact.rows.map(row=>Object.fromEntries(compact.columns.map((k,i)=>[k,row[i]]))))),JSON.parse(JSON.stringify(candidates)));
const compression=croCompression(candidates);
assert.ok(compression.compact<compression.old);
const contextInput={history:[{date:'2026-02-01',dailyReturn:null},{date:'2026-02-08',dailyReturn:.01}],allHistory:[{date:'2026-01-01'},{date:'2026-02-08'}],start:'2026-02-01',frequency:'Weekly',stats:{psrSampleN:1,mwrStatus:'AMBIGUOUS_SIGN_PATTERN',mwrShortPeriod:true,psrMinTrl95:'∞'},alpha:{spy:{sampleStart:'2026-01-01',sampleEnd:'2026-02-08',n:5}},report:{nav_as_of:'2026-02-08',engine_version:'v1.0'},generatedAt:'2026-02-09T00:00:00Z'};
const context=croContext(contextInput);
assert.equal(context.start,'2026-02-01');
assert.equal(context.spy.start,'2026-01-01');
assert.equal(context.valid_returns,1);
assert.match(croContextLines(context).join('\n'),/MinTRL95 無有限解/);
assert.match(croContextLines(context).join('\n'),/各來源期間可不同/);
assert.equal(croContext({...contextInput,start:'2026-02-30'}).requested_start,null);
assert.equal(croContext({...contextInput,frequency:'<script>'}).frequency,null);
const {croFrequencyAudit,croPeriodSharpe}=ctx.api;
const weekly=[{date:'2026-01-01'},{date:'2026-01-08'},{date:'2026-01-15'}];
assert.equal(croFrequencyAudit(weekly,'Weekly').status,'EQUAL_INTERVALS');
const irregular=croFrequencyAudit([...weekly,{date:'2026-01-16'}],'Weekly');
assert.equal(irregular.status,'IRREGULAR');
assert.equal(croPeriodSharpe([.01,.02,.03],.04,52,irregular),null);
assert.ok(Number.isFinite(croPeriodSharpe([.01,.02],.04,52,croFrequencyAudit(weekly,'Weekly'))));
assert.equal(croFrequencyAudit([...weekly,weekly[0]],'Weekly').status,'INVALID_DATES');
assert.equal(croFrequencyAudit(weekly,'Daily').status,'FREQUENCY_MISMATCH');
const {croFixedWeekly,croWeeklyRisk}=ctx.api;
const generated=Array.from({length:35},(_,i)=>({date:new Date(Date.UTC(2026,3,11)+i*7*86400000).toISOString().slice(0,10),assets:100+i+(i%3)}));
generated.splice(3,1);generated.push({date:'2026-05-01',assets:104});
const panel=croFixedWeekly(generated,(a,b)=>b.assets/a.assets-1);
assert.equal(panel.expected,34);assert.equal(panel.eligible,32);assert.equal(panel.extra,1);
assert.deepEqual(Array.from(panel.missing),['2026-05-02','2026-05-09']);
const wr=croWeeklyRisk(panel,.04,opts=>{assert.equal(opts.nObs,32);return .6;},()=>({finite:false}));
assert.equal(wr.psr,60);assert.equal(wr.psr_n,32);assert.equal(wr.inference,'GAPPED_MODEL_CONDITIONAL');
assert.equal(croFixedWeekly([...generated,generated[0]],()=>.01).status,'INVALID_DATES');
assert.equal(ctx.api.croProtectedNav({valuation:{capture_mode:'automated_completed_daily_marks'}}),true);
assert.equal(ctx.api.croProtectedNav({}),false);
assert.equal(ctx.api.croAlphaFrequency({minPeriodDays:2,maxPeriodDays:8,n:35,sampleStart:'2026-04-18',sampleEnd:'2026-12-05'}),'MIXED_INTERVALS');
assert.equal(ctx.api.croAlphaFrequency({minPeriodDays:7,maxPeriodDays:7,n:3,sampleStart:'2026-04-18',sampleEnd:'2026-05-02'}),'CONTIGUOUS_WEEKLY');
assert.equal(ctx.api.croAlphaFrequency({minPeriodDays:7,maxPeriodDays:7,n:2,sampleStart:'2026-04-18',sampleEnd:'2026-05-02'}),'GAPPED_WEEKLY');
const mixed=JSON.parse(JSON.stringify(base));mixed.return_metrics.realized_jensen_vs_spy.frequency_status='MIXED_INTERVALS';
const mf=croRegistry(mixed);assert.equal(mf.SPY_ALPHA.value,2.3);assert.equal(mf.SPY_P.value,null);assert.equal(mf.SPY_LO.value,null);
const actualHacSource=fs.readFileSync('scripts/cro_sharpe_hac_v150.mjs','utf8').replace(/^\/\/[^\n]*\n/,'').replace('export function weeklySharpeHac(','function weeklySharpeHac(').trim();
assert.equal(source.split('// BEGIN shared CRO Sharpe HAC v150\n')[1].split('\n// END shared CRO Sharpe HAC v150')[0],actualHacSource);
assert.equal(wr.hac.status,'AVAILABLE_RESEARCH_ONLY');
assert.equal(wr.hac.n,32);assert.equal(wr.hac.calendar_pairs[0].count,30);
assert.ok(Math.abs(wr.hac.annualized_sharpe-wr.sharpe)<1e-12);
assert.match(ctx.api.croHacLines({...context,weekly:wr}).join('\n'),/HAC p 值不是 PSR/);
const ends=panel.returns.map(x=>x.end);
const syntheticCommon={version:'1.5.6',status:'AVAILABLE_RESEARCH_ONLY',research_only:true,execution_permission:false,sample_dates:ends,n:ends.length,expected:34,benchmarks:{}};
for(const k of ['SPY_PRICE','SPY_ADJ','TWII_PRICE','TW50_ADJ'])syntheticCommon.benchmarks[k]={status:'AVAILABLE_RESEARCH_ONLY',method:'CALENDAR_WEEK_BARTLETT_OLS_V1',research_only:true,execution_permission:false,n:ends.length,expected:34,sample_start:ends[0],sample_end:ends.at(-1),primary_lag:4,alpha_annualized_pct:-20,beta:1,primary:{lag:4,status:'ASYMPTOTIC_RESEARCH_ONLY',p_two_sided:.2,ci95:[-50,10]}};
assert.equal(ctx.api.croCommonEligible(syntheticCommon,ends),true);
assert.equal(ctx.api.croCommonEligible(syntheticCommon,ends.slice(1)),false);
const cc=JSON.parse(JSON.stringify(base));cc.return_metrics.common_weekly=syntheticCommon;cc.return_metrics.weekly_end_dates=ends;
const cf=croRegistry(cc);assert.equal(cf.SPY_ADJ_ALPHA.value,-20);assert.ok(croFocusCandidates(cf).some(x=>x.id==='SPY_ADJ_ALPHA'));assert.ok(!croFocusCandidates(cf).some(x=>x.id==='SPY_ALPHA'));
const dash=ctx.api.croInferenceDashboard({context:{weekly:wr,common_jensen:syntheticCommon,common_eligible:true}});assert.equal(dash.alphas[0].plot.value,'-20.00%');assert.equal(dash.sharpePlot!==null,true);
const sampleUsage={attempts:1,usage:{promptTokenCount:100,candidatesTokenCount:20,thoughtsTokenCount:10,totalTokenCount:130}};
assert.equal(croUsage(sampleUsage,'','').estimate,null);
assert.equal(croUsage(sampleUsage,'3','15').estimate,.00075);
assert.equal(croUsage({...sampleUsage,attempts:2},3,15).runCost,null);
assert.equal(croUsage({attempts:1,usage:{promptTokenCount:100,candidatesTokenCount:20}},3,15).estimate,null);
assert.equal(croUsage({attempts:1,usage:{promptTokenCount:100,candidatesTokenCount:20,totalTokenCount:120}},3,15).t,0);
assert.equal(croUsage({attempts:1,usage:null},3,15).estimate,null);
const telemetry={i:0,o:0,t:0,calls:0,estimate:0,runCost:0,ms:1};
const output=croV130Render(f,base,rules,context,'RULE',telemetry,compare,compression);
assert.equal(output.length,21);
assert.match(output[0],/AGENT 1\.5\.6/);
assert.match(output.join('\n'),/模型請求 0/);
assert.match(output.join('\n'),/Frequency Audit/);
assert.match(output.join('\n'),/Liquidity Governance/);
assert.match(output.join('\n'),/Evidence Ranking/);
assert.match(output.at(-1),/Review.*不授權交易/);
// Exercise actual production function against in-memory auth/database/fetch.
let writes=0,calls=0,prompts=0,stored=null,mode='RULE',changeContext=false;
const ref=v=>({value:v});
Object.assign(ctx,{isLoggedIn:ref(true),cloudHydrated:ref(true),isCroThinking:ref(false),croRun:null,croSaving:ref(false),croStatus:ref(''),croMode:ref(mode),croModel:ref('gemini-2.5-flash'),croInputPrice:ref('3'),croOutputPrice:ref('15'),croInsight:ref(null),croGeneratedSnapshot:ref(null),performanceAttribution:ref(null),
 buildCroPayload:()=>base,currentCroContext:stamp=>croContext({...contextInput,generatedAt:stamp,start:changeContext?'2026-02-02':contextInput.start}),
 window:{confirm:()=>true},prompt:()=>{prompts++;throw Error('unexpected browser key prompt');},supabaseUrl:'https://synthetic.invalid',supabaseKey:'synthetic-publishable',
 fetch:async(url,opts)=>{calls++;assert.match(url,/\/functions\/v1\/agent-gemini-v1805$/);assert.equal(opts.headers['x-goog-api-key'],undefined);assert.equal(opts.headers.Authorization,'Bearer synthetic-token');const body=JSON.parse(opts.body);assert.ok(Array.isArray(body.rows));assert.doesNotMatch(JSON.stringify(body),/AMBIGUOUS_SIGN_PATTERN|trade_reason/);return {ok:true,status:200,json:async()=>({candidates:[{finishReason:'STOP',content:{parts:[{text:JSON.stringify({contract:'CRO_EVIDENCE_SELECTION_V120',focus_ids:['RET_DIETZ','TAIL_HES','EVT_XI']})}]}}],usageMetadata:sampleUsage.usage})};},
 supabase:{auth:{getSession:async()=>({data:{session:{user:{id:'synthetic'},access_token:'synthetic-token'}},error:null})},from:()=>({update(row){stored=row;writes++;return this;},select(){return this;},eq(){return this;},single(){return this;},abortSignal(){return Promise.resolve({data:stored,error:null});}})}});
vm.runInContext(production+'\nthis.generate=generateQuantInsight;',ctx);
await ctx.generate();
assert.equal(writes,1);
assert.equal(calls,0);
assert.equal(prompts,0);
assert.match(ctx.croInsight.value.join('\n'),/規則排序（不呼叫模型）/);
assert.match(ctx.croInsight.value.join('\n'),/NAV 分析 2026-02-01 至 2026-02-08/);
ctx.croMode.value='AI';await ctx.generate();
assert.equal(calls,1);assert.equal(prompts,0);assert.equal(writes,2);
assert.match(ctx.croInsight.value.join('\n'),/AI 輔助排序/);
assert.match(ctx.croInsight.value.join('\n'),/一致度非正確率/);
assert.match(ctx.croInsight.value.join('\n'),/USD 0\.000750/);
const prior=ctx.croInsight.value;
ctx.fetch=async()=>{calls++;changeContext=true;return {ok:true,status:200,json:async()=>({candidates:[{finishReason:'STOP',content:{parts:[{text:JSON.stringify({contract:'CRO_EVIDENCE_SELECTION_V120',focus_ids:['RET_DIETZ','TAIL_HES','EVT_XI']})}]}}]})};};
await ctx.generate();
assert.equal(writes,2);assert.equal(ctx.croInsight.value,prior);assert.match(ctx.croStatus.value,/資料變更/);
assert.equal(ctx.isCroThinking.value,false);
// Explicitly missing RPC is the only server response eligible for legacy fallback.
changeContext=false;ctx.croMode.value='RULE';
let archiveCalls=0,archiveRow=null,archiveReadMismatch=false;
const legacyFrom=ctx.supabase.from;
ctx.supabase.from=table=>table==='cro_review_history_v140'?{select(){return this;},eq(){return this;},single(){return this;},abortSignal(){return Promise.resolve({data:archiveReadMismatch?{...archiveRow,lines:[]}:archiveRow,error:null});}}:legacyFrom();
ctx.supabase.rpc=(name,args)=>({abortSignal:async()=>{
 archiveCalls++;assert.equal(name,'save_cro_review_v140');
 assert.equal(args.p_snapshot.verdict,'REVIEW');assert.equal(args.p_snapshot.not_an_execution_order,true);
 assert.equal(args.p_snapshot.facts.SPY_ALPHA,2.3);
 assert.equal(args.p_snapshot.facts.EFF_PSR,63.25);
 archiveRow={client_generated_at:args.p_stamp,recorded_at:args.p_stamp,snapshot:args.p_snapshot,lines:args.p_lines};
 stored={cro_insight:args.p_lines,cro_last_update:args.p_stamp};return {data:stored,error:null};
}});
await ctx.generate();assert.equal(archiveCalls,1);assert.equal(writes,2);
assert.match(ctx.croStatus.value,/歷史快照已同步保存/);
archiveReadMismatch=true;await ctx.generate();assert.match(ctx.croStatus.value,/雲端儲存未核證/);assert.equal(writes,2);archiveReadMismatch=false;
ctx.supabase.rpc=()=>({abortSignal:async()=>({error:{code:'PGRST202'}})});
await ctx.generate();assert.equal(writes,3);assert.match(ctx.croStatus.value,/僅保存最新報告/);
ctx.supabase.rpc=()=>({abortSignal:async()=>({error:{code:'42501'}})});
await ctx.generate();assert.equal(writes,3);assert.match(ctx.croStatus.value,/雲端儲存未核證/);
// Actual unified function: one valid model selection, then the existing verified CRO save.
ctx.croMode.value='AI';ctx.supabase.rpc=(name,args)=>({abortSignal:async()=>{
 archiveCalls++;assert.equal(name,'save_cro_review_v140');archiveRow={client_generated_at:args.p_stamp,recorded_at:args.p_stamp,snapshot:args.p_snapshot,lines:args.p_lines};stored={cro_insight:args.p_lines,cro_last_update:args.p_stamp};return {data:stored,error:null};
}});
let invalidPlan=false,unifiedCalls=0;
ctx.fetch=async(_url,opts)=>{unifiedCalls++;const body=JSON.parse(opts.body);assert.equal(body.unified,true);assert.equal(body.action,'generate');return {ok:true,status:200,json:async()=>({candidates:[{finishReason:'STOP',content:{parts:[{text:JSON.stringify({contract:'CRO_EVIDENCE_SELECTION_V120',focus_ids:['RET_DIETZ','TAIL_HES','EVT_XI'],decision_draft:invalidPlan?'EXECUTION_REPORTED':'DEFER',scenario_draft:'FIXED_TARGET'})}]}}],usageMetadata:sampleUsage.usage})};};
const beforeArchive=archiveCalls;
const unified=await ctx.generate({agentResearch:true});
assert.equal(unifiedCalls,1);assert.equal(archiveCalls,beforeArchive+1);assert.equal(unified.proposal.decision_draft,'DEFER');assert.equal(unified.proposal.scenario_draft,'FIXED_TARGET');assert.equal(unified.archived,true);
invalidPlan=true;const rejected=await ctx.generate({agentResearch:true});assert.equal(rejected,undefined);assert.equal(archiveCalls,beforeArchive+1);
// Reproduce the actual orchestrator after PostgREST normalizes JSONB key order and timestamptz.
const orchestrator=source.slice(source.indexOf('async function runAgentResearch()'),source.indexOf('async function generateQuantInsight()'));
const reverseKeys=x=>Array.isArray(x)?x.map(reverseKeys):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).reverse().map(k=>[k,reverseKeys(x[k])])):x;
const postgrestStamp=x=>x.replace(/Z$/,'+00:00');
let mutateRead=false,wrongStamp=false;
Object.assign(ctx,{agentResearchBusy:ref(false),agentReading:ref(false),croReviewHistoryBusy:ref(false),croDecisionBusy:ref(false),croAuditBusy:ref(false),croCfBusy:ref(false),agentResearchDraft:ref(null),agentResearchStatus:ref(''),croReviewHistory:ref([]),croDecisionKey:ref(''),croDecisionType:ref(''),croDecisionNote:ref(''),agentSection:ref('review'),agentDraftCurrent:{get value(){return true;}},
 loadCroReviewHistory:async()=>{
  const r={...archiveRow,client_generated_at:wrongStamp?new Date(Date.parse(archiveRow.client_generated_at)+1000).toISOString():postgrestStamp(archiveRow.client_generated_at),snapshot:reverseKeys(archiveRow.snapshot)};
  if(mutateRead)r.snapshot.facts.RET_DIETZ=999;
  ctx.croReviewHistory.value=[r];ctx.croGeneratedSnapshot.value=r;
 },croCfSyncAll:async()=>{}});
vm.runInContext(orchestrator+'\nthis.runUnified=runAgentResearch;this.prepareUnifiedDecision=prepareAgentDecision;',ctx);
invalidPlan=false;
await ctx.runUnified();
assert.equal(ctx.agentResearchDraft.value.archived,true);
assert.equal(ctx.agentResearchDraft.value.stamp,postgrestStamp(archiveRow.client_generated_at));
ctx.prepareUnifiedDecision();
assert.equal(ctx.croDecisionKey.value,postgrestStamp(archiveRow.client_generated_at));
assert.equal(ctx.croDecisionType.value,'DEFER');
mutateRead=true;await ctx.runUnified();assert.equal(ctx.agentResearchDraft.value,null);assert.match(ctx.agentResearchStatus.value,/來源已變更/);
mutateRead=false;wrongStamp=true;await ctx.runUnified();assert.equal(ctx.agentResearchDraft.value,null);
assert.doesNotMatch(production,/localStorage\.(getItem|setItem)\('GEMINI_API_KEY'/);
console.log(JSON.stringify({scope:'SYNTHETIC_PAIRED_RANKING_NOT_QUALITY_BENCHMARK',rule_ids:rules,synthetic_alternative:['RET_DIETZ','TAIL_HES','EVT_XI'],overlap:compare,compression,live_calls:0}));
console.log('CRO 1.3.0: default rule mode, mocked AI comparison, provenance, telemetry and stale-input gate passed');
