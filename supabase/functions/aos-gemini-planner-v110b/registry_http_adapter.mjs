// Candidate transport, NOT connected to the deployed or paid entrypoint.
import {canonical,parseCanonical,validCommand,signMessage,verifyMessage,boundedText,digest,exact} from './registry_protocol.mjs';
export const PINNED_REGISTRY_ENDPOINT=null;
export function createRegistryHttpAdapter({endpoint=PINNED_REGISTRY_ENDPOINT,generation,secret,fetcher=fetch}={}){
 if(typeof endpoint!=='string'||!/^https:\/\/[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev\/v1\/consume$/.test(endpoint)||!digest(generation)||!digest(secret)||typeof fetcher!=='function')return null;
 return async (request,{signal}={})=>{
  if(!validCommand('/v1/consume',request,generation)||!signal||signal.aborted)return null;
  try{
   const body=canonical(request),signature=await signMessage(secret,'REQUEST','/v1/consume',body);
   if(signal.aborted)return null;
   const r=await fetcher(endpoint,{method:'POST',headers:{'content-type':'application/json','x-aos-signature':signature},body,redirect:'error',cache:'no-store',signal});
   if(r.status!==200||signal.aborted)return null;
   const raw=await boundedText(r);
   if(!await verifyMessage(secret,'RESPONSE','/v1/consume',raw,r.headers.get('x-aos-signature')))return null;
   const out=parseCanonical(raw);
   return !signal.aborted&&validCommand('/v1/consume',request,generation)&&exact(out,[...Object.keys(request),'status'])&&out.status==='CONSUMED'&&Object.keys(request).every(k=>out[k]===request[k])?out:null;
  }catch{return null;}
 };
}
