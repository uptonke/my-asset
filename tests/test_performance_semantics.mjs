import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const source = fs.readFileSync('assets/js/src/app.bundle.source.js', 'utf8');
assert.equal(source, fs.readFileSync('assets/js/app.bundle.js', 'utf8'));
const start = source.indexOf('function modifiedDietzPeriod(');
const end = source.indexOf('const enrichedHistory', start);
assert.ok(start >= 0 && end > start);
const transactions = {value: [
    {type: 'Deposit', date: '2026-01-03', totalCashFlow: 100},
    {type: 'Withdraw', date: '2026-01-05', totalCashFlow: -20},
    {type: 'Deposit', date: '2026-01-01', totalCashFlow: 500},
    {type: 'Buy', date: '2026-01-03', totalCashFlow: -50},
    {type: 'Deposit', date: '2026-01-06', totalCashFlow: 500},
]};
const ctx = vm.createContext({transactions});
vm.runInContext(source.slice(start, end), ctx);
const t0 = Date.parse('2026-01-01'), t1 = Date.parse('2026-01-05');
const result = ctx.modifiedDietzPeriod(1000, 1185, t0, t1);
assert.equal(result.totalFlow, 80);
assert.equal(result.weightedFlow, 50);
assert.equal(result.denominator, 1050);
assert.equal(result.flowCount, 2);
assert.ok(Math.abs(result.periodReturn - 0.1) < 1e-12);
assert.equal(ctx.modifiedDietzPeriod(0, 1185, t0, t1), null);
assert.equal(ctx.modifiedDietzPeriod(1000, 1185, t1, t0), null);
assert.match(source, /strict_twr_available:\s*false/);
assert.match(source, /modified_dietz_return_annualized/);
console.log('Frontend performance semantics regression checks passed');

const sourceStart=source.indexOf('function currentReturnInputs(');
const sourceEnd=source.indexOf('const alphaRegressionStats',sourceStart);
assert.ok(sourceStart>=0 && sourceEnd>sourceStart);
vm.runInContext(source.slice(sourceStart,sourceEnd),ctx);
const history=[{date:'2026-04-11',assets:1000},{date:'2026-11-28',assets:1100}];
const ledger=[{date:'2026-05-01',type:'Deposit',totalCashFlow:100}];
const cache={schema_version:3,status:'available',source_inputs:ctx.currentReturnInputs(history,ledger)};
assert.equal(ctx.compatibleAlphaCache(cache,history,ledger),true);
assert.equal(ctx.compatibleAlphaCache({...cache,schema_version:2},history,ledger),false);
assert.equal(ctx.compatibleAlphaCache({...cache,status:'stale_cache'},history,ledger),false);
assert.equal(ctx.compatibleAlphaCache(cache,[{...history[0],assets:999},history[1]],ledger),false);
assert.equal(ctx.compatibleAlphaCache(cache,history,[{...ledger[0],totalCashFlow:101}]),false);
assert.equal(ctx.compatibleAlphaCache(cache,history.slice(1),ledger),false);
assert.equal(ctx.fullRolling12m({date:'2026-11-28',n:52,window_days:365,portfolio_12m_pct:1,opportunity_cost_12m_pct:2,excess_12m_pct:-1},history),false);
const xStart=source.indexOf('function validatedXirr(');
const xEnd=source.indexOf('watch([enrichedHistory',xStart);
assert.ok(xStart>=0 && xEnd>xStart);
vm.runInContext(source.slice(xStart,xEnd),ctx);
let x=ctx.validatedXirr([{date:'2023-01-01',assets:100},{date:'2024-01-01',assets:110}],[]);
assert.equal(x.status,'UNIQUE_ROOT_ON_RECORDED_CASHFLOWS');
assert.ok(Math.abs(x.rate-.1)<1e-10);
assert.ok(Math.abs(x.residual)<=.02);
x=ctx.validatedXirr([{date:'2023-01-01',assets:100},{date:'2024-12-31',assets:100}],[
    {date:'2024-01-01',type:'Withdraw',totalCashFlow:-230},
    {date:'2024-12-31',type:'Deposit',totalCashFlow:232}]);
assert.equal(x.status,'AMBIGUOUS_SIGN_PATTERN');
assert.equal(x.rate,null);
console.log('Performance source integrity and XIRR checks passed');

const orderStart = source.indexOf('function orderedPerformanceWindows(');
const orderEnd = source.indexOf('const performanceRollingWindows', orderStart);
assert.ok(orderStart >= 0 && orderEnd > orderStart);
vm.runInContext(source.slice(orderStart, orderEnd), ctx);
const ordered = input => Array.from(ctx.orderedPerformanceWindows(input));
assert.deepEqual(ordered({ '1M': {}, '1W': {}, '3M': {}, SI: {} }), ['1W', '1M', '3M', 'SI']);
assert.deepEqual(ordered({ SI: {}, '12M': {}, YTD: {}, '6M': {}, '3M': {}, '1M': {}, '1W': {} }), ['1W', '1M', '3M', '6M', 'YTD', '12M', 'SI']);
assert.deepEqual(ordered({ '3M': {}, '1M': {} }), ['1M', '3M']);
assert.deepEqual(ordered({ SI: {}, OTHER: {}, '1W': {} }), ['1W', 'OTHER', 'SI']);
assert.deepEqual(ordered(null), []);
for (const name of ['Attribution', 'Factor', 'Rolling']) {
    assert.ok(source.includes('const performance' + name + 'Windows = computed(() => orderedPerformanceWindows('));
}
console.log('Performance period selector order checks passed');

const policyStart=source.indexOf('function policyBuildPayload(');
const policyEnd=source.indexOf('const policyTotal',policyStart);
assert.ok(policyStart>=0 && policyEnd>policyStart);
vm.runInContext(source.slice(policyStart,policyEnd),ctx);
const validDraft={kind:'allocation',effective:'2027-01-01',
  weights:{global_equity:'60',taiwan_equity:'20',cash:'10',gold:'5',crypto:'5'},
  bands:{global_equity:{min:'50',max:'70'},taiwan_equity:{min:'10',max:'30'},cash:{min:'5',max:'20'},gold:{min:'0',max:'10'},crypto:{min:'0',max:'10'}},
  limits:{max_crypto_risk_share_pct:'25',max_usd_weight_pct:'',max_single_holding_pct:'0'}};
const build=d=>JSON.parse(JSON.stringify(ctx.policyBuildPayload(d,'2026-12-02','2026-12-03')));
const approval=build(validDraft);
assert.equal(approval.p_weights.global_equity,.6);
assert.equal(approval.p_bands.cash.min,.05);
assert.deepEqual(approval.p_limits,{max_crypto_risk_share_pct:25,max_single_holding_pct:0});
assert.deepEqual(build({...validDraft,kind:'benchmark'}).p_bands,{});
assert.deepEqual(build({...validDraft,kind:'benchmark'}).p_limits,{});
for(const invalid of [
  {...validDraft,effective:'2026-12-02'},
  {...validDraft,effective:'2026-12-03'},
  {...validDraft,effective:'2027-02-30'},
  {...validDraft,weights:{...validDraft.weights,cash:''}},
  {...validDraft,weights:{...validDraft.weights,cash:'11'}},
  {...validDraft,bands:{...validDraft.bands,cash:{min:'15',max:'20'}}},
  {...validDraft,limits:{max_usd_weight_pct:'101'}}
])assert.throws(()=>build(invalid));
assert.match(source,/supabase\.rpc\('approve_policy_v47',\{\.\.\.preview,p_confirm:true\}\)/);
assert.match(source,/p_expected_policy:policyConsole\.value\.policy\?\?null/);
console.log('Policy draft validation checks passed');

const dateStart=source.indexOf('function policyDateBounds(');
const dateEnd=source.indexOf('const policyMinDate',dateStart);
vm.runInContext(source.slice(dateStart,dateEnd),ctx);
const bounds=(a,b)=>JSON.parse(JSON.stringify(ctx.policyDateBounds(a,b)));
assert.deepEqual(bounds('2026-12-02'),{min:'2026-12-03',suggested:'2026-12-05'});
assert.deepEqual(bounds('2026-12-02','2026-12-05'),{min:'2026-12-06',suggested:'2026-12-12'});
const statusStart=source.indexOf('function policyDisplayStatus(');
const statusEnd=source.indexOf('function policyNewDraft(',statusStart);
vm.runInContext(source.slice(statusStart,statusEnd),ctx);
assert.match(ctx.policyDisplayStatus({pending_versions:['p']}),/待報告 NAV/);
assert.equal(ctx.policyDisplayStatus({active_policy:{version_id:'p'}}),'p');
assert.equal(ctx.policyDisplayStatus({status:'INVALID_POLICY'}),'政策狀態需核對');
console.log('Policy date/status checks passed');

const settingsStart=source.indexOf('// BEGIN terminal settings commit helpers');
const settingsEnd=source.indexOf('// END terminal settings commit helpers');
assert.ok(settingsStart>=0 && settingsEnd>settingsStart);
let saves=0, buffers=0, alerts=0, stops=0;
const exchangeRateRef={value:32.5}, autoFxRef={value:null};
const settingsCtx=vm.createContext({exchangeRate:exchangeRateRef,effectiveExchangeRate:{get value(){return autoFxRef.value??exchangeRateRef.value;}},autoFxOverlay:autoFxRef,stopPriceAuto:()=>{stops++;autoFxRef.value=null;},liquidityBufferRatio:{value:5},sheetUrl:{value:''},saveData:async()=>{saves++},applyLiquidityBuffer:async n=>{buffers++;settingsCtx.liquidityBufferRatio.value=n},alert:()=>{alerts++}});
vm.runInContext(source.slice(settingsStart,settingsEnd),settingsCtx);
const settingsSheet='https://docs.google.com/spreadsheets/d/abc_123/edit#gid=0';
for(const [key,raw,expected] of [['exchangeRate','32.8',32.8],['exchangeRate','0',null],['exchangeRate','',null],['liquidityBufferRatio','0',0],['liquidityBufferRatio','80',80],['liquidityBufferRatio','81',null],['liquidityBufferRatio','1.5',null],['sheetUrl',settingsSheet,settingsSheet],['sheetUrl','', ''],['sheetUrl','https://example.com/spreadsheets/d/abc',null]]) assert.equal(settingsCtx.parseTerminalSetting(key,raw),expected);
await settingsCtx.commitTerminalSetting('exchangeRate',{value:'33'});
assert.equal(settingsCtx.exchangeRate.value,33);assert.equal(saves,1);assert.equal(stops,0);
const invalid={value:'-1'};await settingsCtx.commitTerminalSetting('exchangeRate',invalid);
assert.equal(invalid.value,'33');assert.equal(saves,1);assert.equal(alerts,1);
settingsCtx.autoFxOverlay.value=31.85;
const invalidOverlay={value:'-1'};await settingsCtx.commitTerminalSetting('exchangeRate',invalidOverlay);
assert.equal(invalidOverlay.value,'31.85');assert.equal(stops,0);assert.equal(alerts,2);
await settingsCtx.commitTerminalSetting('exchangeRate',{value:'33'});
assert.equal(stops,1);assert.equal(settingsCtx.autoFxOverlay.value,null);assert.equal(settingsCtx.exchangeRate.value,33);assert.equal(saves,2);
await settingsCtx.commitTerminalSetting('sheetUrl',{value:settingsSheet});
await settingsCtx.commitTerminalSetting('sheetUrl',{value:''});
assert.equal(settingsCtx.sheetUrl.value,'');assert.equal(saves,4);
await settingsCtx.commitTerminalSetting('liquidityBufferRatio',{value:'0'});
assert.equal(settingsCtx.liquidityBufferRatio.value,0);assert.equal(buffers,1);
const settingsHtml=fs.readFileSync('index.html','utf8');
const settingsStrip=settingsHtml.match(/<section class="terminal-settings-strip"[\s\S]*?<\/section>/)?.[0];
assert.ok(settingsStrip);
for(const [id,key] of [['terminal-fx','exchangeRate'],['terminal-buffer','liquidityBufferRatio'],['terminal-sheet','sheetUrl']]) {
    assert.ok(settingsStrip.includes('id="'+id+'"'));
    assert.ok(settingsStrip.includes("commitTerminalSetting('"+key+"', $event.target)"));
}
assert.ok(settingsStrip.includes(':value="effectiveExchangeRate"'));
assert.ok(!settingsHtml.includes('<details class="terminal-settings">'));
console.log('Terminal settings regression checks passed');
