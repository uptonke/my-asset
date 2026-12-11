// Read-only independent JS checks on source-bound candidate witnesses.
// Does not regenerate NumPy random shocks, solve targets or verify all 20k paths.
const MODELS=['NORMAL_SHRINK','STUDENT_T_SHRINK','JUMP_STRESS'];
const METRICS=['median_return','var95_loss','es95_loss','loss_probability','p95_max_drawdown'];
const IDS=['CURRENT',...['MIN_VARIANCE','ROBUST_MINIMAX_VARIANCE'].flatMap(n=>['0.0','0.01','0.05','0.2'].map(p=>n+':'+p))];
const hash=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const num=v=>typeof v==='number'&&Number.isFinite(v);
const near=(a,b,t=1e-9)=>num(a)&&num(b)&&Math.abs(a-b)<=t+1e-8*Math.max(Math.abs(a),Math.abs(b));
const must=(v,code)=>{if(!v)throw Error(code)};
const sum=a=>a.reduce((x,y)=>x+y,0);
const sameKeys=(a,b)=>a&&b&&JSON.stringify(Object.keys(a).sort())===JSON.stringify(Object.keys(b).sort());
const sameList=(a,b)=>Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&a.every((v,i)=>v===b[i]);
const equalSource=(a,b)=>sameKeys(a,b)&&Object.keys(a).every(k=>a[k]===b[k]);
const round=x=>Number(x.toFixed(10));
function checkFronts(c){
 const pts={};for(const m of [...MODELS,'ALL_MODELS'])pts[m]={};
 const byId=new Map(c.comparison_v212.rows.map(v=>[v.id,v]));
 const base=c.rows[0];
 for(const row of c.rows){
  const v=byId.get(row.id);must(v,'COMPARISON_ROW');
  for(const k of ['annualized_volatility','turnover_oneway','fee_fraction'])must(near(v[k],row[k]),'COMPARISON_BASE');
  must(near(v.volatility_delta_vs_current,row.annualized_volatility-base.annualized_volatility),'COMPARISON_VOL_DELTA');
  let es=[],median=[],all=[row.turnover_oneway,row.annualized_volatility];
  for(const m of MODELS){
   const q=row.risk[m],z=v.models[m];for(const k of METRICS){
    must(near(q[k],z[k])&&near(q[k]-base.risk[m][k],z.delta_vs_current[k]),'COMPARISON_METRIC');
   }
   es.push(q.es95_loss);median.push(q.median_return);
   pts[m][row.id]=[-q.median_return,q.es95_loss,row.turnover_oneway,row.annualized_volatility].map(round);
   all.push(-q.median_return,q.es95_loss);
  }
  must(near(v.worst_es95_loss,Math.max(...es))&&near(v.lowest_median_return,Math.min(...median)),'COMPARISON_EXTREMA');
  must(v.es95_improved_model_count===MODELS.filter(m=>row.risk[m].es95_loss-base.risk[m].es95_loss< -1e-10).length&&v.median_improved_model_count===MODELS.filter(m=>row.risk[m].median_return-base.risk[m].median_return>1e-10).length,'COMPARISON_COUNTS');
  pts.ALL_MODELS[row.id]=all.map(round);
 }
 for(const [m,p] of Object.entries(pts)){
  const front=[];
  for(const id of IDS){
   const x=p[id],dom=IDS.filter(j=>j!==id&&p[j].every((y,i)=>y<=x[i])&&p[j].some((y,i)=>y<x[i]));
   must(sameList(byId.get(id).dominated_by[m],dom),'PARETO_DOMINANCE');
   must(byId.get(id).pareto_models.includes(m)===!dom.length,'PARETO_STATUS');
   if(!dom.length)front.push(id);
  }
  must(sameList(c.comparison_v212.frontiers[m],front),'PARETO_FRONT');
 }
}
function checkPairs(c){
 const d=c.diagnostics_v214b;must(d?.status==='DESCRIPTIVE_ONLY'&&d.near_oneway_tolerance===1e-6&&d.cap_tolerance===1e-7&&d.pairs?.length===36&&d.rows?.length===9,'DIAGNOSTICS_MISSING');
 let k=0,n=0;const unique=new Set();
 for(let i=0;i<c.rows.length;i++){
  const a=c.rows[i];unique.add(JSON.stringify(a.weights));
  const dr=d.rows[i];must(dr.id===a.id&&dr.executed_cap_near===(Math.abs(a.turnover_oneway-c.turnover_cap_oneway)<=d.cap_tolerance)&&dr.execution_cap_adjusted===a.cap_adjusted,'DIAGNOSTICS_CAP');
  for(let j=i+1;j<c.rows.length;j++){
   const b=c.rows[j],p=d.pairs[k++],delta=a.weights.map((v,l)=>Math.abs(v-b.weights[l])),distance=sum(delta)/2;
   const close=distance<=d.near_oneway_tolerance;
   must(p.a===a.id&&p.b===b.id&&near(p.oneway_distance,distance,1e-12)&&near(p.max_weight_delta,Math.max(...delta),1e-12)&&p.exact===delta.every(v=>v===0)&&p.near===close,'DIAGNOSTICS_PAIR');
   n+=Number(close);
  }
 }
 must(d.exact_unique_weight_count===unique.size&&d.near_pair_count===n,'DIAGNOSTICS_COUNT');
}
export async function checkCandidateReport(parent,health=null,{simulationCount=20000}={}){
 const o=parent?.mc_optimizer_research,c=o?.candidate_evidence_v211,w=c?.browser_witness_v216;
 must(c?.status==='RESEARCH_ONLY'&&c.version==='MC OPT 2.1.1'&&c.research_only===true&&c.promotion==='BLOCKED'&&['execution_permission','trade_signal_enabled','optimizer_permission'].every(k=>c[k]===false),'CANDIDATE_GOVERNANCE');
 must(c.source?.status==='MATCHED'&&c.source.as_of===parent.nav_as_of&&o.as_of===parent.nav_as_of&&equalSource(c.source,o.source_binding)&&c.source.input_sha256===o.input_sha256&&hash(c.source.input_sha256)&&hash(c.source.panel_sha256)&&hash(c.result_sha256),'CANDIDATE_SOURCE');
 must(sameList(c.rows?.map(v=>v.id),IDS)&&sameList(c.assets,o.assets)&&c.assets.length>0&&c.assets.length<=100&&c.cash_index===c.assets.length&&c.horizon_weeks===13&&c.simulation_count===simulationCount&&c.cost_per_side===.0025&&c.turnover_cap_oneway===.10,'CANDIDATE_SHAPE');
 must(w&&hash(w.sha256)&&typeof w.payload==='string'&&w.payload.length<=2000000,'WITNESS_UNAVAILABLE');
 const digest=Array.from(new Uint8Array(await globalThis.crypto.subtle.digest('SHA-256',new TextEncoder().encode(w.payload)))).map(x=>x.toString(16).padStart(2,'0')).join('');
 must(digest===w.sha256,'WITNESS_HASH');
 const p=JSON.parse(w.payload),n=c.assets.length,base=c.rows[0];
 must(p.version==='MC_OPT_BROWSER_WITNESS_V216'&&equalSource(p.source,c.source)&&sameList(p.assets,c.assets)&&sameList(p.candidate_ids,IDS),'WITNESS_SOURCE');
 must(p.covariance?.length===n&&p.covariance.every((v,i)=>v.length===n&&v.every((x,j)=>num(x)&&near(x,p.covariance[j]?.[i]))),'WITNESS_COVARIANCE');
 for(const v of c.rows){
  must(v.weights?.length===n+1&&v.weights.every(x=>num(x)&&x>=0)&&near(sum(v.weights),1)&&near(v.weights[n],base.weights[n]),'WEIGHT_CONSTRAINT');
  const t=sum(v.weights.slice(0,n).map((x,i)=>Math.abs((1-v.fee_fraction)*x-base.weights[i])))/2;
  must(near(t,v.turnover_oneway)&&t<=c.turnover_cap_oneway+1e-9&&near(2*c.cost_per_side*t,v.fee_fraction)&&v.fee_fraction>=0&&v.fee_fraction<1,'COST_CLOSURE');
  must(v.weights.slice(0,n).every((x,i)=>x<=Math.max(.2,base.weights[i])+1e-7),'CONCENTRATION');
  const variance=sum(v.weights.slice(0,n).map((x,i)=>x*sum(v.weights.slice(0,n).map((y,j)=>y*p.covariance[i][j]))));
  must(near(Math.sqrt(52*variance),v.annualized_volatility),'VOLATILITY');
 }
 let pathChecks=0;
 for(const m of MODELS){
  const a=p.models?.[m],indices=Array.from({length:8},(_,i)=>Math.floor(i*(simulationCount-1)/7));
  must(a&&sameList(a.indices,indices)&&a.gross?.length===13&&a.gross.every(step=>step.length===8&&step.every(x=>x.length===n&&x.every(z=>num(z)&&z>0)))&&a.terminal?.length===8&&a.drawdown?.length===8&&a.terminal.every(x=>x.length===9)&&a.drawdown.every(x=>x.length===9),'PATH_SHAPE');
  for(let k=0;k<8;k++)for(let j=0;j<9;j++){
   const v=c.rows[j];let wealth=1-v.fee_fraction,peak=1,dd=1-wealth;
   for(const step of a.gross){
    wealth*=v.weights[n]+sum(v.weights.slice(0,n).map((x,i)=>x*step[k][i]));
    must(num(wealth)&&wealth>0,'PATH_WEALTH');
    peak=Math.max(peak,wealth);dd=Math.max(dd,1-wealth/peak);
   }
   must(near(wealth-1,a.terminal[k][j])&&near(dd,a.drawdown[k][j]),'PATH_NUMERIC');
   pathChecks++;
  }
 }
 must(c.comparison_v212?.status==='DESCRIPTIVE_ONLY'&&sameList(c.comparison_v212.rows?.map(v=>v.id),IDS),'COMPARISON_MISSING');
 checkFronts(c);checkPairs(c);
 const receipt=health?.policy_mc_candidates?.MC_ALLOC_PENALTY_SHADOW;
 const receiptMatch=health?.nav_date===parent.nav_as_of&&receipt?.status==='RESEARCH_ONLY'&&receipt?.reason==='OPTIMIZER_PENALTY_REPLAY_MATCH'&&hash(receipt.result_sha256)&&receipt.result_sha256===c.result_sha256&&(!receipt.input_sha256||receipt.input_sha256===c.source.input_sha256);
 return {status:'SAMPLED_PARITY_PASS',nav:parent.nav_as_of,resultHash:c.result_sha256,witnessHash:w.sha256,pathChecks,receiptMatch,fullMonteCarlo:false,promotion:'BLOCKED'};
}
