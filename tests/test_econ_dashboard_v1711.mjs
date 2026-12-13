import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {verifyResearchDashboard} from '../assets/js/econ-research-dashboard-v1711.mjs';
// Generate the wire payload using the real Python projection, not a parallel JS interpretation.
const py=spawnSync('python',['-c', 'import sys; sys.path.insert(0,"tests"); from test_econometrics_research_governance_v1711 import fixture; from econometrics_research_dashboard_v1711 import project,canonical; v,e=fixture(); print(canonical(project(v,e)).decode())'],{encoding:'utf8'});
assert.equal(py.status,0,py.stderr);
const summary=JSON.parse(py.stdout), raw=py.stdout.trim();
function envelope(text=raw){return {report_id:summary.report_id,recorded_at:'2026-12-13T13:00:00Z',summary_text:text,summary_sha256:createHash('sha256').update(text).digest('hex'),archive_status:'ARCHIVED',receipt_bytes:Buffer.byteLength(text)+512,capacity:{full_limit_bytes:64000000,full_used_bytes:6000,block_bytes:4000,receipt_bytes:1000,legacy_bytes:1000,unique_blocks:3,full_receipts:1,latest_full_new_bytes:5000,index_encoded_saved_bytes:100,monitor_limit_bytes:8000000,monitor_used_before_bytes:0,monitor_receipts_before:0}};}
const d=await verifyResearchDashboard(envelope());
assert.equal(d.summary.registry.count,120);
assert.equal(d.summary.registry.independent_trial_count,null);
assert.equal(d.summary.registry.families[0].status_counts.PARTIAL,120);
assert.equal(d.capacity.monitor_used_bytes,envelope().receipt_bytes);
assert.equal(d.summary.inference_permission,false);
await assert.rejects(()=>verifyResearchDashboard({...envelope(),summary_sha256:'0'.repeat(64)}));
await assert.rejects(()=>verifyResearchDashboard({...envelope(),report_id:'00000000-0000-4000-8000-000000000099'}));
await assert.rejects(()=>verifyResearchDashboard(envelope(JSON.stringify({...summary,inference_permission:true}))));
await assert.rejects(()=>verifyResearchDashboard(envelope(JSON.stringify({...summary,registry:{...summary.registry,independent_trial_count:120}}))));
await assert.rejects(()=>verifyResearchDashboard({...envelope(),archive_status:'ARCHIVE_BLOCKED'}));
const blocked=envelope();blocked.archive_status='ARCHIVE_BLOCKED';blocked.capacity.latest_full_new_bytes=null;
assert.equal((await verifyResearchDashboard(blocked)).archive_status,'ARCHIVE_BLOCKED');
console.log('ECON dashboard Python/Browser wire parity PASS');
