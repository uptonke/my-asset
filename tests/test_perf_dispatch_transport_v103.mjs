import test from 'node:test';
import assert from 'node:assert/strict';
import {createOfflineTransport} from '../supabase/functions/perf-report-control-v100/dispatch-transport-v103.mjs';
const calls=[];
const config={readToken:'synthetic-read',dispatchToken:'synthetic-write',dispatchActor:42,ownerActor:12,fetcher:async(...args)=>{calls.push(args);return {ok:true};}};
test('separate fixed endpoint credentials',async()=>{
 const t=createOfflineTransport(config);
 await t.observe(123);
 await t.dispatch('12345678-1234-1234-1234-123456789abc');
 assert.equal(calls[0][1].headers.Authorization,'Bearer synthetic-read');
 assert.equal(calls[0][1].method,'GET');
 assert.equal(calls[1][1].headers.Authorization,'Bearer synthetic-write');
 assert.equal(calls[1][1].method,'POST');
 assert.deepEqual(JSON.parse(calls[1][1].body),{ref:'main',inputs:{perf_control_request:'12345678-1234-1234-1234-123456789abc'}});
 assert.throws(()=>t.observe('../dispatches'));
 assert.throws(()=>t.dispatch('invalid'));
 assert.equal(calls.length,2);
});
test('credential and actor separation rejects ambiguous identity',()=>{
 assert.throws(()=>createOfflineTransport({...config,readToken:config.dispatchToken}));
 assert.throws(()=>createOfflineTransport({...config,ownerActor:42}));
 const t=createOfflineTransport(config);
 assert.equal(t.matchesActor({actor:{id:42},triggering_actor:{id:42}}),true);
 for(const run of [{actor:{id:42}},{actor:{id:42},triggering_actor:{id:12}},{actor:{id:12},triggering_actor:{id:42}}])assert.equal(t.matchesActor(run),false);
});
