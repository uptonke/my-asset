import { createPanel } from './gateway.mjs';

Deno.serve(createPanel((name: string) => Deno.env.get(name)));
