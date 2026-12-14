// Default deployment candidate is diagnostics-only, compatible with v1 SQL.
// No provider-capable entrypoint is selected implicitly.
import {createRuntimeAcceptanceGateway} from "./runtime_acceptance_v110b3.mjs";
Deno.serve(createRuntimeAcceptanceGateway((name:string)=>Deno.env.get(name)));
