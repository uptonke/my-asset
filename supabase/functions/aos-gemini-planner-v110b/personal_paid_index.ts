// Candidate only. Default pins null; no provider deployment authorized.
import {createPersonalPaidGateway} from './personal_paid_gateway.mjs';
Deno.serve(createPersonalPaidGateway((name:string)=>Deno.env.get(name)));
