// Canonical string-only protocol. Shared by the isolated Worker and candidate adapter.
export const VERSION='AOS_EXTERNAL_CONSUMPTION_V1';
export const LIMIT=2048, MAX_TTL_MS=15*60*1000;
const hex=/^[0-9a-f]{64}$/,uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
export const digest=x=>typeof x==='string'&&hex.test(x)&&x!=='0'.repeat(64);
export const exact=(o,keys)=>o!==null&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===keys.length&&keys.every(k=>Object.hasOwn(o,k));
export const canonical=o=>JSON.stringify(Object.fromEntries(Object.keys(o).sort().map(k=>[k,o[k]])));
const base=['version','generation_sha256','expires_at','nonce'];
export const GRANT_FIELDS=Object.freeze(['approval_id','permit_sha256','payload_sha256','execution_db_sha256']);
export const ROUTES=Object.freeze({'/v1/initialize':'bootstrap','/v1/provision':'admin','/v1/revoke':'admin','/v1/quarantine':'admin','/v1/consume':'consumer'});
export function validCommand(path,o,generation,now=Date.now()){
 const keys=path==='/v1/initialize'||path==='/v1/quarantine'?base:[...base,...GRANT_FIELDS];
 if(!Object.hasOwn(ROUTES,path)||!digest(generation)||!exact(o,keys)||o.version!==VERSION||o.generation_sha256!==generation||
    typeof o.nonce!=='string'||!uuid.test(o.nonce)||typeof o.expires_at!=='string')return false;
 const t=Date.parse(o.expires_at);
 if(!Number.isFinite(t)||new Date(t).toISOString()!==o.expires_at||t<=now||t>now+MAX_TTL_MS)return false;
 return keys===base||(typeof o.approval_id==='string'&&uuid.test(o.approval_id)&&GRANT_FIELDS.slice(1).every(k=>digest(o[k])));
}
export function parseCanonical(raw){
 if(typeof raw!=='string'||raw.length>LIMIT)throw Error('BAD_BODY');
 const o=JSON.parse(raw);
 if(o===null||typeof o!=='object'||Array.isArray(o)||!Object.values(o).every(v=>typeof v==='string')||canonical(o)!==raw)throw Error('BAD_BODY');
 return o;
}
export async function boundedText(message){
 const length=message.headers.get('content-length');
 if(length!==null&&(!/^\d+$/.test(length)||Number(length)>LIMIT))throw Error('BAD_BODY');
 if(!message.body)throw Error('BAD_BODY');
 const r=message.body.getReader(),decoder=new TextDecoder('utf-8',{fatal:true});let n=0,s='';
 try{for(;;){const {done,value}=await r.read();if(done)break;n+=value.byteLength;if(n>LIMIT)throw Error('BAD_BODY');s+=decoder.decode(value,{stream:true});}return s+decoder.decode();}
 catch(e){try{void r.cancel().catch(()=>{});}catch{}throw e;}finally{r.releaseLock();}
}
const bytes=s=>Uint8Array.from(s.match(/../g),v=>parseInt(v,16));
const keyFor=async secret=>{if(!digest(secret))throw Error('BAD_KEY');return crypto.subtle.importKey('raw',bytes(secret),{name:'HMAC',hash:'SHA-256'},false,['sign','verify']);};
const message=(kind,path,body)=>new TextEncoder().encode('AOS_REGISTRY_'+kind+'_V1\n'+path+'\n'+body);
export async function signMessage(secret,kind,path,body){
 return [...new Uint8Array(await crypto.subtle.sign('HMAC',await keyFor(secret),message(kind,path,body)))].map(v=>v.toString(16).padStart(2,'0')).join('');
}
export async function verifyMessage(secret,kind,path,body,signature){
 if(typeof signature!=='string'||!hex.test(signature))return false;
 try{return await crypto.subtle.verify('HMAC',await keyFor(secret),bytes(signature),message(kind,path,body));}catch{return false;}
}
