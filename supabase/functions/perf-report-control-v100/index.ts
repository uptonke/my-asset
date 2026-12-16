import {createPerfControlV110} from './proxy-v102.mjs';
// Hard-disabled: no offline fixture option in deployed entry.
Deno.serve(createPerfControlV110((key:string)=>Deno.env.get(key)));
