import {createPerfControlV112} from './proxy-v102.mjs';
// Hard-disabled: no offline fixture option in deployed entry.
Deno.serve(createPerfControlV112((key:string)=>Deno.env.get(key)));
