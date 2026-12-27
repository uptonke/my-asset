import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const s=fs.readFileSync('assets/js/src/app.bundle.source.js','utf8');
assert.equal(s,fs.readFileSync('assets/js/app.bundle.js','utf8'));
const fn=s.slice(s.indexOf('function sameEconManifest('),s.indexOf('const econDisplayReport'));
const same=vm.runInNewContext(fn+';sameEconManifest');
const m={storage:'SPLIT_V1',detail_format:'CHUNKED_JSON_V1',report_id:'id',
 detail_sha256:'a'.repeat(64),part_count:41,detail_bytes:40000000,version:'v1',status:'RESEARCH_ONLY',
 research_only:true,execution_permission:false};
assert(same(m,{...m}));
for(const [key,v] of Object.entries({report_id:'new',detail_sha256:'b'.repeat(64),
 part_count:40,detail_bytes:1,execution_permission:true,version:'v2',status:'OTHER'}))
 assert(!same(m,{...m,[key]:v}));
assert(!same({...m,detail_sha256:null},{...m,detail_sha256:null}));
const start=s.indexOf('let mcOptReportReadEpoch=');
const end=s.indexOf('watch(isLoggedIn,logged=>',start);
assert.ok(start>=0&&end>start);
const part=s.slice(start,end);
let calls=0,resolve;
const pending=new Promise(r=>resolve=r);
const state={isLoggedIn:{value:true},cloudHydrated:{value:true},isDbSyncing:{value:false},
 cloudWriteBaseline:{uid:'u'},mcOptReportReadStatus:{value:''},performanceAttribution:{value:null},
 supabase:{auth:{getSession:async()=>({data:{session:{user:{id:'u'}}}})},
 from:()=>({select:()=>({eq:()=>({single:()=>{calls++;return pending;}})})})}};
const api=vm.runInNewContext(part+';({refreshMcOptReport,invalidateMcOptReportRead})',state);
const a=api.refreshMcOptReport(),b=api.refreshMcOptReport();
// VM-realm async functions may assimilate host promises across multiple microtasks.
// Wait for the real request boundary, with a finite number of event-loop turns.
for(let i=0;i<20&&calls===0;i++)await new Promise(r=>setImmediate(r));
assert.equal(calls,1);
api.invalidateMcOptReportRead();
resolve({data:{performance_attribution:{version:'v1.0'}}});
await Promise.all([a,b]);
assert.equal(state.performanceAttribution.value,null);
// A subsequent refresh still reads afresh and successfully publishes its result.
await api.refreshMcOptReport();
assert.equal(calls,2);
assert.equal(state.performanceAttribution.value.version,'v1.0');
// Mismatched account must fail closed before touching the portfolio endpoint.
state.cloudWriteBaseline.uid='other';
await api.refreshMcOptReport();
assert.equal(calls,2);
assert.equal(state.performanceAttribution.value,null);
console.log('DB_BROWSER_SINGLEFLIGHT_PASS');
