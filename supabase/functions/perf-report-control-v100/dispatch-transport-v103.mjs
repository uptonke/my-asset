// V103 transport for the hard-disabled gateway candidate.
const root='https://api.github.com/repos/uptonke/my-asset/actions';
const workflow=root+'/workflows/update-private-performance-attribution.yml';
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const id=x=>Number.isSafeInteger(x)&&x>0;
export function createOfflineTransport({readToken,dispatchToken,dispatchActor,ownerActor,fetcher}){
 if(typeof fetcher!=='function'||typeof readToken!=='string'||typeof dispatchToken!=='string'||
 !readToken.trim()||!dispatchToken.trim()||readToken===dispatchToken||
 !id(dispatchActor)||!id(ownerActor)||dispatchActor===ownerActor)throw Error('ISOLATION');
 const send=(url,method,token,body)=>fetcher(url,{method,redirect:'error',signal:AbortSignal.timeout(15000),
 headers:{Authorization:'Bearer '+token,Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2026-03-10','Content-Type':'application/json'},
 ...(body===undefined?{}:{body:JSON.stringify(body)})});
 return Object.freeze({
  observe(run){if(!id(run))throw Error('RUN');return send(root+'/runs/'+run,'GET',readToken);},
  listRuns(since=null){
   if(since===null)return send(workflow+'/runs?branch=main&per_page=30','GET',readToken);
   if(typeof since!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(since)||!Number.isFinite(Date.parse(since)))throw Error('SINCE');
   return send(workflow+'/runs?branch=main&event=workflow_dispatch&per_page=100&created='+encodeURIComponent('>='+since),'GET',readToken);
  },
  async repositoryActive(){
   // Conservative repo-wide preflight: includes unrelated main jobs, not just publishers.
   // One result is enough to block. No reliance on an unfiltered first page.
   for(const status of ['queued','in_progress','waiting','pending','requested']){
    const res=await send(root+'/runs?branch=main&status='+status+'&per_page=1','GET',readToken);
    if(!res.ok)throw Error('ACTIVE_LIST');
    const v=await res.json();
    if(!Number.isSafeInteger(v?.total_count)||v.total_count<0||!Array.isArray(v.workflow_runs)
      ||v.workflow_runs.length!==Math.min(1,v.total_count)||v.workflow_runs.some(x=>!id(x?.id)||x.status!==status))throw Error('ACTIVE_LIST_SHAPE');
    if(v.total_count>0)return true;
   }
   return false;
  },
  dispatch(request){if(typeof request!=='string'||!uuid.test(request))throw Error('REQUEST');
   return send(workflow+'/dispatches','POST',dispatchToken,{ref:'main',inputs:{perf_control_request:request}});},
  matchesActor(run){return run?.actor?.id===dispatchActor&&run?.triggering_actor?.id===dispatchActor;}
 });
}
