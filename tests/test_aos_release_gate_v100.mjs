import assert from 'node:assert/strict';
import {evaluatePreviewRelease,previewRequiredGates} from '../scripts/aos_release_gate_v100.mjs';
const target='a'.repeat(40);
const rows=previewRequiredGates().map(g=>({id:g.id,target,status:'PASS',reference:'synthetic-test-only',reviewed:true}));
let r=evaluatePreviewRelease(target,[]);
assert.equal(r.strict_status,'PENDING');
assert.equal(r.gates.length,7);
r=evaluatePreviewRelease(target,rows);
assert.equal(r.strict_status,'PASS');
assert.equal(r.ready_for_owner_review,true);
assert.equal(r.live_research_status,'NOT_ADMITTED');
for(const k of ['release_authorized','execution_permission','provider_permission','ledger_write_permission','model_promotion_enabled','multi_agent_authorized'])assert.equal(r[k],false);
const variants=[
 rows.slice(0,-1),
 rows.map((x,i)=>i===0?{...x,target:'b'.repeat(40)}:x),
 rows.map((x,i)=>i===0?{...x,reviewed:false}:x),
 rows.map((x,i)=>i===0?{...x,status:'SKIPPED'}:x),
];
for(const v of variants)assert.equal(evaluatePreviewRelease(target,v).strict_status,'PENDING');
r=evaluatePreviewRelease(target,rows.map((x,i)=>i===0?{...x,status:'FAIL',reviewed:false}:x));
assert.equal(r.strict_status,'BLOCKED');
assert.equal(r.ready_for_owner_review,false);
assert.throws(()=>evaluatePreviewRelease(target,[...rows,rows[0]]));
assert.throws(()=>evaluatePreviewRelease(target,[{...rows[0],exception:{}}]),/AOS_NO_EXCEPTION/);
assert.throws(()=>evaluatePreviewRelease(target,[{...rows[0],id:'invented'}]));
const g=previewRequiredGates();g.pop();
assert.equal(previewRequiredGates().length,7);
console.log('AOS_V100_PREVIEW_GATE_SYNTHETIC_PASS');
