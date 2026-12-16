// Execute the canonical TypeScript Edge entry under Node 24's type stripper.
 // This is an offline runtime harness, not Supabase deployment evidence.
import assert from 'node:assert/strict';
import {test} from 'node:test';

test('canonical Edge entry remains disabled even when environment says enabled',async()=>{
 const savedFetch=globalThis.fetch;
 const savedDeno=globalThis.Deno;
 let handler,reads=0,calls=0,registrations=0;
 globalThis.fetch=async()=>{calls++;throw Error('unexpected outbound request');};
 globalThis.Deno={
  env:{get(){reads++;return 'true';}},
  serve(fn){registrations++;handler=fn;}
 };
 try{
  await import('../supabase/functions/perf-report-control-v100/index.ts');
  assert.equal(registrations,1);
  assert.equal(typeof handler,'function');
  const origin='https://uptonke.github.io';
  const request=(method,payload,headers={})=>new Request('https://fixture.invalid/functions/v1/perf-report-control-v100',{
   method,headers:{origin,'content-type':'application/json',...headers},
   ...(payload===undefined?{}:{body:payload})
  });
  const check=async(req,status,state)=>{
   const res=await handler(req);
   assert.equal(res.status,status);
   assert.equal(res.headers.get('cache-control'),'no-store');
   assert.equal(res.headers.get('access-control-allow-origin'),origin);
   if(state)assert.deepEqual(await res.json(),{state});
   else assert.equal(await res.text(),'');
  };
  for(const action of ['start','status','reconcile']){
   for(const auth of [undefined,'Bearer synthetic.header.signature']){
    const headers=auth?{authorization:auth}:{};
    const body=JSON.stringify(action==='reconcile'?{action,run_id:123}:{action});
    await check(request('POST',body,headers),503,'DISABLED');
   }
  }
  await check(request('POST','invalid json'),503,'DISABLED');
  await check(request('POST',JSON.stringify({action:'start',override:true})),503,'DISABLED');
  await check(request('OPTIONS'),204);
  await check(request('GET'),405,'METHOD');
  await check(request('POST','{}',{origin:'https://untrusted.invalid'}),403,'FORBIDDEN');
  await Promise.all(Array.from({length:16},()=>check(request('POST','{"action":"start"}'),503,'DISABLED')));
  assert.equal(reads,0,'source gate must precede environment access');
  assert.equal(calls,0,'no authentication, dispatch, database or provider request');
  console.log('PERF_V105_DISABLED_ENTRY_OFFLINE_PASS');
 }finally{
  globalThis.fetch=savedFetch;
  if(savedDeno===undefined)delete globalThis.Deno;else globalThis.Deno=savedDeno;
 }
});
