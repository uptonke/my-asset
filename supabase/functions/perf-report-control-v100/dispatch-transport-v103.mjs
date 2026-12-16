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
  dispatch(request){if(typeof request!=='string'||!uuid.test(request))throw Error('REQUEST');
   return send(workflow+'/dispatches','POST',dispatchToken,{ref:'main',inputs:{perf_control_request:request}});},
  matchesActor(run){return run?.actor?.id===dispatchActor&&run?.triggering_actor?.id===dispatchActor;}
 });
}
