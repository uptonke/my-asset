import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {replayEvidence} from '../aos/quant_tool_adapters_v021.mjs';
import {METRICS,buildEvidencePreview} from '../assets/js/agent-evidence-v190.mjs';

const anchor='2026-12-05',decision='2026-12-11T00:00:00Z',now='2026-12-11T01:00:00Z';
const captured='2026-12-10T00:00:00Z',available='2026-12-06T01:00:00Z';
const manifest=()=>({version:'AOS_SYNTHETIC_MANIFEST_V021',mode:'SYNTHETIC_ONLY',owner_scope:'fixture-owner',anchor,
 captured_at:captured,registry:{},provenance:{},available_at:{}});
const add=(m,id,value,version,digest='a',scope={})=>{
 m.registry[id]={id,value,unit:METRICS[id].unit};
 m.provenance[id]={as_of:anchor,generated_at:'2026-12-06T00:00:00Z',source_version:version,source_sha256:digest.repeat(64),...scope};
 m.available_at[id]=available;
 return m;
};
const capital=()=>add(add(manifest(),'PORT_NAV',110,'RECORDED_AUTOMATED_RECONCILED'),'PORT_CASH',0,'RECORDED_AUTOMATED_RECONCILED');
const digest=raw=>createHash('sha256').update(raw,'utf8').digest('hex');
const run=(m,name='get_portfolio_snapshot',ids=['PORT_NAV','PORT_CASH'],a={},ctx={})=>{
 const raw=typeof m==='string'?m:JSON.stringify(m),sha=digest(raw);
 return replayEvidence(name,{tool_version:'AOS_QUANT_TOOL_V020',anchor_date:anchor,decision_at:decision,source_manifest_sha256:sha,metric_ids:ids,...a},
 raw,{approved_names:[name],expected_manifest_sha256:sha,expected_owner_scope:'fixture-owner',now,...ctx});
};
let m=capital(),out=run(m);
assert.equal(out.status,'CANDIDATE_ONLY');
assert.deepEqual(out.rows.map(r=>r.value),[110,0]);
assert.deepEqual(out.rows.map(r=>r.unit),['TWD','TWD']);
for(const k of ['source_verified','owner_authenticated','recompute_performed','live_call_authorized','provider_permission','execution_permission','ledger_write_permission','model_promotion_enabled','formal_inference_permission'])assert.equal(out[k],false);
assert.equal(out.manifest_integrity_verified,true);
assert.ok(!('owner_scope' in out));
const preview=buildEvidencePreview(m.registry,m.provenance,{anchor,now:decision,strict:true});
for(const r of out.rows){
 const p=preview.rows.find(x=>x.id===r.id);
 assert.equal(r.value,p.value);assert.equal(r.basis,p.basis);assert.equal(r.quality,p.quality);
 assert.deepEqual(r.source,{...p.source,available_at:available});
}
out.rows[0].value=999;
assert.equal(run(m).rows[0].value,110);
assert.throws(()=>run(m,undefined,undefined,{}, {approved_names:[]}),/TOOL_NOT_APPROVED/);
assert.throws(()=>run(m,'simulate_scenarios',[],{}, {approved_names:[]}),/TOOL_UNBOUND/);
assert.throws(()=>run(m,'execute_sql',[],{}, {approved_names:[]}),/TOOL_NOT_REGISTERED/);
assert.throws(()=>run(m,undefined,['RET_MWR']),/TOOL_METRIC_SELECTION/);
assert.throws(()=>run(m,undefined,['PORT_NAV','PORT_NAV']),/TOOL_METRIC_SELECTION/);
assert.throws(()=>run(m,undefined,undefined,{owner_id:'other'}),/TOOL_ARGUMENTS/);
assert.throws(()=>run(m,undefined,undefined,{source_manifest_sha256:'b'.repeat(64)}),/TOOL_MANIFEST_BINDING/);
assert.throws(()=>run(m,undefined,undefined,{}, {expected_manifest_sha256:'b'.repeat(64)}),/TOOL_MANIFEST_BINDING/);
assert.throws(()=>run(m,undefined,undefined,{}, {expected_owner_scope:'fixture-other'}),/MANIFEST_OWNER_MISMATCH/);
assert.throws(()=>run({...m,mode:'LIVE'}),/MANIFEST_MODE/);
assert.throws(()=>run({...m,captured_at:'2026-12-12T00:00:00Z'}),/MANIFEST_ASOF_MISMATCH/);
assert.throws(()=>run(m,undefined,undefined,{decision_at:'2026-12-12T00:00:00Z'}),/TOOL_TIME/);
assert.throws(()=>run(JSON.stringify(m)+' '),/MANIFEST_ENCODING/);
assert.throws(()=>run(JSON.stringify(m).replace('"mode":"SYNTHETIC_ONLY"','"mode":"LIVE","mode":"SYNTHETIC_ONLY"')),/MANIFEST_ENCODING/);
assert.throws(()=>run(' '.repeat(262145)),/MANIFEST_SIZE/);
m=capital();m.registry.PORT_CASH.value=111;
assert.equal(run(m,undefined,['PORT_NAV']).rows[0].reason,'CAPITAL_IDENTITY_CONFLICT');
m=capital();m.provenance.PORT_CASH.source_sha256='b'.repeat(64);
assert.equal(run(m,undefined,['PORT_NAV']).rows[0].reason,'DEPENDENT_SOURCE_MISMATCH');
m=capital();delete m.registry.PORT_CASH;delete m.provenance.PORT_CASH;delete m.available_at.PORT_CASH;
out=run(m);assert.equal(out.status,'PARTIAL');assert.equal(out.rows[1].value,null);assert.equal(out.rows[1].status,'UNAVAILABLE');
m=capital();m.registry.PORT_NAV.unit='USD';
assert.equal(run(m).rows[0].reason,'INVALID_FACT');
m=capital();m.provenance.PORT_NAV.source_version='unknown';
assert.equal(run(m).rows[0].reason,'PRODUCER_NOT_BOUND');
m=capital();delete m.available_at.PORT_NAV;
assert.equal(run(m).rows[0].reason,'AVAILABILITY_UNVERIFIED');
m=capital();m.available_at.PORT_NAV='2026-12-11T00:00:00Z';
assert.equal(run(m).rows[0].value,null);
m=capital();m.provenance.PORT_NAV.generated_at='2026-12-06T02:00:00Z';
assert.equal(run(m).rows[0].reason,'AVAILABILITY_UNVERIFIED');
m=capital();m.provenance.PORT_NAV.generated_at='2026-12-05T00:00:00Z';
m.captured_at='2026-12-13T00:00:00Z';
assert.equal(run(m,undefined,['PORT_NAV'],{decision_at:'2026-12-14T00:00:00Z'},{now:'2026-12-14T01:00:00Z'}).rows[0].reason,'STALE_SOURCE');

const seven={sample_start:'2026-11-28',sample_end:anchor};
const bridge=()=>add(add(add(add(capital(),'LEDG_NET_EXTERNAL',5,'LEDGER_EXACT_7D_V1','b',seven),
 'ATTR_NAV_CHANGE',10,'NAV_CHANGE_V476_EXACT_7D','c',seven),
 'ATTR_ACTUAL_PNL',5,'NAV_CHANGE_V476_EXACT_7D','c',seven),
 'ATTR_UNEXPLAINED',0,'NAV_CHANGE_V476_EXACT_7D','c',seven);
m=bridge();out=run(m,'attribute_returns',['ATTR_NAV_CHANGE']);
assert.equal(out.rows[0].value,10);assert.equal(out.rows.length,1);assert.equal(out.rows[0].source.sample_start,'2026-11-28');
delete m.available_at.LEDG_NET_EXTERNAL;
assert.equal(run(m,'attribute_returns',['ATTR_NAV_CHANGE']).rows[0].reason,'DEPENDENCY_UNAVAILABLE');
m=bridge();m.provenance.ATTR_NAV_CHANGE.sample_start='2026-11-27';
assert.equal(run(m,'attribute_returns',['ATTR_NAV_CHANGE']).rows[0].reason,'INTERVAL_MISMATCH');
m=add(manifest(),'EFF_SHARPE',1,'CRO_SERVER_V183_RECOMPUTED','e',{...seven,sample_weeks:2});
assert.equal(run(m,'analyze_performance',['EFF_SHARPE']).rows[0].reason,'PANEL_SCOPE_INVALID');
m=add(manifest(),'OPT_CURRENT_T_ES95',12,'MC_OPT_13W_STUDENT_T_LOSS','d',{sample_weeks:30});
out=run(m,'compare_allocations',['OPT_CURRENT_T_ES95']);
assert.equal(out.rows[0].basis,'MC_OPT_13W_CURRENT_VINTAGE_LOSS');assert.equal(out.rows[0].quality,'REPLAYED_PROXY');
assert.equal(out.rows[0].value,12);assert.equal(out.rows[0].source.sample_weeks,30);
// Exercise every proposed family through the same canonical projection.
for(const [name,id,value,version,scope] of [
 ['get_portfolio_snapshot','PORT_NAV',110,'RECORDED_AUTOMATED_RECONCILED',{}],
 ['analyze_performance','RET_DIETZ',-2,'CRO_SERVER_V183_RECOMPUTED',{...seven,sample_weeks:1}],
 ['attribute_returns','ATTR_BF_ALLOC',-.5,'BF_CAPTURED_PRICE_7D',seven],
 ['estimate_risk','RISK_APPROVED_TE',4,'ACTIVE_RISK_V43_APPROVED_FULL',{statistical_n:26}],
 ['inspect_econometric_models','ECON_BALANCED_WEEKS',40,'ECON_PANEL_COVERAGE',{}],
 ['compare_allocations','OPT_BOUND_SAMPLE_WEEKS',30,'MC_OPT_INPUT_MATCH',{sample_weeks:30}],
 ['check_policy','ALOC_LIMIT_UNKNOWN_COUNT',1,'POLICY_MONITOR_V44',{}],
 ['audit_evidence','AUDT_OPEN_CASE_COUNT',2,'AUDT_CLOSEOUT_V4918',{}],
 ['get_market_context','MKT_COMPASS_SCORE',50,'MARKET_COMPASS_V3',{}],
 ['get_research_history','AGENT_HUMAN_DECISION_COUNT',0,'HUMAN_DECISION_ASOF',{}],
]){
 const fixture=add(manifest(),id,value,version,'a',scope);
 const row=run(fixture,name,[id]).rows[0];
 assert.equal(row.status,'CANDIDATE_ONLY');
 assert.equal(row.value,value);
 assert.equal(row.unit,METRICS[id].unit);
}
m=capital();m.registry.PORT_NAV.value=null;
delete m.available_at.PORT_NAV;
assert.equal(run(m).rows[0].status,'UNAVAILABLE');
m=capital();m.provenance.PORT_NAV.sample_end='2026-12-06';
assert.throws(()=>run(m),/MANIFEST_SAMPLE_DATE/);
m=capital();m.provenance.PORT_NAV.statistical_n=true;
assert.throws(()=>run(m),/MANIFEST_SAMPLE_COUNT/);
m=capital();m.registry.PORT_NAV.extra='untrusted text';
assert.throws(()=>run(m),/MANIFEST_FACT/);
console.log('AOS_QUANT_REPLAY_V021_SYNTHETIC_PASS');
