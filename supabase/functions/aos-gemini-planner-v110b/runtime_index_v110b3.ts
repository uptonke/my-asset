// Candidate disabled-only entrypoint; do not deploy without scoped review.
import {createRuntimeAcceptanceGateway} from './runtime_acceptance_v110b3.mjs';
Deno.serve(createRuntimeAcceptanceGateway((name:string)=>Deno.env.get(name)));
