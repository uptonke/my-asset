// AOS 0.2.1: offline synthetic receipt projection, not a live data connector.
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {VERSION as EVIDENCE_VERSION,METRICS,SOURCE_CONTRACTS,buildEvidencePreview}
  from '../assets/js/agent-evidence-v190.mjs';

export const VERSION='AOS_QUANT_REPLAY_V021';
const TOOL_VERSION='AOS_QUANT_TOOL_V020';
const MANIFEST_VERSION='AOS_SYNTHETIC_MANIFEST_V021';
const MAX_BYTES=262144;
const SHA=/^[0-9a-f]{64}$/;
const scopePattern=/^fixture-[a-z0-9-]{1,64}$/;
const own=(x,k)=>Object.prototype.hasOwnProperty.call(x,k);
const object=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const require=(ok,code)=>{if(!ok)throw Error(code);};
const exact=(x,keys)=>object(x)&&Object.keys(x).length===keys.length&&keys.every(k=>own(x,k));
const day=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x))&&new Date(x).toISOString().slice(0,10)===x;
const instant=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,3})?Z$/.test(x)&&day(x.slice(0,10))&&Number.isFinite(Date.parse(x))&&Number(x.slice(11,13))<24&&Number(x.slice(14,16))<60&&Number(x.slice(17,19))<60;
const hash=raw=>createHash('sha256').update(raw,'utf8').digest('hex');
const isSha=x=>typeof x==='string'&&SHA.test(x);
const catalog=JSON.parse(readFileSync(new URL('./quant_tool_catalog_v020.json',import.meta.url),'utf8'));

function definition(name,approved){
 require(Array.isArray(approved)&&approved.length<=32&&new Set(approved).size===approved.length&&approved.every(n=>typeof n==='string'&&catalog.tools.some(t=>t.name===n&&t.state==='PROPOSED_RECEIPT_READ')),'TOOL_APPROVAL');
 const tool=catalog.tools.find(t=>t.name===name);
 require(tool,'TOOL_NOT_REGISTERED');
 require(tool.state==='PROPOSED_RECEIPT_READ','TOOL_UNBOUND');
 require(approved.includes(name),'TOOL_NOT_APPROVED');
 require(catalog.canonical_registry.version===EVIDENCE_VERSION,'CATALOG_DRIFT');
 for(const m of tool.metrics){
  const spec=METRICS[m.id],src=SOURCE_CONTRACTS[m.id];
  require(spec&&src&&m.module===spec.module&&m.unit===spec.unit&&
    ['version','basis','quality','family'].every(k=>m[k]===src[k]),'CATALOG_DRIFT');
 }
 return tool;
}

function parseManifest(raw,expected){
 require(typeof raw==='string'&&raw.length<=MAX_BYTES&&Buffer.byteLength(raw,'utf8')<=MAX_BYTES,'MANIFEST_SIZE');
 require(isSha(expected)&&hash(raw)===expected,'MANIFEST_DIGEST_MISMATCH');
 let m;
 try{m=JSON.parse(raw);require(JSON.stringify(m)===raw,'MANIFEST_CANONICAL_ENCODING');}
 catch{throw Error('MANIFEST_ENCODING');}
 // Exact compact JSON.stringify encoding prevents duplicate keys, nonfinite
 // numbers and alternate textual representations from being silently accepted.
 require(exact(m,['version','mode','owner_scope','anchor','captured_at','registry','provenance','available_at']),'MANIFEST_FIELDS');
 require(m.version===MANIFEST_VERSION&&m.mode==='SYNTHETIC_ONLY','MANIFEST_MODE');
 require(typeof m.owner_scope==='string'&&scopePattern.test(m.owner_scope),'MANIFEST_SCOPE');
 require(day(m.anchor)&&instant(m.captured_at),'MANIFEST_TIME');
 require(object(m.registry)&&object(m.provenance)&&object(m.available_at),'MANIFEST_MAP');
 for(const map of [m.registry,m.provenance,m.available_at]){
  require(Object.keys(map).length<=Object.keys(METRICS).length&&Object.keys(map).every(id=>own(METRICS,id)),'MANIFEST_METRIC');
 }
 // Retain all canonical inputs, including non-catalog dependencies, before
 // projecting requested metrics. Do not accept orphan provenance/availability.
 for(const id of Object.keys(m.provenance))require(own(m.registry,id),'MANIFEST_ORPHAN');
 for(const id of Object.keys(m.available_at))require(own(m.registry,id),'MANIFEST_ORPHAN');
 for(const [id,f] of Object.entries(m.registry)){
  require(exact(f,['id','value','unit'])&&f.id===id&&typeof f.unit==='string'&&
   (f.value===null||(typeof f.value==='number'&&Number.isFinite(f.value)&&
    Math.abs(f.value)<=Number.MAX_SAFE_INTEGER)),'MANIFEST_FACT');
  if(own(m.provenance,id)){
   const p=m.provenance[id];
   require(object(p)&&Object.keys(p).every(k=>['as_of','generated_at','source_version','source_sha256','sample_start','sample_end','sample_weeks','statistical_n'].includes(k)),'MANIFEST_PROVENANCE');
   require(day(p.as_of)&&instant(p.generated_at)&&typeof p.source_version==='string'&&p.source_version.length<=80&&isSha(p.source_sha256),'MANIFEST_PROVENANCE');
   for(const k of ['sample_start','sample_end'])if(own(p,k)&&p[k]!==null)require(day(p[k])&&p[k]<=p.as_of,'MANIFEST_SAMPLE_DATE');
   if(p.sample_start&&p.sample_end)require(p.sample_start<=p.sample_end,'MANIFEST_SAMPLE_DATE');
   for(const k of ['sample_weeks','statistical_n'])if(own(p,k)&&p[k]!==null)require(Number.isSafeInteger(p[k])&&p[k]>=0&&p[k]<=5200,'MANIFEST_SAMPLE_COUNT');
  }
  if(own(m.available_at,id))require(instant(m.available_at[id]),'MANIFEST_AVAILABILITY');
 }
 return m;
}

/**
 * Explicit synthetic cache replay only. The independent expected digest and
 * scope come from trusted test context, not model arguments. A matching digest
 * is integrity of these bytes, NOT authentication of financial source/owner.
 */
export function replayEvidence(name,args,rawManifest,{approved_names=[],expected_manifest_sha256=null,expected_owner_scope=null,now=null}={}){
 const tool=definition(name,approved_names);
 require(exact(args,['tool_version','anchor_date','decision_at','source_manifest_sha256','metric_ids'])&&args.tool_version===TOOL_VERSION,'TOOL_ARGUMENTS');
 require(day(args.anchor_date)&&instant(args.decision_at)&&instant(now)&&
  args.anchor_date<=args.decision_at.slice(0,10)&&Date.parse(args.decision_at)<=Date.parse(now),'TOOL_TIME');
 require(isSha(args.source_manifest_sha256)&&args.source_manifest_sha256===expected_manifest_sha256,'TOOL_MANIFEST_BINDING');
 require(Array.isArray(args.metric_ids)&&args.metric_ids.length>=1&&args.metric_ids.length<=tool.metrics.length&&
  new Set(args.metric_ids).size===args.metric_ids.length&&args.metric_ids.every(id=>tool.metrics.some(m=>m.id===id)),'TOOL_METRIC_SELECTION');
 const m=parseManifest(rawManifest,expected_manifest_sha256);
 require(typeof expected_owner_scope==='string'&&scopePattern.test(expected_owner_scope)&&m.owner_scope===expected_owner_scope,'MANIFEST_OWNER_MISMATCH');
 require(m.anchor===args.anchor_date&&m.captured_at.slice(0,10)>=m.anchor&&Date.parse(m.captured_at)<=Date.parse(args.decision_at),'MANIFEST_ASOF_MISMATCH');
 const provenance=Object.create(null);
 const availabilityBlocked=new Set();
 // Missing/late availability is removed from eligibility before canonical
 // governance runs, so a missing dependency cannot be used to satisfy a gate.
 for(const id of Object.keys(m.registry)){
  const p=m.provenance[id],a=m.available_at[id];
  if(p&&a&&Date.parse(p.generated_at)<=Date.parse(a)&&Date.parse(a)<=Date.parse(m.captured_at)){
   provenance[id]=p;
  }else if(m.registry[id].value!==null){
   availabilityBlocked.add(id);
  }
 }
 const preview=buildEvidencePreview(m.registry,provenance,{anchor:m.anchor,now:args.decision_at,strict:true});
 require(preview.version===EVIDENCE_VERSION&&preview.research_only===true&&preview.execution_permission===false&&preview.ranking_rows.length===0,'PREVIEW_CONTRACT');
 // Select only after all existing dependencies have been evaluated. Return
 // no other metric values, owner scope, unprojected conflicts or raw inputs.
 const rows=args.metric_ids.map(id=>{
  const r=preview.rows.find(x=>x.id===id);
  require(r,'PREVIEW_METRIC');
  const blocked=availabilityBlocked.has(id);
  const valid=!blocked&&r.status==='CANDIDATE_ONLY';
  return {id:r.id,module:r.module,unit:r.unit,value:valid?r.value:null,
   status:blocked?'BLOCKED':r.status,
   reason:blocked?'AVAILABILITY_UNVERIFIED':r.reason,
   basis:r.basis,quality:valid?r.quality:null,dependency_family:r.dependency_family,
   source:valid?{...r.source,available_at:m.available_at[id]}:null};
 });
 const n=rows.filter(r=>r.status==='CANDIDATE_ONLY').length;
 return {version:VERSION,mode:'SYNTHETIC_REPLAY',tool:name,tool_version:TOOL_VERSION,
  anchor_date:m.anchor,decision_at:args.decision_at,source_manifest_sha256:expected_manifest_sha256,
  status:n===rows.length?'CANDIDATE_ONLY':n?'PARTIAL':'NO_CANDIDATE',
  rows,manifest_integrity_verified:true,source_verified:false,owner_authenticated:false,
  recompute_performed:false,research_only:true,live_call_authorized:false,
  provider_permission:false,execution_permission:false,ledger_write_permission:false,
  model_promotion_enabled:false,formal_inference_permission:false};
}
