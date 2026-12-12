import {createNavCapture} from './proxy.mjs';
Deno.serve(createNavCapture((key:string)=>Deno.env.get(key)));
