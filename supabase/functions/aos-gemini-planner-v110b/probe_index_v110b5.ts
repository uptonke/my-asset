// Not the default entrypoint. No production deployment authorized by this file.
import {createBoundGateway} from "./bound_gateway_v110b5.mjs";
Deno.serve(createBoundGateway((name:string)=>Deno.env.get(name)));
