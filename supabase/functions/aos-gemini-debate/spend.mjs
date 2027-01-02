export async function serviceRpc(env,fetcher,name,args) {
  const service = env('SUPABASE_SERVICE_ROLE_KEY');
  if (!service) return null;
  try {
    const response = await fetcher(env('SUPABASE_URL')+'/rest/v1/rpc/'+name,{
      method:'POST',redirect:'error',signal:AbortSignal.timeout(5000),
      headers:{apikey:service,Authorization:'Bearer '+service,'Content-Type':'application/json'},
      body:JSON.stringify(args),
    });
    return response.ok ? await response.json() : null;
  } catch { return null; }
}

export async function reserve(env,fetcher,day,kind,source,amount,ticket=null) {
  const id=await serviceRpc(env,fetcher,'aos_debate_reserve_v1',{
    p_owner:env('AGENT_OWNER_UID'),p_day:day,p_kind:kind,p_source:source??'SAMPLE',p_amount:amount,p_ticket:ticket
  });
  if (typeof id!=='string' || !/^[1-9][0-9]*$/.test(id))
    return {error:['DAY','MONTH','DUPLICATE','STALE'].includes(id)?'SPEND_'+id:'SPEND_UNAVAILABLE'};
  return {id,finish:(charge,archive=null)=>serviceRpc(env,fetcher,'aos_debate_finish_v1',{
    p_owner:env('AGENT_OWNER_UID'),p_id:id,p_charge:charge,p_archive:archive
  })};
}
