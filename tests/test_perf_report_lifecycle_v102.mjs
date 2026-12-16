import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source=fs.readFileSync(new URL('../assets/js/src/app.bundle.source.js',import.meta.url),'utf8');
const start=source.indexOf('// V102: operational admission remains disabled'),end=source.indexOf('const mcOptBrowserAudit=ref',start);
assert.ok(start>=0&&end>start);
const block=source.slice(start,end);
function fixture(allow=false){
 const ref=value=>({value}),logged=ref(true),hydrated=ref(true),sync=ref(false),timers=new Map(),watchers=new Map();
 let n=0,clock=100000,authCb,unmount,uid='owner',release=null,releaseInvoke=null,readResult={read:true,present:true},reads=0,requests=[];
 const f={dirty:false,holdAuth:false,holdInvoke:false,reply:{state:'RUNNING',run_id:123,attempt:1},logged,hydrated,sync,timers,requests};
 const ctx=vm.createContext({ref,isLoggedIn:logged,cloudHydrated:hydrated,isDbSyncing:sync,cloudWriteBaseline:{uid:'owner'},cloudWriteQueued:false,cloudWriteInFlight:false,performanceAttribution:ref(null),mcOptReportReadStatus:ref('已讀取私人報告'),
 cloudWriteSnapshot:()=>({}),cloudWritePlan:()=>f.dirty?{ledger_data:[]}:Object.create(null),
 refreshMcOptReport:async()=>{reads++;return readResult;},invalidateMcOptReportRead:()=>{},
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
f.reply={state:'COMPLETED',run_id:123,attempt:1,outcome:'success'};
await f.tick();assert.equal(f.reads(),0);assert.match(f.api.perfControlStatus.value,/待讀取/);assert.equal(f.timers.size,1);
f.sync.value=false;f.setRead(undefined);await f.tick();assert.equal(f.reads(),1);assert.equal(f.timers.size,1);
f.setRead({read:true,present:true});await f.tick();assert.equal(f.reads(),2);assert.equal(f.timers.size,0);
f.reply={...f.reply,attempt:2};await f.api.perfReportRequest('status');assert.equal(f.reads(),3);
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
console.log('PERF_V102_LIFECYCLE_SYNTHETIC_PASS');
