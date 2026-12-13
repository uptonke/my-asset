import {createPriceSync} from './proxy.mjs';
Deno.serve(createPriceSync((key:string)=>Deno.env.get(key)));
