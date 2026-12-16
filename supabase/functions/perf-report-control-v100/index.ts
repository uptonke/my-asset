import {createPerfControl} from './proxy.mjs';
Deno.serve(createPerfControl((key:string)=>Deno.env.get(key)));
