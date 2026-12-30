import { createDebateGateway } from './gateway.mjs';

Deno.serve(createDebateGateway((name: string) => Deno.env.get(name)));
