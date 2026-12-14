import {createPlannerGateway} from "./planner.mjs";
import {createProbeAdmission} from "./probe_admission_v110b3.mjs";
import {createRuntimeAcceptanceGateway} from "./runtime_acceptance_v110b3.mjs";
// Candidate entrypoint. Runtime diagnostics use the no-provider handler only
// while explicitly disabled; enabled path cannot bypass the cost admission.
const env=(name:string)=>Deno.env.get(name);
const probe=createPlannerGateway(env,fetch,createProbeAdmission(env));
const diagnostic=createRuntimeAcceptanceGateway(env,fetch);
Deno.serve((req:Request)=>env('AOS_GEMINI_ENABLED')==='false'?diagnostic(req):probe(req));
