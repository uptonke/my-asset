import assert from 'node:assert/strict';
import {MODULES,METRICS,buildEvidencePreview} from '../assets/js/agent-evidence-v190.mjs';
const anchor='2026-12-05',now='2026-12-11T00:00:00Z';
const p={as_of:anchor,generated_at:'2026-12-06T00:00:00Z',source_version:'test-v1',source_sha256:'a'.repeat(64)};
const f=(id,value,unit=METRICS[id].unit)=>({id,value,unit});
const preview=(r={},s={})=>buildEvidencePreview(r,s,{anchor,now});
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
