// AOS-only fixed public planner probe. No browser route, raw inputs or tool execution.
export const VERSION='AOS_GEMINI_PLANNER_V110B';
export const MODELS=Object.freeze(['gemini-2.5-flash','gemini-3.8-flash','gemini-4-hydrogen','gemini-4-neon']);
const SHA=/^[0-9a-f]{64}$/;
const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const MODEL=/^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$/;
const TOKENS=512,MAX=262144;
const TIER=Object.freeze({standard:'STANDARD',STANDARD:'STANDARD',flex:'FLEX',FLEX:'FLEX',priority:'PRIORITY',PRIORITY:'PRIORITY',unspecified:'UNSPECIFIED',UNSPECIFIED:'UNSPECIFIED'});
export const normalizeServiceTier=v=>typeof v==='string'&&Object.hasOwn(TIER,v)?TIER[v]:null;
const NAV='get_portfolio_snapshot',MISSION='fixture-public-probe';
const exact=(v,keys)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const integer=(n,max=2147483647)=>Number.isInteger(n)&&n>=0&&n<=max;
const assert=(x)=>{if(!x)throw Error('CONTRACT');};
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
export async function sha(text){return [...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text)))].map(x=>x.toString(16).padStart(2,'0')).join('');}
const en=(...values)=>({type:'string',enum:values});
const arr=items=>({type:'array',items});
const obj=properties=>({type:'object',properties,required:Object.keys(properties),additionalProperties:false});
export async function prepare(model,{thinkingLow=false}={}){
 assert(MODELS.includes(model));
 const manifest={version:'AOS_SYNTHETIC_MANIFEST_V021',mode:'SYNTHETIC_ONLY',owner_scope:'fixture-public-probe',anchor:'2026-12-05',captured_at:'2026-12-10T00:00:00Z',registry:{PORT_NAV:{id:'PORT_NAV',value:110,unit:'TWD'}},provenance:{PORT_NAV:{as_of:'2026-12-05',generated_at:'2026-12-06T00:00:00Z',source_version:'RECORDED_AUTOMATED_RECONCILED',source_sha256:'a'.repeat(64)}},available_at:{PORT_NAV:'2026-12-06T01:00:00Z'}};
 const args={tool_version:'AOS_QUANT_TOOL_V020',anchor_date:manifest.anchor,decision_at:'2026-12-11T00:00:00Z',source_manifest_sha256:await sha(JSON.stringify(manifest)),metric_ids:['PORT_NAV']};
 const system='Public synthetic research only. Return the literal JSON DAG. No prose, tools, trading or private data.';
 const user='Plan one read-only synthetic NAV evidence request. Use these exact arguments: '+JSON.stringify(args)+'. Plan ID: '+MISSION+'. One step, no dependencies.';
 const schema=obj({version:en('AOS_DYNAMIC_PLAN_V030'),plan_id:en(MISSION),steps:arr(obj({id:{type:'string'},tool:en(NAV),arguments:obj({tool_version:en(args.tool_version),anchor_date:en(args.anchor_date),decision_at:en(args.decision_at),source_manifest_sha256:en(args.source_manifest_sha256),metric_ids:arr(en('PORT_NAV'))}),depends_on:arr({type:'string'})})),completion:en('ALL_STEPS_ALL_METRICS_CANDIDATE')});
 const request={contract:'AOS_PROVIDER_V010',request_id:'fixture-gemini-probe',model:{provider:'gemini',id:model,version:null},messages:[{role:'system',content:system},{role:'user',content:user}],output_schema:schema,tools:[],max_output_tokens:TOKENS};
 const payload={systemInstruction:{parts:[{text:system}]},contents:[{role:'user',parts:[{text:user}]}],generationConfig:{candidateCount:1,maxOutputTokens:TOKENS,responseMimeType:'application/json',responseJsonSchema:schema}};
 if(thinkingLow){assert(model==='gemini-3.8-flash');payload.generationConfig.thinkingConfig={thinkingLevel:'LOW'};}
 const wire=canonical(payload);
 return {request,args,wire,payload_sha256:await sha(wire),request_sha256:await sha(canonical(request))};
}
// Bounded strict JSON parser: reject duplicates including escaped-key aliases.
// JSON.parse handles string escapes/number grammar; no free-form evaluation.
export function strictJSON(text,max=MAX){
 assert(typeof text==='string'&&new TextEncoder().encode(text).length<=max);
 let i=0,n=0;const ws=()=>{while(i<text.length&&/[ \r\n\t]/.test(text[i]))i++;};
 function string(){const m=/"(?:[^"\\\u0000-\u001f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*"/y;m.lastIndex=i;const r=m.exec(text);assert(r);i=m.lastIndex;return JSON.parse(r[0]);}
 function value(depth){ws();assert(++n<=8192&&depth<=16);
  if(text[i]==='"')return string();
  if(text[i]==='{'){i++;ws();const o=Object.create(null);if(text[i]==='}'){i++;return o;}
   while(true){ws();const k=string();assert(!Object.hasOwn(o,k));ws();assert(text[i++]===':');o[k]=value(depth+1);ws();const c=text[i++];if(c==='}')return o;assert(c===',');}}
  if(text[i]==='['){i++;ws();const a=[];if(text[i]===']'){i++;return a;}while(true){a.push(value(depth+1));ws();const c=text[i++];if(c===']')return a;assert(c===',');}}
  const m=/(?:true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?)/y;m.lastIndex=i;const r=m.exec(text);assert(r);i=m.lastIndex;const v=JSON.parse(r[0]);assert(typeof v!=='number'||Number.isFinite(v));return v;
 }
 const v=value(0);ws();assert(i===text.length);return v;
}
export function validPlan(p,args){
 if(!exact(p,['version','plan_id','steps','completion'])||p.version!=='AOS_DYNAMIC_PLAN_V030'||p.plan_id!==MISSION||p.completion!=='ALL_STEPS_ALL_METRICS_CANDIDATE'||!Array.isArray(p.steps)||p.steps.length!==1)return false;
 const s=p.steps[0];return exact(s,['id','tool','arguments','depends_on'])&&typeof s.id==='string'&&/^[A-Za-z][A-Za-z0-9_-]{0,31}$/.test(s.id)&&s.tool===NAV&&Array.isArray(s.depends_on)&&s.depends_on.length===0&&canonical(s.arguments)===canonical(args);
}
const emptyUsage=()=>({input_tokens:null,output_tokens:null,reasoning_tokens:null,cached_input_tokens:null,total_tokens:null});
function observe(body,p,approval){
 const u=body?.usageMetadata??{};
 const counts={input_tokens:u.promptTokenCount??null,output_tokens:u.candidatesTokenCount??null,reasoning_tokens:u.thoughtsTokenCount??null,cached_input_tokens:u.cachedContentTokenCount??null,total_tokens:u.totalTokenCount??null};
 assert(Object.values(counts).every(x=>x===null||integer(x)));
 const result={status:'RESPONSE_BLOCKED',usage:counts,served_model:null,plan:null,plan_sha256:null};
 if(typeof body.modelVersion==='string'&&MODEL.test(body.modelVersion))result.served_model=body.modelVersion;
 if(result.served_model!==approval.expected_served_model){result.status='MODEL_MISMATCH';return result;}
 if(counts.input_tokens===null||counts.output_tokens===null||counts.reasoning_tokens===null||counts.total_tokens===null){result.status='ACCOUNTING_UNKNOWN';return result;}
 const billableOut=counts.output_tokens+counts.reasoning_tokens;
 if(counts.input_tokens>approval.input_upper||counts.output_tokens>TOKENS||billableOut>approval.output_upper||counts.total_tokens!==counts.input_tokens+billableOut||(counts.cached_input_tokens!==null&&counts.cached_input_tokens>counts.input_tokens)||(u.toolUsePromptTokenCount??0)!==0){result.status='ACCOUNTING_LIMIT_EXCEEDED';return result;}
 if(body.promptFeedback?.blockReason){result.status='PROVIDER_REFUSAL';return result;}
 if(!Array.isArray(body.candidates)||body.candidates.length!==1)return result;
 const c=body.candidates[0];
 if(c.finishReason!=='STOP'){result.status=c.finishReason==='MAX_TOKENS'?'PROVIDER_INCOMPLETE':'PROVIDER_REFUSAL';return result;}
 if(c.content?.role!=='model'||!Array.isArray(c.content.parts)||c.content.parts.length!==1)return result;
 const part=c.content.parts[0];
 if(!part||!Object.keys(part).every(k=>['text','thoughtSignature','thought'].includes(k))||typeof part.text!=='string'||(part.thought!==undefined&&part.thought!==false))return result;
 let plan;try{plan=strictJSON(part.text,16384);}catch{return result;}
 if(!validPlan(plan,p.args)){result.status='PLAN_REJECTED';return result;}
 result.status='PUBLIC_PLAN_VALIDATED';result.plan=plan;
 return result;
}
export async function boundedText(response,max=MAX,deadlineMs=15000){
 const reader=response.body?.getReader();assert(reader);
 const decoder=new TextDecoder('utf-8',{fatal:true});let n=0,text='';
 let timer;const deadline=new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('BODY_DEADLINE')),deadlineMs);});
 try{while(true){const {done,value}=await Promise.race([reader.read(),deadline]);if(done)break;n+=value.byteLength;assert(n<=max);text+=decoder.decode(value,{stream:true});}return text+decoder.decode();}
 finally{clearTimeout(timer);void reader.cancel().catch(()=>{});reader.releaseLock();}
}
const json=(v,status=200)=>new Response(JSON.stringify(v),{status,headers:{'Content-Type':'application/json','Cache-Control':'no-store'}});
const err=(code,status)=>json({code},status);
function validApproval(a,p,model,owner,id){
 return exact(a,['approval_id','owner_id','model','expected_served_model','payload_sha256','rate_card_sha256','expires_at','input_upper','output_upper','input_rate','output_rate','reserved_micros'])
 &&a.approval_id===id&&a.owner_id===owner&&a.model===model&&a.payload_sha256===p.payload_sha256&&typeof a.rate_card_sha256==='string'&&SHA.test(a.rate_card_sha256)&&typeof a.expected_served_model==='string'&&MODEL.test(a.expected_served_model)
 &&typeof a.expires_at==='string'&&Number.isFinite(Date.parse(a.expires_at))&&Date.parse(a.expires_at)>Date.now()&&Date.parse(a.expires_at)<=Date.now()+86400000
 &&integer(a.input_upper,32768)&&a.input_upper>0&&integer(a.output_upper,32768)&&a.output_upper>=TOKENS
 &&integer(a.input_rate,10000000000)&&a.input_rate>0&&integer(a.output_rate,10000000000)&&a.output_rate>0
 &&integer(a.reserved_micros,100000)&&a.reserved_micros>0&&BigInt(a.reserved_micros)===(BigInt(a.input_upper)*BigInt(a.input_rate)+BigInt(a.output_upper)*BigInt(a.output_rate)+999999n)/1000000n;
}
export function createPlannerGateway(env,fetcher=fetch,authorizeProbe=async()=>null,options={}){
 const bound=options.bound===true,prepareRequest=options.prepareRequest??prepare;
 const keyName=bound?'AOS_GEMINI_API_KEY':'GEMINI_API_KEY';
 return async req=>{
  if(req.method!=='POST')return err('METHOD',405);
  if(req.headers.has('origin'))return err('SERVER_ONLY',403);
  // Capture before any credential read or Auth I/O, not after authentication.
  const config=bound?options.configurationSnapshot?.():null;
  const stable=()=>!bound||!!config&&canonical(options.configurationSnapshot?.())===canonical(config);
  const url=env('SUPABASE_URL'),anon=env('SUPABASE_ANON_KEY'),service=env('SUPABASE_SERVICE_ROLE_KEY'),owner=env('AGENT_OWNER_UID'),model=env('AOS_GEMINI_MODEL');
  if(!url||!/^https:\/\/[a-z0-9-]+\.supabase\.co$/.test(url)||!anon||!service||!UUID.test(owner??'')||!MODELS.includes(model))return err('NOT_CONFIGURED',503);
  const token=req.headers.get('authorization');
  if(!token?.startsWith('Bearer ')||token==='Bearer '+service||token==='Bearer '+anon)return err('NOT_AUTHENTICATED',401);
  const request=(u,opts)=>fetcher(u,{...opts,redirect:'error',signal:AbortSignal.timeout(15000)});
  const admin={'Content-Type':'application/json',apikey:service,Authorization:'Bearer '+service};
  async function rpc(name,body){const r=await request(url+'/rest/v1/rpc/'+name,{method:'POST',headers:admin,body:JSON.stringify(body)});assert(r.ok);return strictJSON(await boundedText(r,16384),16384);}
  try{
   const auth=await request(url+'/auth/v1/user',{headers:{apikey:anon,Authorization:token}});
   if(!auth.ok)return err('NOT_AUTHENTICATED',401);
   const user=strictJSON(await boundedText(auth,16384),16384);
   if(user.id!==owner||user.role!=='authenticated'||user.is_anonymous!==false)return err('FORBIDDEN',403);
   let b;try{b=strictJSON(await boundedText(req,2048,options.inboundDeadlineMs??5000),2048);}catch{return err('REQUEST_REJECTED',400);}
   const p=await prepareRequest(model);
   if(exact(b,['action'])&&b.action==='prepare')return json({version:VERSION,mode:'PUBLIC_SYNTHETIC_ONLY',model,request_sha256:p.request_sha256,payload_sha256:p.payload_sha256,max_output_tokens:TOKENS,enabled:!bound&&env('AOS_GEMINI_ENABLED')==='true',...(bound?{configured_enabled:env('AOS_GEMINI_ENABLED')==='true',mode_detail:'BOUND_PROBE_CANDIDATE',live_call_allowed:false}:{})});
   if(!exact(b,['action','approval_id','payload_sha256'])||b.action!=='probe'||typeof b.approval_id!=='string'||!UUID.test(b.approval_id)||b.payload_sha256!==p.payload_sha256)return err('REQUEST_REJECTED',400);
   const key=env(keyName);
   if(env('AOS_GEMINI_ENABLED')!=='true'||typeof key!=='string'||key.length<1||key.length>512||!/^[\x21-\x7e]+$/.test(key)||p.wire.includes(key))return err('DISABLED',503);
   // Admission must precede the atomic claim; no caller-controlled card/rates.
   const scope={model,owner,id:b.approval_id,prepared:p};
   if(!stable())return err('CONFIGURATION_DRIFT',503);
   const review=await authorizeProbe(scope),admitted=bound?review?.approval:review;
   if(!stable())return err('CONFIGURATION_DRIFT',503);
   if(!validApproval(admitted,p,model,owner,b.approval_id)||(bound&&(!review.context||!SHA.test(review.context.review_permit_sha256))))return err('COST_GATE_BLOCKED',503);
   // No bound claim without a configured independent consumption capability.
   if(bound&&typeof options.consumePermit!=='function')return err('COST_GATE_BLOCKED',503);
   const expected=bound?{...admitted,review_permit_sha256:review.context.review_permit_sha256,execution_db_sha256:review.context.execution_db_sha256}:null;
   const a=bound?await rpc('aos_gemini_claim_v110b5',{p_expected:expected}):
      await rpc('aos_gemini_claim_v110b',{p_owner:owner,p_approval:b.approval_id,p_model:model,p_payload:p.payload_sha256});
   if(!validApproval(a,p,model,owner,b.approval_id))return err('APPROVAL_UNAVAILABLE',409);
   const binding=v=>canonical({...v,expires_at:Date.parse(v.expires_at)});
   if(binding(admitted)!==binding(a))return err('CLAIM_BINDING_BLOCKED',409);
   let blocked=true;
   try{
    const freshReview=await authorizeProbe(scope),fresh=bound?freshReview?.approval:freshReview;
    blocked=!validApproval(fresh,p,model,owner,b.approval_id)||binding(fresh)!==binding(a)||
       (bound&&canonical(freshReview?.context)!==canonical(review.context))||
       env('AOS_GEMINI_ENABLED')!=='true'||env('AOS_GEMINI_MODEL')!==model||env('AGENT_OWNER_UID')!==owner||env(keyName)!==key;
    if(bound&&!blocked){
     // Irreversibly burn this permit outside the restored DB before final
     // confirmation. Denial/uncertainty takes the existing blocked receipt path.
     blocked=!config||canonical(options.configurationSnapshot?.())!==canonical(config)||
      (await options.consumePermit({approval:a,context:review.context}))!==true;
    }
    if(bound&&!blocked){
     // Final SQL confirmation is the revocation observation point. A
     // committed SQL revocation visible to this check denies dispatch.
     // Registry quarantine alone cannot retract an earlier consume ACK.
     // Revocation after this observation cannot guarantee cancellation.
     blocked=(await rpc('aos_gemini_confirm_v110b5',{p_expected:expected}))!==true;
     blocked=blocked||!config||canonical(options.configurationSnapshot?.())!==canonical(config)||
      env('SUPABASE_URL')!==url||env(keyName)!==key||env('AOS_GEMINI_ENABLED')!=='true';
    }
   }catch{
    if(!bound)throw Error('CLAIM_RECHECK_FAILED');
    // Exact claim returned and no dispatch occurred. Try one terminal
    // receipt write; on failure preserve CLAIMED, never reset/retry.
    blocked=true;
   }
   if(blocked&&!bound)return err('CLAIM_BINDING_BLOCKED',409);
   // Claim committed by DB before network, no retries/release on uncertainty.
   let r={status:'TRANSPORT_UNCERTAIN',usage:emptyUsage(),served_model:null,plan:null,plan_sha256:null};
   let http=null,attempted=false,latency=null;
   let provider={provider_response_id_sha256:null,service_tier:null,tool_prompt_tokens:null};
   if(blocked)r.status='PRE_SEND_BLOCKED';
   else if(Date.now()>=Date.parse(a.expires_at))r.status='APPROVAL_EXPIRED';
   else{
    attempted=true;const start=performance.now();
    try{
     const response=await request('https://generativelanguage.googleapis.com/v1beta/models/'+model+':generateContent',{method:'POST',headers:{'Content-Type':'application/json','x-goog-api-key':key},body:p.wire});
     http=response.status;
     if(response.status===200){
      const body=strictJSON(await boundedText(response));
      if(bound){
       const u=body?.usageMetadata??{},tier=u.serviceTier??null,id=body?.responseId;
       provider={provider_response_id_sha256:typeof id==='string'&&id.length>0&&id.length<=512?await sha(id):null,
        service_tier:normalizeServiceTier(tier),
        tool_prompt_tokens:integer(u.toolUsePromptTokenCount)?u.toolUsePromptTokenCount:null};
      }
      r={...observe(body,p,a)};
      if(bound&&r.status==='PUBLIC_PLAN_VALIDATED'&&(!provider.provider_response_id_sha256||provider.service_tier!=='STANDARD'||provider.tool_prompt_tokens!==0)){
       r={...r,status:'ACCOUNTING_UNKNOWN',plan:null,plan_sha256:null};
      }
      if(r.plan!==null)r.plan_sha256=await sha(canonical(r.plan));
     }
     else{r.status='PROVIDER_ERROR';await response.body?.cancel().catch(()=>{});}
    }catch{r={status:'TRANSPORT_UNCERTAIN',usage:emptyUsage(),served_model:null,plan:null,plan_sha256:null};}
    latency=Math.max(0,Math.round(performance.now()-start));
   }
   const {plan,...safe}=r;
   const receipt={version:VERSION,mode:'PUBLIC_SYNTHETIC_ONLY',approval_id:b.approval_id,model,request_sha256:p.request_sha256,payload_sha256:p.payload_sha256,...safe,network_attempted:attempted,http_status:http,latency_ms:latency,reserved_assumed_usd_micros:a.reserved_micros,actual_billed_usd_micros:null,billing_settled:false,source_verified:false,execution_permission:false,ledger_write_permission:false,model_promotion_enabled:false};
   receipt.receipt_sha256=await sha(canonical(receipt));
   // Never persist raw provider body or plan. Return plan only after durable receipt.
   const evidence=bound?{version:'AOS_RECEIPT_EVIDENCE_V110B51',receipt_sha256:receipt.receipt_sha256,...review.context,...provider}:null;
   if(bound)evidence.evidence_sha256=await sha(canonical(evidence));
   const recorded=bound?await rpc('aos_gemini_finish_v110b5',{p_owner:owner,p_approval:b.approval_id,p_receipt:receipt,p_evidence:evidence}):
      await rpc('aos_gemini_finish_v110b',{p_owner:owner,p_approval:b.approval_id,p_receipt:receipt});
   if(recorded!==true)return err('RECEIPT_UNAVAILABLE',503);
   if(blocked)return err('CLAIM_BINDING_BLOCKED',409);
   return json(bound?{receipt,plan,evidence}:{receipt,plan});
  }catch{return err('GATEWAY_BLOCKED',503);}
 };
}
