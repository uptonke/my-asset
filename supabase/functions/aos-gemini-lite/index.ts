import { createLiteGateway } from './gateway.mjs';

Deno.serve(createLiteGateway((name: string) => Deno.env.get(name)));
