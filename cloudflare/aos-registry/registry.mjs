// Fixed routes, single coordination identity, separate roles. No provider access.
import {ROUTES,digest,canonical,parseCanonical,validCommand,signMessage,verifyMessage,boundedText} from '../../supabase/functions/aos-gemini-planner-v110b/registry_protocol.mjs';
export const OBJECT_NAME='aos-permit-registry-v1';
const err=(status,code)=>Response.json({code},{status,headers:{'cache-control':'no-store'}});
const keys=env=>({bootstrap:env.AOS_REGISTRY_BOOTSTRAP_KEY,admin:env.AOS_REGISTRY_ADMIN_KEY,consumer:env.AOS_REGISTRY_CONSUMER_KEY});
function configured(env){
 const k=keys(env);
 return env.AOS_REGISTRY_ENABLED==='true'&&digest(env.AOS_REGISTRY_GENERATION)&&digest(k.admin)&&digest(k.consumer)&&k.admin!==k.consumer&&
  (k.bootstrap===undefined||k.bootstrap===''||(digest(k.bootstrap)&&k.bootstrap!==k.admin&&k.bootstrap!==k.consumer));
}
async function authenticate(req,env){
 if(!configured(env))return {error:err(503,'DISABLED')};
 const u=new URL(req.url),path=u.pathname;
 if(!Object.hasOwn(ROUTES,path)||u.search||u.hash)return {error:err(404,'NOT_FOUND')};
 if(req.method!=='POST'||req.headers.has('origin'))return {error:err(405,'SERVER_ONLY')};
 if(req.headers.get('content-type')!=='application/json')return {error:err(400,'BAD_REQUEST')};
 const secret=keys(env)[ROUTES[path]];
 if(!digest(secret)||!(/^[0-9a-f]{64}$/).test(req.headers.get('x-aos-signature')??''))return {error:err(401,'DENIED')};
 try{
  const raw=await boundedText(req);
  if(!await verifyMessage(secret,'REQUEST',path,raw,req.headers.get('x-aos-signature')))return {error:err(401,'DENIED')};
  const data=parseCanonical(raw);
  if(!validCommand(path,data,env.AOS_REGISTRY_GENERATION))return {error:err(400,'BAD_REQUEST')};
  return {path,raw,data,secret,signature:req.headers.get('x-aos-signature')};
 }catch{return {error:err(400,'BAD_REQUEST')};}
}
// Initialize only with distinct bootstrap credential. After successful initial
// provisioning remove that credential; no automatic recovery from empty state.
// This does NOT detect a privileged silent PITR of the registry itself.
export function transition(storage,path,o,generation){
 const sql=storage.sql;
 return storage.transactionSync(()=>{
  if(!validCommand(path,o,generation))return null;
  if(path==='/v1/initialize'){
   const present=[...sql.exec("SELECT name FROM sqlite_master WHERE name IN ('registry_meta','permit_grants')")];
   if(present.length)return null;
   sql.exec("CREATE TABLE registry_meta (singleton INTEGER PRIMARY KEY CHECK(singleton=1), generation TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('ACTIVE','QUARANTINED')))");
   sql.exec("CREATE TABLE permit_grants (approval_id TEXT PRIMARY KEY NOT NULL, permit_sha256 TEXT UNIQUE NOT NULL, payload_sha256 TEXT NOT NULL, execution_db_sha256 TEXT NOT NULL, generation TEXT NOT NULL, expires_at TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('APPROVED','CONSUMED','REVOKED')), consume_nonce TEXT UNIQUE, consumed_at TEXT)");
   sql.exec("INSERT INTO registry_meta VALUES (1,?,'ACTIVE')",generation);
   return 'INITIALIZED';
  }
  // Missing schema/marker throws or denies; never creates replacement history.
  const meta=[...sql.exec("SELECT generation,state FROM registry_meta WHERE singleton=1")];
  if(meta.length!==1||meta[0].generation!==generation||meta[0].state!=='ACTIVE')return null;
  if(path==='/v1/quarantine'){
   const rows=[...sql.exec("UPDATE registry_meta SET state='QUARANTINED' WHERE singleton=1 AND state='ACTIVE' RETURNING singleton")];
   return rows.length===1?'QUARANTINED':null;
  }
  const bindings=[o.approval_id,o.permit_sha256,o.payload_sha256,o.execution_db_sha256,generation,o.expires_at];
  if(path==='/v1/provision'){
   const rows=[...sql.exec("INSERT INTO permit_grants (approval_id,permit_sha256,payload_sha256,execution_db_sha256,generation,expires_at,state) VALUES (?,?,?,?,?,?,'APPROVED') ON CONFLICT DO NOTHING RETURNING approval_id",...bindings)];
   return rows.length===1?'APPROVED':null;
  }
  const where=" WHERE approval_id=? AND permit_sha256=? AND payload_sha256=? AND execution_db_sha256=? AND generation=? AND expires_at=? AND state='APPROVED' AND expires_at>? RETURNING approval_id";
  const now=new Date().toISOString();
  if(path==='/v1/revoke')return [...sql.exec("UPDATE permit_grants SET state='REVOKED'"+where,...bindings,now)].length===1?'REVOKED':null;
  if(path==='/v1/consume')return [...sql.exec("UPDATE permit_grants SET state='CONSUMED',consume_nonce=?,consumed_at=?"+where,o.nonce,now,...bindings,now)].length===1?'CONSUMED':null;
  return null;
 });
}
export async function handleRegistryRequest(req,env,storage){
 const a=await authenticate(req,env);if(a.error)return a.error;
 try{
  const status=transition(storage,a.path,a.data,env.AOS_REGISTRY_GENERATION);
  if(!status)return err(409,'BLOCKED');
  // Do not expose a success until storage commits durably. Failure after
  // commit is terminal uncertainty and must not cause a retry.
  await storage.sync();
  if(!validCommand(a.path,a.data,env.AOS_REGISTRY_GENERATION))return err(409,'BLOCKED');
  const raw=canonical({...a.data,status}),signature=await signMessage(a.secret,'RESPONSE',a.path,raw);
  return new Response(raw,{status:200,headers:{'content-type':'application/json','cache-control':'no-store','x-aos-signature':signature}});
 }catch{return err(503,'STORAGE_UNAVAILABLE');}
}
export async function routeRequest(req,env){
 const a=await authenticate(req,env);if(a.error)return a.error;
 try{
  const stub=env.REGISTRY.get(env.REGISTRY.idFromName(OBJECT_NAME));
  return await stub.fetch(new Request('https://registry.internal'+a.path,{method:'POST',headers:{'content-type':'application/json','x-aos-signature':a.signature},body:a.raw}));
 }catch{return err(503,'STORAGE_UNAVAILABLE');}
}
