// Real file-backed SQLite fixture, not Cloudflare/workerd runtime or network.
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {mkdtempSync,rmSync,copyFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {routeRequest,handleRegistryRequest,OBJECT_NAME} from '../cloudflare/aos-registry/registry.mjs';
import {VERSION,canonical,signMessage,verifyMessage} from '../supabase/functions/aos-gemini-planner-v110b/registry_protocol.mjs';
import {createRegistryHttpAdapter} from '../supabase/functions/aos-gemini-planner-v110b/registry_http_adapter.mjs';
import {createPermitConsumer} from '../supabase/functions/aos-gemini-planner-v110b/permit_consumption.mjs';
const dir=mkdtempSync(join(tmpdir(),'aos-registry-')),file=join(dir,'registry.sqlite'),snapshot=join(dir,'snapshot.sqlite');
let db;
function open(path=file){
 db=new DatabaseSync(path);
 const storage={sql:{exec:(s,...p)=>db.prepare(s).all(...p)},transactionSync:fn=>{db.exec('BEGIN IMMEDIATE');try{const v=fn();db.exec('COMMIT');return v;}catch(e){db.exec('ROLLBACK');throw e;}},sync:async()=>{}};
 return storage;
}
const gen='a'.repeat(64),admin='b'.repeat(64),consume='c'.repeat(64),bootstrap='d'.repeat(64);
const env={AOS_REGISTRY_ENABLED:'true',AOS_REGISTRY_GENERATION:gen,AOS_REGISTRY_ADMIN_KEY:admin,AOS_REGISTRY_CONSUMER_KEY:consume,AOS_REGISTRY_BOOTSTRAP_KEY:bootstrap};
const url='https://fixture-registry.fixture.workers.dev';
const base=()=>({version:VERSION,generation_sha256:gen,expires_at:new Date(Date.now()+600000).toISOString(),nonce:crypto.randomUUID()});
const grant=(extra={})=>({...base(),approval_id:crypto.randomUUID(),permit_sha256:'e'.repeat(64),payload_sha256:'f'.repeat(64),execution_db_sha256:'1'.repeat(64),...extra});
let storage;
function setStorage(s){storage=s;env.REGISTRY={idFromName:n=>{assert.equal(n,OBJECT_NAME);return n;},get:()=>({fetch:r=>handleRegistryRequest(r,env,storage)})};}
const call=async(path,o,key,extra={})=>{
 const raw=extra.raw??canonical(o),signature=extra.signature??await signMessage(key,'REQUEST',path,raw);
 return routeRequest(new Request(url+path,{method:'POST',headers:{'content-type':'application/json','x-aos-signature':signature,...extra.headers},body:raw}),env);
};
const http=async(u,o)=>{assert.equal(u,url+'/v1/consume');assert.equal(o.redirect,'error');return routeRequest(new Request(u,o),env);};
const fresh=g=>({...g,nonce:crypto.randomUUID()});
try{
 setStorage(open());
 const a=grant();
 assert.equal((await call('/v1/consume',a,consume)).status,503); // no automatic initialization
 assert.equal((await call('/v1/provision',a,admin)).status,503);
 assert.equal((await call('/v1/initialize',base(),consume)).status,401);
 assert.equal((await call('/v1/initialize',base(),bootstrap)).status,200);
 assert.equal((await call('/v1/initialize',base(),bootstrap)).status,409);
 delete env.AOS_REGISTRY_BOOTSTRAP_KEY;
 assert.equal((await call('/v1/initialize',base(),bootstrap)).status,401);
 assert.equal((await call('/v1/provision',a,consume)).status,401);
 assert.equal((await call('/v1/provision',a,admin)).status,200);
 assert.equal((await call('/v1/provision',a,admin)).status,409);
 assert.equal((await call('/v1/provision',grant({permit_sha256:a.permit_sha256}),admin)).status,409);
 assert.equal((await call('/v1/provision',{...a,permit_sha256:'2'.repeat(64)},admin)).status,409);
 assert.equal((await call('/v1/consume',a,admin)).status,401);
 assert.equal((await call('/v1/consume',{...a,generation_sha256:'2'.repeat(64)},consume)).status,400);
 assert.equal((await call('/v1/consume',{...a,payload_sha256:'2'.repeat(64)},consume)).status,409);
 assert.equal((await call('/v1/consume',{...a,extra:'x'},consume)).status,400);
 assert.equal((await call('/v1/consume',a,consume,{raw:'{"version":"duplicate",'+canonical(a).slice(1)})).status,400);
 assert.equal((await call('/v1/consume',a,consume,{headers:{origin:'https://fixture.invalid'}})).status,405);
 assert.equal((await call('/v1/consume',a,consume,{signature:'0'.repeat(64)})).status,401);
 assert.equal((await call('/v1/consume',a,consume,{raw:' '.repeat(2049)})).status,400);
 assert.equal((await call('/v1/reset',base(),admin)).status,404);
 // Snapshot BEFORE consumption solely as a disposable negative witness.
 db.close();copyFileSync(file,snapshot);setStorage(open());
 const pair=await Promise.all([call('/v1/consume',fresh(a),consume),call('/v1/consume',fresh(a),consume)]);
 assert.deepEqual(pair.map(r=>r.status).sort(),[200,409]);
 const ok=pair.find(r=>r.ok),raw=await ok.text();assert.equal(await verifyMessage(consume,'RESPONSE','/v1/consume',raw,ok.headers.get('x-aos-signature')),true);
 assert.equal(db.prepare('SELECT state FROM permit_grants WHERE approval_id=?').get(a.approval_id).state,'CONSUMED');
 db.close();setStorage(open());
 assert.equal((await call('/v1/consume',fresh(a),consume)).status,409); // restart/restored primary DB cannot reset independent history
 const b=grant({permit_sha256:'2'.repeat(64)});assert.equal((await call('/v1/provision',b,admin)).status,200);
 assert.equal((await call('/v1/revoke',fresh(b),admin)).status,200);
 assert.equal((await call('/v1/consume',fresh(b),consume)).status,409);
 const c=grant({permit_sha256:'3'.repeat(64)});assert.equal((await call('/v1/provision',c,admin)).status,200);
 const adapter=createRegistryHttpAdapter({endpoint:url+'/v1/consume',generation:gen,secret:consume,fetcher:http});
 const check=createPermitConsumer({consume:adapter,generation:gen});
 const args={approval:{approval_id:c.approval_id,payload_sha256:c.payload_sha256,expires_at:c.expires_at},context:{review_permit_sha256:c.permit_sha256,execution_db_sha256:c.execution_db_sha256}};
 assert.equal(await check(args),true);assert.equal(await check(args),false);
 assert.equal(createRegistryHttpAdapter({generation:gen,secret:consume}),null);
 const wrong=createRegistryHttpAdapter({endpoint:url+'/v1/consume',generation:gen,secret:consume,fetcher:async()=>new Response(canonical({...fresh(c),status:'CONSUMED'}))});
 assert.equal(await createPermitConsumer({consume:wrong,generation:gen})(args),false);
 const d=grant({permit_sha256:'4'.repeat(64)});assert.equal((await call('/v1/provision',d,admin)).status,200);
 // Simulate lost commit response: storage is consumed, failure is terminal.
 const originalSync=storage.sync;storage.sync=async()=>{throw Error('lost durability acknowledgement');};
 assert.equal((await call('/v1/consume',fresh(d),consume)).status,503);
 storage.sync=originalSync;assert.equal((await call('/v1/consume',fresh(d),consume)).status,409);
 const e=grant({permit_sha256:'5'.repeat(64)});assert.equal((await call('/v1/provision',e,admin)).status,200);
 assert.equal((await call('/v1/consume',{...e,expires_at:new Date(Date.now()-1000).toISOString()},consume)).status,400);
 assert.equal((await call('/v1/quarantine',base(),consume)).status,401);
 assert.equal((await call('/v1/quarantine',base(),admin)).status,200);
 assert.equal((await call('/v1/consume',fresh(e),consume)).status,409);
 assert.equal((await call('/v1/provision',grant({permit_sha256:'6'.repeat(64)}),admin)).status,409);
 db.close();setStorage(open());assert.equal((await call('/v1/consume',fresh(e),consume)).status,409);
 // Explicitly demonstrate known limit: a silent restoration of this
 // registry's own snapshot can restore APPROVED. NOT a live admission pass.
 db.close();setStorage(open(snapshot));assert.equal((await call('/v1/consume',fresh(a),consume)).status,200);
 console.log('AOS_REGISTRY_SELF_RESTORE_RESIDUAL_WITNESS');
 // Acknowledged restore is quarantined before further admission.
 assert.equal((await call('/v1/quarantine',base(),admin)).status,200);
 assert.equal((await call('/v1/consume',fresh(a),consume)).status,409);
 db.close();setStorage(open(join(dir,'lost.sqlite')));
 assert.equal((await call('/v1/consume',a,consume)).status,503);
 assert.equal((await call('/v1/initialize',base(),bootstrap)).status,401);
 env.AOS_REGISTRY_ENABLED='false';assert.equal((await call('/v1/consume',a,consume)).status,503);
 console.log('AOS_CLOUDFLARE_REGISTRY_SQLITE_FIXTURE_PASS');
}finally{try{db?.close();}catch{}rmSync(dir,{recursive:true,force:true});}
