import postgres from 'npm:postgres@3.4.7';
import { createHandler } from './handler.mjs';

async function deliver(op: string, payload: object | null, id: string) {
  const dsn = Deno.env.get('MUSE_GATEWAY_DSN');
  if (!dsn) throw Error('DISABLED');
  const sql = postgres(dsn, { ssl: 'verify-full', max: 1, prepare: false, connect_timeout: 5 });
  try {
    const [row] = await sql`select morning_private.deliver(${op}, ${payload === null ? null : JSON.stringify(payload)}::text::jsonb, ${id}::uuid) as outcome`;
    return row.outcome;
  } finally {
    await sql.end({ timeout: 2 });
  }
}

Deno.serve(createHandler((name: string) => Deno.env.get(name), deliver,
  (record: object) => console.log(JSON.stringify(record))));
