// Generic offline DEV attestation evaluator. Not an AGENT or production release gate.
const LEVELS=['CI','INTEGRATION','PRODUCTION'];
const STATES=['PASS','FAIL','PENDING','SKIPPED'];
const sha=x=>typeof x==='string'&&/^[0-9a-f]{40}$/.test(x);
const id=x=>typeof x==='string'&&/^[a-z][a-z0-9_-]{0,63}$/.test(x);
const ref=x=>typeof x==='string'&&x.trim().length>0&&x.length<=500;
const object=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const exact=(x,required,optional=[])=>object(x)&&required.every(k=>Object.hasOwn(x,k))&&Object.keys(x).every(k=>required.includes(k)||optional.includes(k));
const invalid=code=>{throw new Error(code);};

export function evaluateVerification(plan,observations){
  if(!exact(plan,['target','gates'])||!sha(plan.target)||!Array.isArray(plan.gates)||!plan.gates.length||!Array.isArray(observations))invalid('INVALID_PLAN');
  const gates=new Map();
  for(const g of plan.gates){
    if(!exact(g,['id','level'])||!id(g.id)||!LEVELS.includes(g.level)||gates.has(g.id))invalid('INVALID_GATE');
    gates.set(g.id,g.level);
  }
  const required=new Set(gates.values());
  if(!required.has('CI')||(required.has('PRODUCTION')&&!required.has('INTEGRATION')))invalid('INCOMPLETE_LEVEL_PLAN');
  const seen=new Map();
  for(const o of observations){
    if(!exact(o,['id','target','status','reference','reviewed'],['exception'])||!gates.has(o.id)||seen.has(o.id)||!sha(o.target)||!STATES.includes(o.status)||typeof o.reference!=='string'||o.reference.length>500||typeof o.reviewed!=='boolean')invalid('INVALID_OBSERVATION');
    if(Object.hasOwn(o,'exception')){
      const e=o.exception;
      if(!exact(e,['target','gate','approval_ref','owner_approved'])||!sha(e.target)||!id(e.gate)||typeof e.approval_ref!=='string'||e.approval_ref.length>500||typeof e.owner_approved!=='boolean')invalid('INVALID_EXCEPTION');
    }
    seen.set(o.id,o);
  }
  const rows=[];
  for(const [key,level] of gates){
    const o=seen.get(key);
    let status='PENDING',reason='MISSING_EVIDENCE',exception=false;
    if(o){
      if(o.target!==plan.target)reason='TARGET_MISMATCH';
      else if(o.status==='FAIL'){status='FAIL';reason='REPORTED_FAILURE';}
      else if(o.status==='PASS'&&o.reviewed&&ref(o.reference)){status='PASS';reason='REVIEWED_ATTESTATION';}
      else {
        reason=o.status==='PASS'?'UNREVIEWED_OR_MISSING_REFERENCE':o.status;
        const e=o.exception;
        exception=['PENDING','SKIPPED'].includes(o.status)&&!!e&&e.target===plan.target&&e.gate===key&&e.owner_approved===true&&ref(e.approval_ref);
      }
    }
    rows.push({id:key,level,status,reason,exception});
  }
  const failed=rows.some(r=>r.status==='FAIL');
  const pending=rows.filter(r=>r.status==='PENDING');
  const strict_status=failed?'BLOCKED':pending.length?'PENDING':'PASS';
  const conditional_status=failed?'BLOCKED':!pending.length?'PASS':pending.every(r=>r.exception)?'ACCEPTED_EXCEPTION':'PENDING';
  let verified_level=null;
  for(const level of LEVELS){
    if(!required.has(level))break;
    if(rows.some(r=>r.level===level&&r.status!=='PASS'))break;
    verified_level=level+'_PASS';
  }
  return {target:plan.target,strict_status,conditional_status,verified_level,gates:rows,
    evidence_basis:'REVIEWED_ATTESTATION_ONLY',release_authorized:false,execution_permission:false};
}
