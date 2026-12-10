import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const src=fs.readFileSync('assets/js/src/app.bundle.source.js','utf8');
const bundle=fs.readFileSync('assets/js/app.bundle.js','utf8');
const html=fs.readFileSync('index.html','utf8');
assert.equal(src,bundle,'canonical source must match runtime');
const start=src.indexOf('// AGENT 1.8.6: read-only projection');
const end=src.indexOf('const croTradeLabel=',start);
assert.ok(start>=0&&end>start);
const context=vm.createContext({
 shadowData:{value:null},agentSection:{value:'review'},isLoggedIn:{value:true},
 ref:v=>({value:v}),computed:f=>({get value(){return f()}}),
 watch:()=>{},loadShadowResearch:async()=>{},loadCroTradeRisk:async()=>{}
});
const api=vm.runInContext(src.slice(start,end)+'\n({autonomousLatest,autonomousMaturity,autonomousNextSlot,refreshAutonomousResearch,autonomousWindow,autonomousMaturityRows,autonomousAsOf,autonomousTelemetry,autonomousHealth})',context);
const plain=x=>JSON.parse(JSON.stringify(x));
assert.equal(api.autonomousLatest.value,null);
assert.deepEqual(plain(api.autonomousMaturity.value),[4,13].map(h=>({h,archived:null,unavailable:null,other:null})));
context.shadowData.value={runs:[],outcomes:[]};
assert.deepEqual(plain(api.autonomousMaturity.value),[4,13].map(h=>({h,archived:0,unavailable:0,other:0})));
context.shadowData.value={runs:[{nav_date:'2026-12-12',status:'PASS'}],outcomes:[
 {horizon_weeks:4,result:{status:'ARCHIVED_PROXY_RESEARCH_ONLY'}},
 {horizon_weeks:4,result:{status:'UNAVAILABLE'}},
 {horizon_weeks:13,result:{status:'UNKNOWN'}}
]};
assert.equal(api.autonomousLatest.value.nav_date,'2026-12-12');
assert.deepEqual(plain(api.autonomousMaturity.value),[{h:4,archived:1,unavailable:1,other:0},{h:13,archived:0,unavailable:0,other:1}]);
const next=(iso,weekday,hour,minute)=>api.autonomousNextSlot(Date.parse(iso),weekday,hour,minute);
assert.equal(next('2026-12-09T15:14:59Z',null,23,15),'2026-12-09T15:15:00.000Z');
assert.equal(next('2026-12-09T15:15:00Z',null,23,15),'2026-12-10T15:15:00.000Z');
assert.equal(next('2026-12-09T15:45:00Z',6,10,15),'2026-12-12T02:15:00.000Z');
assert.equal(next('2026-12-12T02:15:00Z',6,10,15),'2026-12-19T02:15:00.000Z');
assert.deepEqual(plain(api.autonomousWindow('2026-12-12T03:00:00Z',4)),{anchor:'2026-12-19',end:'2027-01-16',eligible:'2027-01-24'});
assert.deepEqual(plain(api.autonomousWindow('2026-12-11T15:59:59Z',13)),{anchor:'2026-12-12',end:'2027-03-13',eligible:'2027-03-21'});
assert.equal(api.autonomousWindow('2026-12-12',4),null);
api.autonomousAsOf.value=Date.parse('2026-12-20T00:00:00Z');
context.shadowData.value={runs:[{run_id:'r1',nav_date:'2026-12-12',status:'PASS'}],scenarios:[{run_id:'r1',registered_at:'2026-12-12T03:00:00Z'}],outcomes:[]};
assert.equal(api.autonomousMaturityRows.value[0].state,'等待成熟窗口');
api.autonomousAsOf.value=Date.parse('2027-01-24T00:00:00Z');
assert.equal(api.autonomousMaturityRows.value[0].state,'已達日期門檻，待核證封存');
context.shadowData.value.outcomes=[{run_id:'r1',horizon_weeks:4,result:{status:'UNAVAILABLE'}}];
assert.equal(api.autonomousMaturityRows.value[0].state,'不可用');
api.autonomousTelemetry.value={live:{finished_at:'2026-12-12T03:00:00Z',health:{}},dry:{finished_at:'2026-12-10T03:00:00Z',health:{nav_date:'2026-12-05',coverage:{XRAY:'UNAVAILABLE'}}}};
assert.equal(api.autonomousHealth.value.health.nav_date,'2026-12-05');
let reads=0;
context.loadShadowResearch=async()=>{reads++};
context.loadCroTradeRisk=async()=>{reads++};
await api.refreshAutonomousResearch();
assert.equal(reads,2);
context.isLoggedIn.value=false;
await api.refreshAutonomousResearch();
assert.equal(reads,2);
assert.ok(html.includes('id="agent-autonomous"'));
assert.ok(html.includes('執行遙測｜最近保存回執'));
assert.ok(html.includes('尚無已保存的來源覆蓋結果'));
assert.equal((html.match(/讀取 AI Shadow Research/g)||[]).length,1);
console.log('AGENT autonomous dashboard: unknown vs empty, stored maturity, Taipei schedule and read-only refresh passed');
