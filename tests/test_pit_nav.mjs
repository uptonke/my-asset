import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const s=fs.readFileSync('assets/js/app.bundle.js','utf8');
const start=s.indexOf('const navCaptureBusy='),end=s.indexOf('const quantDays',start);
assert.ok(start>=0&&end>start);
const date=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
const verified={date,valuation:{version:'v2',capture_mode:'automated_completed_daily_marks',quote_dates_verified:true}};
let remoteHistory=[],remoteLedger=[],response={code:'CAPTURE_STATUS',run_id:123,status:'ACTIVE',stage:'CAPTURING'},calls=[],timer=null;
const ctx=vm.createContext({ref:value=>({value}),watch:()=>{},isLoggedIn:{value:true},snapshotDate:{value:date},cloudHydrated:{value:true},isDbSyncing:{value:false},croProtectedNav:r=>r?.valuation?.capture_mode==='automated_completed_daily_marks',
 transactions:{value:[]},realHistoryData:{value:[]},acknowledgeVerifiedNav:()=>{},invalidateMcOptReportRead:()=>{},performanceAttribution:{value:{}},croGeneratedSnapshot:{value:{}},nextTick:fn=>fn(),updateCharts:()=>{},
 setTimeout:fn=>{timer=fn;return 1},clearTimeout:()=>{timer=null},
 supabase:{auth:{getSession:async()=>({data:{session:{user:{id:'owner'}}}})},functions:{invoke:async(name,args)=>{calls.push([name,args]);return {data:args.body.action?response:{code:'CAPTURE_REQUEST_ACCEPTED',run_id:123},error:null}}},
 from:()=>({select(){return this},eq(){return this},single:async()=>({data:{history_data:remoteHistory,ledger_data:remoteLedger},error:null})})}});
vm.runInContext(s.slice(start,end)+'\nthis.capture=snapshotToHistory;this.status=navCaptureStatus;this.check=checkNavCapture;this.busy=navCaptureBusy;this.stage=navCaptureStage;',ctx);
ctx.snapshotDate.value='2000-01-01';await ctx.capture();assert.equal(calls.length,0);
ctx.snapshotDate.value=date;ctx.isDbSyncing.value=true;await ctx.capture();assert.equal(calls.length,0);
ctx.isDbSyncing.value=false;
await ctx.capture();assert.equal(calls.length,1);assert.equal(calls[0][0],'nav-capture-v241');assert.equal(calls[0][1].body.date,date);
assert.equal(ctx.busy.value,true);assert.match(ctx.status.value,/尚未寫入/);assert.equal(typeof timer,'function');
await ctx.capture();assert.equal(calls.length,1);
await ctx.check();assert.equal(calls[1][1].body.run_id,123);assert.equal(ctx.stage.value,'CAPTURING');
response={code:'CAPTURE_STATUS',run_id:123,status:'COMPLETED',stage:'CAPTURE_FAILED',conclusion:'failure',reason:'MISSING_SESSION_PRICE'};
await ctx.check();assert.equal(ctx.stage.value,'FAILED');assert.equal(ctx.busy.value,false);assert.match(ctx.status.value,/收盤行情/);
await ctx.capture();assert.equal(ctx.busy.value,true);
remoteHistory=[verified];response={code:'CAPTURE_STATUS',run_id:123,status:'ACTIVE',stage:'CAPTURE_COMPLETE'};
await ctx.check();assert.equal(ctx.stage.value,'RESEARCH');assert.equal(ctx.busy.value,true);assert.equal(ctx.realHistoryData.value[0],verified);
response={...response,status:'COMPLETED',conclusion:'success'};await ctx.check();assert.equal(ctx.stage.value,'COMPLETE');assert.equal(ctx.busy.value,false);
remoteHistory=[verified];ctx.transactions.value=[{date}];ctx.realHistoryData.value=[];
await ctx.check();assert.match(ctx.status.value,/重新整理/);assert.equal(ctx.realHistoryData.value.length,0);assert.equal(ctx.transactions.value.length,1);
assert.ok(!s.includes('function buildNavValuation('));
console.log('User-triggered verified NAV progress and readback checks passed');

const gs=s.indexOf('function resolveTradeCategory('),ge=s.indexOf('function addTransaction()',gs);
assert.ok(gs>=0&&ge>gs);
vm.runInContext(s.slice(gs,ge)+'\nthis.resolve=resolveTradeCategory;',ctx);
const hist=[{type:'Buy',ticker:'TEST',category:'台股'}],hold=[{ticker:'TEST',category:'台股'}];
assert.equal(ctx.resolve('Sell',' test ','美股',hist,hold),'台股');
assert.equal(ctx.resolve('Buy','TEST','台股',hist,hold),'台股');
assert.throws(()=>ctx.resolve('Buy','TEST','美股',hist,hold));
assert.throws(()=>ctx.resolve('Sell','TEST','台股',[...hist,{type:'Sell',ticker:'TEST',category:'美股'}],hold));
assert.equal(ctx.resolve('Buy','NEW','美股',[],[]),'美股');
console.log('Instrument category guard checks passed');


/* OPS 1.0.10: exercise the exact shipped write planner and flush code with a
 * controlled Supabase double. Backend publication is deliberately modeled as
 * a separate writer, not as an atomic browser-side CAS. */
const ws=s.indexOf('let syncTimer = null;'),we=s.indexOf('async function saveData()',ws);
assert.ok(ws>=0&&we>ws);
const initial={ledger_data:[{id:1,qty:1}],history_data:[{date:'2026-12-05'}],stock_meta:{X:{name:'X'}},settings:{exchangeRate:32,sheetUrl:'',fireTargets:{},priceMap:{},liquidityBufferRatio:0,serverOnly:'keep'}};
let cloud=JSON.parse(JSON.stringify(initial)),reads=0,writes=[],invalidations=0,alerts=0,alertMessages=[],loggedCodes=[],scheduled=null,sessionOverride=null,readFail=false,writeFail=false;
const wc=vm.createContext({
 cloudWriteBaseline:null,cloudWriteEpoch:0,cloudWriteInFlight:false,cloudWriteQueued:false,
 cloudHydrated:{value:true},cloudBaselineHadPortfolioData:{value:true},isDbSyncing:{value:false},
 transactions:{value:initial.ledger_data},realHistoryData:{value:initial.history_data},stockMeta:{value:initial.stock_meta},
 exchangeRate:{value:32},sheetUrl:{value:''},fireTargets:{value:{}},priceMap:{value:{}},liquidityBufferRatio:{value:0},
 performanceAttribution:{value:{id:'published'}},invalidateMcOptReportRead:()=>{invalidations++},
 console:{error(...args){loggedCodes.push(args)}},alert:msg=>{alerts++;alertMessages.push(msg)},setTimeout:fn=>{scheduled=fn;return 1},clearTimeout:()=>{scheduled=null},
 supabase:{auth:{getSession:async()=>sessionOverride??({data:{session:{user:{id:'owner'}}}})},from:()=>({
  select(keys){this.keys=keys;return this},eq(){return this},update(patch){this.patch=JSON.parse(JSON.stringify(patch));return this},
  async single(){if(this.patch){if(writeFail)return {data:null,error:{message:'network'}};writes.push(this.patch);cloud={...cloud,...this.patch};return {data:{id:1},error:null}}
    if(readFail)return {data:null,error:{message:'read'}};
    reads++;return {data:Object.fromEntries(this.keys.split(',').map(k=>[k,cloud[k]])),error:null}}
 })}});
vm.runInContext(s.slice(ws,we)+`
this.init=()=>{cloudWriteBaseline=makeCloudWriteBaseline(cloudWriteSnapshot(),this.remote,'owner')};
this.queue=queueCloudWrite;this.flush=flushCloudWrite;this.ack=acknowledgeVerifiedNav;`,wc);
wc.remote=initial;wc.init();
wc.queue();assert.equal(reads,0);assert.equal(writes.length,0);assert.equal(invalidations,0);assert.equal(scheduled,null);
wc.exchangeRate.value=33;wc.queue();assert.equal(invalidations,1);assert.ok(scheduled);await wc.flush();
assert.equal(writes.length,1);assert.deepEqual(Object.keys(writes[0]),['settings']);assert.equal(writes[0].settings.serverOnly,'keep');assert.equal(cloud.settings.exchangeRate,33);
wc.queue();assert.equal(writes.length,1);
// An independently published NAV must not be overwritten by a stale local edit.
cloud.history_data=[...cloud.history_data,{date:'2026-12-12'}];
wc.realHistoryData.value=[{date:'2026-12-06'}];wc.queue();await wc.flush();
assert.equal(writes.length,1);assert.equal(alerts,1);assert.equal(cloud.history_data.length,2);
assert.match(alertMessages.at(-1),/其他視窗|背景作業/);
assert.equal(loggedCodes.at(-1)?.[1],'REMOTE_CHANGED');
// A verified NAV read advances the local and remote baseline without writing.
wc.realHistoryData.value=cloud.history_data;wc.ack(cloud.history_data);wc.queue();
assert.equal(writes.length,1);
// Independent ledger change does not cause an unchanged local ledger to be sent.
cloud.ledger_data=[{id:1,qty:5}];wc.exchangeRate.value=34;wc.queue();await wc.flush();
assert.equal(writes.length,2);assert.deepEqual(Object.keys(writes[1]),['settings']);assert.equal(cloud.ledger_data[0].qty,5);
// Distinct messages for auth expiry, preflight read failure, and unconfirmed write.
wc.exchangeRate.value=35;sessionOverride={data:{session:null},error:null};await wc.flush();
assert.match(alertMessages.at(-1),/登入狀態/);assert.equal(loggedCodes.at(-1)?.[1],'AUTH_OR_RELOAD');
sessionOverride=null;readFail=true;await wc.flush();
assert.match(alertMessages.at(-1),/讀取雲端版本失敗/);assert.equal(loggedCodes.at(-1)?.[1],'READ_OR_RELOAD');
readFail=false;writeFail=true;await wc.flush();
assert.match(alertMessages.at(-1),/寫入未核證/);assert.equal(loggedCodes.at(-1)?.[1],'WRITE_UNCONFIRMED');
writeFail=false;
console.log('OPS 1.0.10 no-op, partial write, remote conflict, error classification and verified NAV regression passed');

// Optimizer reload singleflight + bounded concurrency regression.
const os=s.indexOf('const optimizerDataReloading = ref(false);'),oe=s.indexOf('function approvalBadgeClass(status)',os);
assert.ok(os>=0&&oe>os);
const loaderNames=[
 'loadOptimizerSandboxOutput','loadRiskfolioSandboxOutput','loadOptimizerRobustnessOutput','loadOptimizerStressOutput',
 'loadHumanApprovalLayer','loadActionAuditTrail','loadRegimeAwareOptimizer','loadBlackLittermanSandbox',
 'loadExpectedReturnModel','loadWalkForwardBacktest','loadModelGovernanceDashboard','loadForecastFeatureStore',
 'loadAlphaResearchSandbox','loadRebalanceCandidateRanking','loadAlphaValidationGate','loadManualRebalanceProposal',
 'loadExecutionReadyDraft','loadFormalDraftPassConditions','loadTradingConstraintsSnapshot','loadFormalRebalanceDraftGate',
 'loadManualTradeTicket','loadPaperTradeTracker','loadTradeSizingDiagnostics','loadManualApprovalConsole',
 'loadPaperTradePerformanceEvaluator','loadTradeTicketExplainability','loadNativeTargetThesis','loadDelegatedTargetWeightDraft',
 'loadDailyQuantReference','loadDelegatedDraftMonteCarloCheck','loadHumanConfirmedTradeTicket'
];
let activeLoads=0,maxActiveLoads=0,totalLoads=0,failFirst=false;
const oc=vm.createContext({
 ref:value=>({value}),
 reloadNowText:()=>'2026-12-29 00:00:00',
 nextTick:fn=>fn(),
 resizeAllCharts:()=>{},
 ...Object.fromEntries(loaderNames.map((name,i)=>[name,async()=>{
  activeLoads++;totalLoads++;
  if(activeLoads>maxActiveLoads)maxActiveLoads=activeLoads;
  await new Promise(r=>setTimeout(r,i%3===0?12:4));
  activeLoads--;
  if(failFirst&&i===0)throw Error('SIMULATED_FAILURE');
 }]))
});
vm.runInContext(s.slice(os,oe)+'\nthis.reload=reloadAllOptimizerData;this.reloading=optimizerDataReloading;this.msg=optimizerDataReloadMessage;',oc);
const p1=oc.reload({initial:true});
const p2=oc.reload();
assert.equal(p1,p2,'concurrent reloadAllOptimizerData calls should share one in-flight promise');
await Promise.all([p1,p2]);
assert.equal(totalLoads,loaderNames.length,'singleflight must prevent duplicate loader invocations');
assert.ok(maxActiveLoads<=6&&maxActiveLoads>=2,`expected bounded concurrency <=6, observed ${maxActiveLoads}`);
assert.equal(oc.reloading.value,false);
// Subsequent call after a failed task must still be allowed to run again.
failFirst=true;totalLoads=0;maxActiveLoads=0;
await oc.reload();
assert.equal(totalLoads,loaderNames.length);
assert.equal(oc.reloading.value,false);
failFirst=false;totalLoads=0;
await oc.reload();
assert.equal(totalLoads,loaderNames.length);
console.log('Optimizer reload singleflight and bounded concurrency regression passed');
