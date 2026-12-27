import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {webcrypto,createHash} from 'node:crypto';
import vm from 'node:vm';

const source=readFileSync(new URL('../assets/js/src/app.bundle.source.js',import.meta.url),'utf8');
const runtime=readFileSync(new URL('../assets/js/app.bundle.js',import.meta.url),'utf8');
assert.equal(source,runtime);
const decl=source.slice(source.indexOf('const autoPriceEnabled=ref(false)'),source.indexOf('const stockMeta = ref({});'));
const code=source.slice(source.indexOf('// BEGIN PRICE V105 pure validation'),source.indexOf('const groupedHoldings = computed(() => {'));
assert(decl.includes('autoPriceEpoch'));
assert(code.includes('refreshPriceAuto'));
const ref=value=>({value});
const computed=fn=>({get value(){return fn();}});
let demandCalls=0, calls=0, uid='owner', resolveRpc=null, pending=false, authListener=null;
let signalRpcEntered;
const sheet='https://docs.google.com/spreadsheets/d/synthetic/edit';
const hash=createHash('sha256').update(sheet).digest('hex');
const makePacket=()=>({version:'PRICE_V105',source_sha256:hash,source_time_verified:false,
 fetched_at:new Date(Date.now()-1000).toISOString(),quote_count:2,prices:{'00981A':22,QQQ:500}});
let packet=makePacket();
const mounts=[],unmounts=[];
const sandbox=vm.createContext({
 ref,computed,watch:()=>{},nextTick:()=>{},onMounted:fn=>mounts.push(fn),onUnmounted:fn=>unmounts.push(fn),
 Date,TextEncoder,crypto:webcrypto,console,updateCharts:()=>{},
 document:{visibilityState:'visible',addEventListener:()=>{},removeEventListener:()=>{}},
 setInterval:()=>1,clearInterval:()=>{},
 isLoggedIn:ref(true),cloudHydrated:ref(true),isDbSyncing:ref(false),cloudWriteBaseline:{uid:'owner'},
 exchangeRate:ref(32.5),
 sheetUrl:ref(sheet),holdingsFlat:ref([{ticker:'00981A.TW'},{ticker:'QQQ'}]),priceMap:ref({'00981A.TW':16,QQQ:450}),
 supabase:{auth:{getSession:async()=>({data:{session:uid?{user:{id:uid},access_token:'synthetic.jwt.token'}:null}}),
 onAuthStateChange:fn=>{authListener=fn;return {data:{subscription:{unsubscribe(){}}}};}},
 functions:{invoke:async(name,opts)=>{assert.equal(name,'price-demand-v113');assert.equal(opts.headers.Authorization,'Bearer synthetic.jwt.token');demandCalls++;return {data:{status:'PRICE_DEMAND_CACHED'}};}},
 rpc:async name=>{assert.equal(name,'price_read_v105');calls++;if(pending)return await new Promise(r=>{resolveRpc=r;signalRpcEntered();});return {data:packet};}}
});
const run=code=>vm.runInContext(code,sandbox);
run(decl+code);
assert.equal(run('overviewPriceSource.value'),'股價自動同步關閉 · 設定匯率');
assert.equal(run('autoPriceEnabled.value'),false);
mounts.forEach(fn=>fn());
assert.equal(run('autoPriceEnabled.value'),true); // first hydrated owner session
assert.equal(run('effectivePriceMap.value.QQQ'),450);
assert.equal(run('effectiveExchangeRate.value'),32.5);
assert.equal(calls,0);assert.equal(demandCalls,0);
await run('refreshPriceAuto()');
assert.equal(run('effectivePriceMap.value.QQQ'),500);
assert.equal(run('effectivePriceMap.value["00981A.TW"]'),22);
assert.equal(run('overviewPriceSource.value'),'股價已同步 · 設定匯率');
assert.equal(run('priceMap.value.QQQ'),450);
assert.equal(run('effectiveExchangeRate.value'),32.5); // no USD-TWD in packet falls back to manual FX
assert.equal(calls,1);assert.equal(demandCalls,0); // polling must not invoke provider
await run('refreshPriceAuto()');
assert.equal(calls,1);
run('holdingsFlat.value.push({ticker:"UNKNOWN"})');
assert.equal(run('effectivePriceMap.value.QQQ'),450);
run('holdingsFlat.value.pop()');
run('autoPriceClock.value=autoPriceSnapshot.value.fetched+8100000');
assert.equal(run('effectivePriceMap.value.QQQ'),500);
run('autoPriceClock.value=autoPriceSnapshot.value.fetched+8100001');
assert.equal(run('overviewPriceSource.value'),'股價未同步 · 設定匯率');
assert.equal(run('effectivePriceMap.value.QQQ'),450);
run('autoPriceClock.value=Date.now();autoPriceLastAttempt=0');
sandbox.document.visibilityState='hidden';
await run('refreshPriceAuto()');assert.equal(calls,1);
sandbox.document.visibilityState='visible';
packet={...makePacket(),fetched_at:new Date(Date.now()-7200000).toISOString(),quote_count:3,prices:{'00981A':22,QQQ:500,'USD-TWD':31.85}};
await run('refreshPriceAuto()');assert.equal(calls,2);assert.equal(demandCalls,0);
assert.equal(run('effectivePriceMap.value.QQQ'),500);
assert.equal(run('effectiveExchangeRate.value'),31.85);
assert.equal(run('exchangeRate.value'),32.5); // manual FX remains untouched
assert.equal(run('overviewPriceSource.value'),'股價已同步 · 匯率已同步');
run('holdingsFlat.value.push({ticker:"UNKNOWN"})');
assert.equal(run('effectivePriceMap.value.QQQ'),450); // stock overlay stays fail-closed
assert.equal(run('effectiveExchangeRate.value'),31.85); // FX overlay stays active if snapshot is fresh
assert(run('autoPriceLabel.value').includes('USD/TWD Sheet 同步'));
assert.equal(run('overviewPriceSource.value'),'股價未同步 · 匯率已同步');
run('holdingsFlat.value.pop()');
run('autoPriceClock.value=autoPriceSnapshot.value.fetched+8100001');
assert.equal(run('overviewPriceSource.value'),'股價未同步 · 設定匯率');
assert.equal(run('effectiveExchangeRate.value'),32.5);
run('autoPriceClock.value=Date.now();autoPriceLastAttempt=0');
packet={...makePacket(),quote_count:3,prices:{'00981A':22,QQQ:500,'USD-TWD':0.001}};
await run('refreshPriceAuto()');assert.equal(calls,3);
assert.equal(run('effectivePriceMap.value.QQQ'),500);
assert.equal(run('effectiveExchangeRate.value'),32.5); // below min 0.01 rejected
packet={...makePacket(),quote_count:3,prices:{'00981A':22,QQQ:500,'USD-TWD':31.75}};
run('autoPriceLastAttempt=0');
await run('refreshPriceAuto(true)');assert.equal(calls,4);assert.equal(demandCalls,1);
assert.equal(run('effectiveExchangeRate.value'),31.75);
await run('refreshPriceAuto(true)');assert.equal(calls,4);assert.equal(demandCalls,1);
run('stopPriceAuto();syncPriceAutoContext()');
assert.equal(run('autoPriceEnabled.value'),false); // manual OFF remains off for same session
assert.equal(run('effectivePriceMap.value.QQQ'),450);
assert.equal(run('effectiveExchangeRate.value'),32.5);
run('autoPriceEnabled.value=true;autoPriceLastAttempt=0');
packet={...makePacket(),source_sha256:'b'.repeat(64)};
await run('refreshPriceAuto()');assert.equal(calls,5);
assert.equal(run('effectivePriceMap.value.QQQ'),450);
packet={...makePacket(),fetched_at:new Date(Date.now()-8101000).toISOString()};
run('autoPriceLastAttempt=0');await run('refreshPriceAuto()');
assert.equal(run('autoPriceSnapshot.value'),null);
packet={...makePacket(),prices:{'00981A':22,QQQ:-1}};
run('autoPriceLastAttempt=0');await run('refreshPriceAuto()');
assert.equal(run('autoPriceSnapshot.value'),null);
packet={...makePacket(),quote_count:3,prices:{'00981A':22,QQQ:500,'USD-TWD':31.9}};pending=true;
run('autoPriceLastAttempt=0');
// Wait for the mock RPC entry, not a fixed number of event-loop turns.
// Real Web Crypto digest completion is asynchronous and may be delayed.
const rpcEntered=new Promise(resolve=>{signalRpcEntered=resolve;});
const job=run('refreshPriceAuto()');
let timer;
try {
    await Promise.race([
        rpcEntered,
        job.then(()=>{throw Error('PRICE RPC completed before pending entry');}),
        new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('PRICE RPC entry timeout')),5000);})
    ]);
} finally {clearTimeout(timer);}
assert(resolveRpc);
const before=calls, beforeDemand=demandCalls;await run('refreshPriceAuto()');assert.equal(calls,before);assert.equal(demandCalls,beforeDemand);
authListener('SIGNED_OUT',null);uid=null;
resolveRpc({data:packet});await job;
assert.equal(run('autoPriceEnabled.value'),false);
assert.equal(run('autoPriceSnapshot.value'),null);
assert.equal(run('effectivePriceMap.value.QQQ'),450);
assert.equal(run('effectiveExchangeRate.value'),32.5);
pending=false;uid='other';
run('autoPriceEnabled.value=true;autoPriceLastAttempt=0');
await run('refreshPriceAuto()');assert.equal(calls,before);assert.equal(demandCalls,beforeDemand);
assert.equal(run('effectivePriceMap.value.QQQ'),450);
assert.equal(run('effectiveExchangeRate.value'),32.5);
unmounts.forEach(fn=>fn());
assert(source.includes('const rawPrice = effectivePriceMap.value[h.ticker]'));
assert(source.includes('isUSD ? effectiveExchangeRate.value : 1'));
assert(source.includes('priceMap:effectivePriceMap.value,cash:cashBalance.value,fx:effectiveExchangeRate.value'));
assert(source.includes('const fx = Number(effectiveExchangeRate.value || 0);'));
assert(source.includes("fx_to_twd: nativeCurrency === 'USD' ? portfolioAiFinite(effectiveExchangeRate.value)"));
assert(source.includes('usd_twd: portfolioAiFinite(effectiveExchangeRate.value)'));
assert(source.includes('USD/TWD：${fmt(effectiveExchangeRate.value, 2)}'));
assert(source.includes('settings:{exchangeRate:exchangeRate.value,sheetUrl:sheetUrl.value'));
assert(source.includes('priceMap:priceMap.value,liquidityBufferRatio:liquidityBufferRatio.value'));
assert(source.includes('if(stock.manualPrice) { stopPriceAuto(); priceMap.value'));
assert(source.includes("if (t === AUTO_FX_TICKER)"));
assert(source.includes('exchangeRate.value = p;'));
const migration=readFileSync(new URL('../sql/price_background_read_v120.sql',import.meta.url),'utf8');
assert(migration.includes("interval '135 minutes'"));
assert(migration.includes('owner_uid=(select auth.uid())'));
assert(migration.includes('fetched_at<=statement_timestamp()'));
assert(migration.includes('price_snapshot_v100.source_sha256=encode(sha256'));
assert(!/security definer|grant\s|cron\.alter_job/i.test(migration));
console.log('PRICE_V120_OVERLAY_REGRESSION_PASS');
