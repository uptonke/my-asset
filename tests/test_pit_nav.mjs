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
