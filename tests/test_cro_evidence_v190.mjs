import assert from 'node:assert/strict';
import {MODULES,METRICS,buildEvidencePreview} from '../assets/js/agent-evidence-v190.mjs';
const anchor='2026-12-05',now='2026-12-11T00:00:00Z';
const p={as_of:anchor,generated_at:'2026-12-06T00:00:00Z',source_version:'test-v1',source_sha256:'a'.repeat(64)};
const f=(id,value,unit=METRICS[id].unit)=>({id,value,unit});
const preview=(r={},s={})=>buildEvidencePreview(r,s,{anchor,now,strict:false});
const get=(x,id)=>x.rows.find(r=>r.id===id);
assert.equal(MODULES.length,14);
assert.equal(new Set(MODULES).size,14);
let x=preview({RET_DIETZ:f('RET_DIETZ',0),EFF_PSR:f('EFF_PSR',34),UNKNOWN:{value:99}},{RET_DIETZ:p,EFF_PSR:p});
assert.equal(get(x,'RET_DIETZ').value,0);
assert.equal(get(x,'RET_DIETZ').status,'CANDIDATE_ONLY');
assert.equal(x.coverage.length,14);
assert.equal(x.coverage.find(r=>r.module==='PERF').candidates,2);
assert.equal(x.coverage.find(r=>r.module==='ATTR').status,'NO_CANDIDATE');
assert.ok(x.coverage.every(r=>r.registered>0));
assert.equal(get(x,'UNKNOWN'),undefined);
assert.equal(get(x,'PORT_NAV').status,'UNAVAILABLE');
assert.deepEqual(x.ranking_rows,[]);
assert.equal(x.execution_permission,false);
assert.equal(x.research_only,true);
assert(Object.isFrozen(x.rows));
assert(Object.isFrozen(get(x,'RET_DIETZ').source));
for(const [fact,source,reason] of [
 [f('RET_DIETZ',NaN),p,'INVALID_FACT'],
 [f('RET_DIETZ',2,'pp'),p,'INVALID_FACT'],
 [f('RET_DIETZ','2'),p,'INVALID_FACT'],
 [f('RET_DIETZ',-101),p,'INVALID_FACT'],
 [f('RET_DIETZ',2),null,'SOURCE_DATE_UNAVAILABLE'],
 [f('RET_DIETZ',2),{...p,as_of:'2026-12-04'},'ANCHOR_MISMATCH'],
 [f('RET_DIETZ',2),{...p,generated_at:'2026-12-12T00:00:00Z'},'FUTURE_SOURCE'],
 [f('RET_DIETZ',2),{...p,generated_at:'2026-12-04T00:00:00Z'},'SOURCE_BEFORE_ANCHOR'],
 [f('RET_DIETZ',2),{...p,source_sha256:'unverified'},'SOURCE_DIGEST_UNAVAILABLE'],
 [f('RET_DIETZ',2),{...p,source_version:'raw prompt!'},'SOURCE_VERSION_UNAVAILABLE']
]){
 const row=get(preview({RET_DIETZ:fact},{RET_DIETZ:source}),'RET_DIETZ');
 assert.equal(row.reason,reason);assert.equal(row.value,null);assert.equal(row.source,null);
}
assert.equal(get(preview({REB_TRIM:f('REB_TRIM',1.5)},{REB_TRIM:p}),'REB_TRIM').status,'BLOCKED');
assert.equal(get(preview({EFF_PSR:f('EFF_PSR',101)},{EFF_PSR:p}),'EFF_PSR').status,'BLOCKED');
assert.equal(get(preview(),'EFF_PSR').status,'UNAVAILABLE');
assert.equal(get(buildEvidencePreview({RET_DIETZ:f('RET_DIETZ',2)},{RET_DIETZ:p},{anchor,now:'2026-12-15T00:00:00Z'}),'RET_DIETZ').reason,'STALE_SOURCE');
assert.throws(()=>buildEvidencePreview({}, {},{anchor:'2026-02-30',now}),/INVALID_CONTEXT/);
assert.throws(()=>buildEvidencePreview({}, {},{anchor,now:'2026-12-11T24:00:00Z'}),/INVALID_CONTEXT/);
console.log('AGENT evidence foundation synthetic cases PASS');

assert.equal(Object.keys(METRICS).length,62);
const prod=(registry,provenance)=>buildEvidencePreview(registry,provenance,{anchor,now});
const source=(version,digest='a',scope={})=>({...p,source_version:version,source_sha256:digest.repeat(64),...scope});
const seven={sample_start:'2026-11-28',sample_end:anchor};
const snap=source('RECORDED_AUTOMATED_RECONCILED');
const ledger=source('LEDGER_EXACT_7D_V1','b',seven);
const attr=source('NAV_CHANGE_V476_EXACT_7D','c',seven);
const rr={PORT_NAV:f('PORT_NAV',110),PORT_CASH:f('PORT_CASH',20),LEDG_NET_EXTERNAL:f('LEDG_NET_EXTERNAL',5),ATTR_NAV_CHANGE:f('ATTR_NAV_CHANGE',10),ATTR_ACTUAL_PNL:f('ATTR_ACTUAL_PNL',5),ATTR_UNEXPLAINED:f('ATTR_UNEXPLAINED',0)};
const pp={PORT_NAV:snap,PORT_CASH:snap,LEDG_NET_EXTERNAL:ledger,ATTR_NAV_CHANGE:attr,ATTR_ACTUAL_PNL:attr,ATTR_UNEXPLAINED:attr};
assert.equal(get(prod(rr,pp),'ATTR_NAV_CHANGE').status,'CANDIDATE_ONLY');
assert.equal(get(prod(rr,pp),'ATTR_ACTUAL_PNL').quality,'REPORT_BOUND_RESEARCH');
assert.equal(get(prod(rr,{...pp,ATTR_ACTUAL_PNL:{...attr,sample_start:'2026-11-27'}}),'ATTR_ACTUAL_PNL').reason,'INTERVAL_MISMATCH');
assert.equal(get(prod({...rr,ATTR_ACTUAL_PNL:f('ATTR_ACTUAL_PNL',6)},pp),'ATTR_NAV_CHANGE').reason,'NAV_FLOW_IDENTITY_CONFLICT');
assert.equal(get(prod(rr,{...pp,ATTR_ACTUAL_PNL:source('NAV_CHANGE_V476_EXACT_7D','d',seven)}),'ATTR_NAV_CHANGE').reason,'DEPENDENT_SOURCE_MISMATCH');
assert.equal(get(prod({...rr,PORT_CASH:f('PORT_CASH',111)},pp),'PORT_NAV').reason,'CAPITAL_IDENTITY_CONFLICT');
assert.equal(get(prod({PORT_NAV:f('PORT_NAV',110)},{PORT_NAV:p}),'PORT_NAV').reason,'PRODUCER_NOT_BOUND');
assert.equal(get(prod({EFF_SHARPE:f('EFF_SHARPE',1)},{EFF_SHARPE:source('CRO_SERVER_V183_RECOMPUTED','e',{...seven,sample_weeks:2})}),'EFF_SHARPE').reason,'PANEL_SCOPE_INVALID');
assert.equal(prod(rr,pp).dependency_families.length,3);
assert.deepEqual(prod(rr,pp).ranking_rows,[]);
console.log('AGENT strict source/basis, dependent-family and conflict gates PASS');
