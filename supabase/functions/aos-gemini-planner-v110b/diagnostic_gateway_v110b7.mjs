// Post-upgrade diagnostics only. Retains the fixed legacy public prepare fixture.
// No bound provider gateway or admission import; flag=true never selects transport.
import {createRuntimeAcceptanceGateway} from './runtime_acceptance_v110b3.mjs';
export function createBoundDiagnosticGateway(env,fetcher=fetch){
 return createRuntimeAcceptanceGateway(env,fetcher,{bound:true});
}
