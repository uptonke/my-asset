// AGENT 1.8.6.9: explicit research policy constraint validation on shared browser plan.
import {researchRebalance} from './cro_bound_risk_v183.mjs';
import {pathToFileURL} from 'node:url';
const num=x=>typeof x==='number'&&Number.isFinite(x);
export function policyCandidate(input){
 const {costBps,turnoverCapPct,bufferTickers}=input;
 if(!num(costBps)||costBps<0||costBps>1000||!num(turnoverCapPct)||turnoverCapPct<0||turnoverCapPct>100||
    !Array.isArray(bufferTickers)||bufferTickers.join(',')!=='BOXX,SHY')throw Error('INVALID_POLICY_CONSTRAINTS');
 const result=researchRebalance(input);
 const turnover=Math.max(result.trim_pp,result.add_pp); // half L1 including cash, before fees
 const cost=(result.trim_pp+result.add_pp)*costBps/10000;
 const cashAfterFee=result.after_cash_pct-cost;
 const postNav=100-cost;
 const buffer=result.plan.rows.filter(r=>bufferTickers.includes(r.ticker)).reduce((a,r)=>a+r.postTradeWeightPct,0);
 const bufferAfterFee=postNav>0?100*buffer/postNav:null;
 const cashWeightAfterFee=postNav>0?100*cashAfterFee/postNav:null;
 const eps=1e-7;
 let reason='REBALANCE_EXPLICIT_POLICY_CANDIDATE';
 if(turnover>turnoverCapPct+eps)reason='REBALANCE_TURNOVER_CAP_EXCEEDED';
 else if(cashAfterFee<-eps||postNav<=0)reason='REBALANCE_COST_CASH_DEFICIT';
 else if(bufferAfterFee<input.bufferFloorPct-eps)reason='REBALANCE_BUFFER_FLOOR_BREACH';
 else if(Math.abs(cashWeightAfterFee-input.targetCashPct)>.05)reason='REBALANCE_TARGET_CASH_RESIDUAL';
 // No clipping, resizing or executing a rejected plan.
 return {research_only:true,execution_permission:false,mode:'EXPLICIT_POLICY_CANDIDATE_NOT_BROWSER_STATE',
 status:reason==='REBALANCE_EXPLICIT_POLICY_CANDIDATE'?'CANDIDATE_PASS':'BLOCKED',reason,
 turnover_pct:turnover,gross_cost_pp:cost,post_cost_cash_weight_pct:cashWeightAfterFee,
 post_cost_buffer_weight_pct:bufferAfterFee,plan:result.plan,policy_sha256:input.policy_sha256,
 target_sha256:input.target_sha256,anchor_sha256:input.anchor_sha256};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 let s='';for await(const chunk of process.stdin)s+=chunk;
 try{process.stdout.write(JSON.stringify(policyCandidate(JSON.parse(s))));}catch{process.exitCode=1;}
}
