import {checkCandidateReport} from '../assets/js/mc-opt-browser-v216.mjs';
let input='';
for await(const chunk of process.stdin)input+=chunk;
try{
 const parent=JSON.parse(input);
 const result=await checkCandidateReport(parent,null,{simulationCount:process.argv.includes('--test-1000')?1000:20000});
 if(result.pathChecks!==216||result.fullMonteCarlo!==false||result.promotion!=='BLOCKED')throw Error('SCOPE');
 console.log('MC_OPT_BROWSER_SAMPLED_PARITY PASS paths=216 full_monte_carlo=false promotion=BLOCKED');
}catch(e){
 const code=/^[A-Z_]+$/.test(e?.message||'')?e.message:'UNCONFIRMED';
 console.log('MC_OPT_BROWSER_SAMPLED_PARITY BLOCKED '+code);
 process.exitCode=1;
}
