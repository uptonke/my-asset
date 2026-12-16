import {createPerfControlV111} from './proxy-v102.mjs';
// Hard-disabled: no offline fixture option in deployed entry.
Deno.serve(createPerfControlV111((key:string)=>Deno.env.get(key)));
