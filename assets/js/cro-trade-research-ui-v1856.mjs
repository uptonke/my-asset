// Owner-scoped phase B: no direct model call, no write except optional confirmation.
const key=r=>r.revision+'|'+r.candidate_id;
const H=[1,4,13,26,52];
async function uid(client){
 const a=await client.auth.getSession(),id=a.data?.session?.user?.id;
 if(a.error||!id)throw Error('AUTH');return id;
}
export function attachResearch(candidates,runs,confirmations,outcomes){
 const registry=new Map(runs.map(x=>[key(x),x]));
 const confirms=new Map(confirmations.map(x=>[key(x),x]));
 return candidates.map(c=>{
  const r=registry.get(key(c));if(!r)return c;
  const by=new Map(outcomes.filter(x=>key(x)===key(c)).map(x=>[x.horizon_weeks,x]));
  const facts=new Map((r.evidence_rows||[]).map(x=>[x[0],x]));
  const focus=r.ai_status==='PASS'?(r.focus_ids||[]).map(x=>facts.get(x)).filter(Boolean):[];
  return {...c,research:{...r,focus,confirmation:confirms.get(key(c))||null,horizons:H.map(h=>by.get(h)||{horizon_weeks:h,result:{status:'NOT_PUBLISHED'}})},confirmationType:'ACKNOWLEDGED',confirmationNote:''};
 });
}
export async function readTradeResearch(client,observations){
 const owner=await uid(client);
 if(!observations.candidates.length)return observations;
 const revisions=[...new Set(observations.candidates.map(c=>c.revision))];
 const fields=[
 ['cro_trade_research_v1856','revision,candidate_id,registered_at,evidence_rows,model,ai_status,audit_request_id,focus_ids,ai_reason'],
 ['cro_trade_confirmation_v1855','revision,candidate_id,response,note,confirmed_at'],
 ['cro_trade_outcome_v1856','revision,candidate_id,horizon_weeks,published_at,result']];
 const groups=[];
 for(const [table,columns] of fields){
  const r=await client.from(table).select(columns).eq('owner_id',owner).in('revision',revisions).limit(1000);
  if(r.error)throw Error(r.error.code==='42P01'||r.error.code==='PGRST205'?'MIGRATION_REQUIRED':'READ_FAILED');
  if(!Array.isArray(r.data)||r.data.length>=1000)throw Error('READ_LIMIT');
  groups.push(r.data);
 }
 if(await uid(client)!==owner)throw Error('AUTH');
 return {...observations,candidates:attachResearch(observations.candidates,...groups)};
}
export async function confirmTrade(client,c,response,note){
 if(c.invalidated||c.status!=='NEW_LEDGER_OBSERVATION'||!c.research||c.research.confirmation)throw Error('NOT_ELIGIBLE');
 if(!['ACKNOWLEDGED','DISAGREE','REASON_REPORTED'].includes(response)||typeof note!=='string'||Array.from(note).length>2000||response==='REASON_REPORTED'&&!note.trim())throw Error('INVALID_CONFIRMATION');
 const owner=await uid(client);
 const record={owner_id:owner,revision:c.revision,candidate_id:c.candidate_id,response,note:note.trim()};
 const r=await client.from('cro_trade_confirmation_v1855').insert(record).select('owner_id,revision,candidate_id,response,note,confirmed_at').single();
 if(r.error||!r.data||Object.entries(record).some(([k,v])=>r.data[k]!==v)||await uid(client)!==owner)throw Error('CONFIRMATION_UNCONFIRMED');
 return r.data;
}
