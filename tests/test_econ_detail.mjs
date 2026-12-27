import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const src=readFileSync('assets/js/src/app.bundle.source.js','utf8');
const helpers=src.slice(src.indexOf('class CroError'),src.indexOf('function croParseResponse'));
const detail=src.slice(src.indexOf('const econDetail ='),src.indexOf('// Independent private compact ECON'));
const report={storage:'SPLIT_V1',report_id:'a',version:'v',status:'RESEARCH_ONLY',research_only:true,execution_permission:false};
const session={data:{session:{user:{id:'user'}}}};
const setup=new Function('supabase','setTimeout','clearTimeout','performanceAttribution',`
const ref=value=>({value}), computed=get=>({get value(){return get()}});
const isLoggedIn=ref(true),cloudWriteBaseline={uid:'user'};
let reset;
const watch=(_,fn)=>{reset=()=>fn([null,false],[null,true])};
${helpers}
${detail}
return {load:loadEconometricsDetail,busy:econDetailBusy,error:econDetailError,detail:econDetail,reset};
`);
let timer,signal,calls=0;
const rpc=()=>({abortSignal(s){signal=s;calls++;return new Promise(()=>{})}});
const client={auth:{getSession:async()=>session},rpc};
const state=setup(client,fn=>{timer=fn},()=>{},{value:{financial_econometrics:report}});
const pending=state.load();
await new Promise(resolve=>setImmediate(resolve));
await state.load();
assert.equal(calls,1);
timer();
await pending;
assert.equal(signal.aborted,true);
assert.match(state.error.value,/TIMEOUT/);
assert.equal(state.busy.value,false);
client.rpc=()=>({abortSignal:async()=>({status:504,error:{message:'private',code:'57014'}})});
await state.load();
assert.match(state.error.value,/504/);
assert.match(state.error.value,/57014/);
assert.doesNotMatch(state.error.value,/private/);
client.rpc=()=>({abortSignal:async()=>({data:report,status:200})});
await state.load();
assert.equal(state.detail.value.reportId,'a');
assert.equal(state.error.value,'');
state.reset();
client.rpc=rpc;
const stale=state.load();
await new Promise(resolve=>setImmediate(resolve));
state.reset();
await stale;
assert.equal(signal.aborted,true);
assert.equal(state.detail.value,null);
assert.equal(state.error.value,'');

const lab = new Function('econDisplayReport', 'ref', 'computed',
    src.slice(src.indexOf('const labTab ='),src.indexOf('// End private estimator workspace'))+
    'return {labTab,labShock,labView};');
const matrix = value => [[0,0],[value,0]];
const orthogonal = [0.02,-0.01,0].map(matrix);
const intervals = {orthogonal:{low:[0.01,-0.03,-0.01].map(matrix),high:[0.04,0.01,0.01].map(matrix)}};
const workspace = {...report,version:1,end:'2026-01-01',status:'OK',irf:{status:'OK',valid:1000,orthogonal,intervals}};
const view = lab({value:{...report,panel:{timestamps:[workspace.end]},estimator_workspace:workspace}},
    value=>({value}),get=>({get value(){return get()}}));
view.labTab.value=2;
assert.equal(view.labView.value.chart.band.split(' ').length,6);
assert.match(view.labView.value.chart.summary,/第 0 週.*2.000%.*不含零/);
view.labShock.value=1;
assert.match(view.labView.value.chart.summary,/均包含零/);
view.labShock.value=0;
workspace.irf.intervals=null;
workspace.irf.valid=949;
assert.equal(view.labView.value.chart.band,'');
assert.match(view.labView.value.chart.summary,/未提供/);
workspace.irf.orthogonal[1][1][0]=null;
assert.equal(view.labView.value.chart,null);
