// AGENT 1.8.6.9: explicit research policy constraint validation on shared browser plan.
import {researchRebalance} from './cro_bound_risk_v183.mjs';
import {pathToFileURL} from 'node:url';
import {evaluatePolicyPlan} from '../assets/js/cro-research-preview-v18612.mjs';
export function policyCandidate(input){return evaluatePolicyPlan(input,researchRebalance(input));}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 let s='';for await(const chunk of process.stdin)s+=chunk;
 try{process.stdout.write(JSON.stringify(policyCandidate(JSON.parse(s))));}catch{process.exitCode=1;}
}
