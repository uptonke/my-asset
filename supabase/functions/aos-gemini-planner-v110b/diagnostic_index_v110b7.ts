// Proposed post-upgrade diagnostic-only entrypoint. Not deployed or authorized.
import {createBoundDiagnosticGateway} from './diagnostic_gateway_v110b7.mjs';
Deno.serve(createBoundDiagnosticGateway((name:string)=>Deno.env.get(name)));
