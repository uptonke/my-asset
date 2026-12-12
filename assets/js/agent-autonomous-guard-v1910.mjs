// Compare declared guard with already validated browser-visible modules; no promotion.
const DAY=86400000;
const local=t=>Math.floor((Date.parse(t)+8*3600000)/DAY)*DAY;
const iso=t=>new Date(t).toISOString().slice(0,10);
export function validateAutonomousGuard(g,r,h,detailStatus){
 try{
  if(!g||r.mode!=='DRY_RUN'||r.lane!=='SHADOW'||g.version!=='CRO_AUTONOMOUS_GUARD_V1910'||g.run_id!==r.run_id||g.run_attempt!==r.run_attempt||
     !['manual','workflow_run','schedule'].includes(g.trigger)||g.worker_status!==r.status||g.worker_reason!==r.reason||
     g.research_only!==true||['execution_permission','ranking_permission','ledger_write_permission','pit_permission','provider_permission','automatic_retry_permission'].some(k=>g[k]!==false))return false;
  const t=local(r.started_at),dow=new Date(t).getUTCDay();
  if(!Number.isFinite(t))return false;
  const week=[6,0].includes(dow)?iso(t-(dow===0?DAY:0)):null;
  if(g.slot_date!==week||g.nav_date!==(r.health?.nav_date??null)||(g.trigger!=='manual'&&week===null))return false;
  const fresh=week!==null&&g.nav_date===week&&r.health?.gate==='ELIGIBLE';
  const states={CORE_DETAIL:detailStatus==='VERIFIED',NAV_AUDIT:!!h.nav_sample_audit,NAV_LANES:!!h.nav_research_lanes,CASH_RECONCILIATION:!!h.cash_reconciliation,NAV_REMEDIATION:!!h.nav_remediation,UNCERTAINTY:!!h.stat_uncertainty,DECISION_QUALITY:!!h.decision_quality,PROSPECTIVE:!!h.prospective};
  if(g.fresh_nav!==fresh||!g.module_states||Object.keys(g.module_states).length!==Object.keys(states).length||Object.keys(states).some(k=>g.module_states[k]!==states[k]))return false;
  const status=['FAILED','BLOCKED'].includes(r.status)?'WORKER_FAILED_OR_BLOCKED':r.status!=='PASS'?'WORKER_SKIPPED_OR_WAITING':!fresh?'STALE_OR_OUTSIDE_WINDOW':!Object.values(states).every(Boolean)?'PARTIAL_RESEARCH_RECEIPT':'COMPLETE_RESEARCH_RECEIPT';
  return g.status===status;
 }catch{return false;}
}
