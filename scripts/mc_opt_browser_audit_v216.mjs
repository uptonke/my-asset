import {checkCandidateReport} from '../assets/js/mc-opt-browser-v216.mjs';
let input='';
for await(const chunk of process.stdin)input+=chunk;
try{
 const parent=JSON.parse(input);
 const result=await checkCandidateReport(parent,null,{simulationCount:process.argv.includes('--test-1000')?1000:20000});
 if(result.pathChecks!==216||result.fullMonteCarlo!==false||result.promotion!=='BLOCKED')throw Error('SCOPE');

 if(process.argv.includes('--test-1000')){
  const o=parent.mc_optimizer_research,c=o.candidate_evidence_v211;
  const h={nav_date:parent.nav_as_of,policy_mc_candidates:{MC_ALLOC_PENALTY_SHADOW:{status:'RESEARCH_ONLY',reason:'OPTIMIZER_PENALTY_REPLAY_MATCH',result_sha256:c.result_sha256,input_sha256:o.input_sha256}}};
  const options={simulationCount:1000};
  if(!(await checkCandidateReport(parent,h,options)).receiptMatch)throw Error('TEST_RECEIPT_MATCH');
  h.policy_mc_candidates.MC_ALLOC_PENALTY_SHADOW.result_sha256='f'.repeat(64);
  if((await checkCandidateReport(parent,h,options)).receiptMatch)throw Error('TEST_STALE_RECEIPT');
  async function reject(mutator){
   const q=structuredClone(parent);mutator(q);
   let rejected=false;try{await checkCandidateReport(q,null,options)}catch{rejected=true}
   if(!rejected)throw Error('TEST_MUTATION_ACCEPTED');
  }
  await reject(q=>{q.nav_as_of='2099-01-01'});
  await reject(q=>{q.mc_optimizer_research.candidate_evidence_v211.rows[1].fee_fraction+=.001});
  await reject(q=>{q.mc_optimizer_research.candidate_evidence_v211.comparison_v212.rows[1].models.NORMAL_SHRINK.delta_vs_current.es95_loss+=.001});
  await reject(q=>{q.mc_optimizer_research.candidate_evidence_v211.diagnostics_v214b.pairs[0].oneway_distance+=.001});
 }
 console.log('MC_OPT_BROWSER_SAMPLED_PARITY PASS paths=216 full_monte_carlo=false promotion=BLOCKED');
}catch(e){
 const code=/^[A-Z_]+$/.test(e?.message||'')?e.message:'UNCONFIRMED';
 console.log('MC_OPT_BROWSER_SAMPLED_PARITY BLOCKED '+code);
 process.exitCode=1;
}
