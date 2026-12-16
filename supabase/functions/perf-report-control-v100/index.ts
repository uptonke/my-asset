import {createPerfControlV102} from './proxy-v102.mjs';
// V102 remains disabled until H02-H04 architecture review and explicit deployment approval.
Deno.serve(createPerfControlV102((key:string)=>Deno.env.get(key)));
