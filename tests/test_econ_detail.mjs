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
