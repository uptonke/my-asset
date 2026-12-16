import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source=fs.readFileSync(new URL('../assets/js/src/app.bundle.source.js',import.meta.url),'utf8');
const start=source.indexOf('// V102: operational admission remains disabled'),end=source.indexOf('const mcOptBrowserAudit=ref',start);
assert.ok(start>=0&&end>start);
const block=source.slice(start,end);
const proof={request_id:'12345678-1234-1234-1234-123456789abc',run_id:123,attempt:1,head_sha:'a'.repeat(40),report_id:'12345678-1234-1234-1234-123456789abd',source_fingerprint:'b'.repeat(64),detail_sha256:'c'.repeat(64)};
const completed=(p=proof)=>({state:'COMPLETED',outcome:'success',request_id:p.request_id,run_id:p.run_id,attempt:p.attempt,publication_proof:p});
const parent=p=>({version:'v1.0',commit_sha:p.head_sha,report_id:p.report_id,perf_publication_v103:{request_id:p.request_id,run_id:p.run_id,attempt:p.attempt,head_sha:p.head_sha},production_diagnostics:{source_fingerprint:p.source_fingerprint},financial_econometrics:{report_id:p.report_id,detail_sha256:p.detail_sha256,storage:'SPLIT_V1',detail_format:'CHUNKED_JSON_V1',research_only:true,execution_permission:false}});
function fixture(allow=false){
 const ref=value=>({value}),logged=ref(true),hydrated=ref(true),sync=ref(false),timers=new Map(),watchers=new Map();
 let n=0,clock=100000,authCb,unmount,uid='owner',release=null,releaseInvoke=null,readResult={read:true,present:true,exact:true},reads=0,requests=[];
 const f={dirty:false,holdAuth:false,holdInvoke:false,reply:{state:'RUNNING',run_id:123,attempt:1},logged,hydrated,sync,timers,requests};
 const ctx=vm.createContext({ref,isLoggedIn:logged,cloudHydrated:hydrated,isDbSyncing:sync,cloudWriteBaseline:{uid:'owner'},cloudWriteQueued:false,cloudWriteInFlight:false,performanceAttribution:ref(null),mcOptReportReadStatus:ref('已讀取私人報告'),
 cloudWriteSnapshot:()=>({}),cloudWritePlan:()=>f.dirty?{ledger_data:[]}:Object.create(null),
 refreshMcOptReport:async expected=>{reads++;if(readResult?.read&&expected)ctx.performanceAttribution.value=parent(expected);return readResult;},invalidateMcOptReportRead:()=>{},
 Date:{now:()=>clock},setTimeout:fn=>{timers.set(++n,fn);return n;},clearTimeout:id=>timers.delete(id),
 watch:(target,fn)=>watchers.set(target,fn),onMounted:fn=>fn(),onUnmounted:fn=>{unmount=fn;},
 supabase:{auth:{getSession:()=>f.holdAuth?new Promise(resolve=>{release=resolve;}):Promise.resolve({data:{session:{user:{id:uid},access_token:'fixture'}}}),onAuthStateChange:cb=>{authCb=cb;return {data:{subscription:{unsubscribe(){}}}};}},
 functions:{invoke:async(_name,opts)=>{requests.push(opts.body.action);if(f.holdInvoke)return new Promise(resolve=>{releaseInvoke=resolve;});return {data:f.reply};}}}
 });
 const api=vm.runInContext((allow?block.replace('const perfDispatchAuthorized=false','const perfDispatchAuthorized=true'):block)+'\n({perfReportRequest,perfReportRead,perfControlStatus,perfControlActive,resetPerfControl})',ctx);
 f.api=api;f.reads=()=>reads;f.setRead=v=>{readResult=v;};
 f.releaseAuth=()=>{f.holdAuth=false;release({data:{session:{user:{id:uid},access_token:'fixture'}}});};
 f.releaseInvoke=()=>{f.holdInvoke=false;releaseInvoke({data:f.reply});};
 f.auth=(event,newUid)=>{uid=newUid;authCb(event,newUid?{user:{id:newUid}}:null);};
 f.hydrate=ready=>{hydrated.value=ready;watchers.get(hydrated)(ready);};
 f.tick=async()=>{const [key,fn]=timers.entries().next().value||[];assert.ok(fn,'expected retry timer');timers.delete(key);fn();for(let i=0;i<25;i++)await Promise.resolve();};
 f.advance=ms=>{clock+=ms;};f.unmount=()=>unmount();return f;
}
let f=fixture();
await f.api.perfReportRequest('start');assert.equal(f.requests.length,0);assert.match(f.api.perfControlStatus.value,/未授權/);
// Status is read-only even while cloud writes are in progress.
await f.api.perfReportRequest('status');assert.deepEqual(f.requests,['status']);f.sync.value=true;
await f.tick();assert.deepEqual(f.requests,['status','status']);assert.equal(f.timers.size,1);
f.reply=completed();
await f.tick();assert.equal(f.reads(),0);assert.match(f.api.perfControlStatus.value,/待讀取/);assert.equal(f.timers.size,1);
f.sync.value=false;f.setRead(undefined);await f.tick();assert.equal(f.reads(),1);assert.equal(f.timers.size,1);
f.setRead({read:true,present:true,exact:true});await f.tick();assert.equal(f.reads(),2);assert.equal(f.timers.size,0);
f.reply=completed({...proof,attempt:2});await f.api.perfReportRequest('status');assert.equal(f.reads(),3);
f.reply={state:'RUNNING',run_id:123,attempt:3};await f.api.perfReportRequest('status');
f.advance(51*60000);const count=f.requests.length;await f.tick();assert.equal(f.requests.length,count);assert.match(f.api.perfControlStatus.value,/自動查詢已停止/);
// Delayed response cannot rehydrate status after a session revocation.
f=fixture();f.holdInvoke=true;const pending=f.api.perfReportRequest('status');for(let i=0;i<8;i++)await Promise.resolve();
assert.equal(f.requests.length,1);f.auth('SIGNED_OUT',null);f.releaseInvoke();await pending;
assert.equal(f.timers.size,0);assert.equal(f.api.perfControlActive.value,false);assert.equal(f.reads(),0);
f=fixture();await f.api.perfReportRequest('status');f.auth('SIGNED_IN','other');assert.equal(f.timers.size,0);assert.equal(f.api.perfControlActive.value,false);
f=fixture();await f.api.perfReportRequest('status');f.hydrate(false);assert.equal(f.timers.size,0);
// Mutation only inside isolated fixture: exercise future start logic after release gate.
f=fixture(true);f.holdAuth=true;const p=f.api.perfReportRequest('start');f.dirty=true;f.releaseAuth();await p;assert.equal(f.requests.length,0);assert.match(f.api.perfControlStatus.value,/未送出/);
// Exact proof is mandatory; missing/mismatched identity cannot mark readback complete.
f=fixture();f.reply={state:'COMPLETED',run_id:123,attempt:1,outcome:'success'};
await f.api.perfReportRequest('status');assert.equal(f.reads(),0);assert.match(f.api.perfControlStatus.value,/缺少有效發布憑證/);
f.reply=completed();f.reply.publication_proof={...proof,attempt:2};
await f.api.perfReportRequest('status');assert.equal(f.reads(),0);
f.reply=completed();f.setRead({read:true,present:true,exact:false});
await f.api.perfReportRequest('status');assert.equal(f.reads(),1);assert.match(f.api.perfControlStatus.value,/尚未確認/);
f.setRead({read:true,present:true,exact:true});await f.api.perfReportRequest('status');
assert.match(f.api.perfControlStatus.value,/已核對本次發布報告摘要身分/);
console.log('PERF_V102_LIFECYCLE_SYNTHETIC_PASS');
console.log('PERF_V110_BROWSER_PROOF_LIFECYCLE_PASS');

// Exercise the actual canonical readback function rather than the lifecycle mock.
const readStart=source.indexOf('const performanceAttribution = ref(null);');
assert.ok(readStart>=0&&readStart<start);
function readerFixture(initial=parent(proof)){
 const ref=value=>({value});let row=initial,hold=false,resolveRead,reads=0,uid='owner';
 const f={dirty:false};
 const ctx=vm.createContext({ref,isLoggedIn:ref(true),cloudHydrated:ref(true),isDbSyncing:ref(false),cloudWriteBaseline:{uid:'owner'},cloudWriteQueued:false,cloudWriteInFlight:false,
 cloudWriteSnapshot:()=>({}),cloudWritePlan:()=>f.dirty?{ledger_data:[]}:Object.create(null),
 watch:()=>{},supabase:{auth:{getSession:async()=>({data:{session:{user:{id:uid}}}})},
 from:table=>{assert.equal(table,'portfolio_db');return {select:field=>{assert.equal(field,'performance_attribution');return {eq:(k,v)=>{assert.equal(k,'id');assert.equal(v,1);return {single:()=>{reads++;const result={data:{performance_attribution:row}};return hold?new Promise(resolve=>{resolveRead=()=>resolve(result);}):Promise.resolve(result);}};}};}};}}});
 const api=vm.runInContext(source.slice(readStart,end)+'\n({refreshMcOptReport,perfReadbackMatches,performanceAttribution,invalidateMcOptReportRead})',ctx);
 return Object.assign(f,{api,setRow:v=>{row=v;},hold:()=>{hold=true;},release:()=>{hold=false;resolveRead();},revoke:()=>{uid='other';api.invalidateMcOptReportRead();},reads:()=>reads});
}
let rf=readerFixture();
assert.equal((await rf.api.refreshMcOptReport(proof)).exact,true);
for(const mutate of [
 p=>p.report_id='wrong',p=>p.perf_publication_v103.attempt=2,p=>p.commit_sha='d'.repeat(40),
 p=>p.production_diagnostics.source_fingerprint='d'.repeat(64),p=>p.financial_econometrics.detail_sha256='d'.repeat(64),
 p=>p.financial_econometrics.report_id='wrong',p=>p.financial_econometrics.execution_permission=true]){
 const p=parent(proof);mutate(p);rf=readerFixture(p);const result=await rf.api.refreshMcOptReport(proof);
 assert.equal(result?.exact,false);assert.equal(rf.api.performanceAttribution.value,null);
}
rf=readerFixture(null);assert.equal((await rf.api.refreshMcOptReport(proof)).read,false);
rf=readerFixture();rf.dirty=true;assert.equal((await rf.api.refreshMcOptReport(proof)).read,false);
rf=readerFixture();rf.hold();const ordinary=rf.api.refreshMcOptReport();for(let i=0;i<8;i++)await Promise.resolve();
assert.equal(rf.reads(),1);assert.equal(await rf.api.refreshMcOptReport(proof),undefined);rf.release();await ordinary;
assert.equal((await rf.api.refreshMcOptReport(proof)).exact,true);assert.equal(rf.reads(),2);
rf=readerFixture();rf.hold();const stale=rf.api.refreshMcOptReport(proof);for(let i=0;i<8;i++)await Promise.resolve();
rf.revoke();rf.release();assert.equal(await stale,undefined);assert.equal(rf.api.performanceAttribution.value,null);
console.log('PERF_V110_CANONICAL_READBACK_PASS');
