// Audit is independent of formal CRO, and never authorizes an execution.
export const AUDIT_VERSION='1.8.0.12';
export const RETENTION_DAYS=30;
export function archiveText(text,secrets=[]){
 if(typeof text!=='string'||!text.length)return {raw_text:null,raw_state:'EMPTY'};
 if(text.length>24000)return {raw_text:null,raw_state:'OVERSIZE'};
 if(secrets.some(s=>typeof s==='string'&&s.length>=8&&text.includes(s))||/AIza[0-9A-Za-z_-]{20,}|(?:sb_secret_|sb_publishable_)[0-9A-Za-z_-]{12,}|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}|-----BEGIN [A-Z ]+PRIVATE KEY-----|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|https?:\/\/[^\s"']+/i.test(text))return {raw_text:null,raw_state:'SENSITIVE_BLOCKED'};
 return {raw_text:text,raw_state:'RETAINED'};
}
export async function sha256(value){
 const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value));
 return [...new Uint8Array(bytes)].map(x=>x.toString(16).padStart(2,'0')).join('');
}
export function auditReplay(row,diagnose){
 if(!row||row.raw_state!=='RETAINED'||typeof row.raw_text!=='string'||row.contract_version!=='CRO_GROUPED_EVIDENCE_V1806'||!Array.isArray(row.candidate_ids))return {status:'UNAVAILABLE',reason:'NO_REPLAYABLE_PAYLOAD'};
 const rows=row.candidate_ids.map(x=>[x[0],x[1],'',0,'']);
 try{const result=diagnose(row.raw_text,rows,row.unified===true);return {status:result.selection?'PASS':'FAIL',reason:result.reason,selection:result.selection||null,validator_version:AUDIT_VERSION,model_calls:0};}catch{return {status:'UNAVAILABLE',reason:'INVALID_ARCHIVE'};}
}
