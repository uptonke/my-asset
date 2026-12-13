import {createPriceDemand} from './proxy.mjs';
Deno.serve(createPriceDemand((key:string)=>Deno.env.get(key)));
