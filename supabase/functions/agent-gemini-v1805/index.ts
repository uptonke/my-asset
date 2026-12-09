import {createGeminiProxy} from "./proxy.mjs";
Deno.serve(createGeminiProxy((name: string)=>Deno.env.get(name)));
