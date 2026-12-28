import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const src = readFileSync('assets/js/src/app.bundle.source.js', 'utf8');
const parse = new Function(src.slice(src.indexOf('function dailyView('), src.indexOf('const cloudDaily = ref(')) + 'return dailyView;')();
const day = '2026-12-28';
const report = '個人研究日報｜2026-12-28（臺北）\n合成測試';
const row = { day, report, status: 'DELIVERED' };

test('daily reader labels missing, prior and partial attempts', () => {
  assert.match(parse(null, day).label, /尚無/);
  assert.equal(parse(row, day).body, report);
  assert.match(parse(row, '2026-12-29').label, /非今日/);
  assert.match(parse({ ...row, status: 'PARTIAL' }, day).label, /晨報/);
  assert.match(parse({ day, report: null, status: 'UNAVAILABLE' }, day).label, /行情/);
});

test('daily reader rejects invalid dates, incoherent content and unknown fields', () => {
  for (const change of [{ day: '2026-12-29' }, { day: '2026-02-30' }, { report: null },
    { report: 'wrong' }, { status: 'DENIED' }, { status: 'RUNNING' }, { ticket: 'hidden' }])
    assert.throws(() => parse({ ...row, ...change }, day));
});

test('account change clears displayed report and invalidates pending delivery', async () => {
  let change, resolve;
  const session = { user: { id: 'owner' } };
  const supabase = {
    auth: {
      getSession: async () => ({ data: { session } }),
      onAuthStateChange(fn) { change = fn; },
    },
    rpc: () => ({ abortSignal: async () => ({ data: row }) }),
  };
  const setup = new Function('supabase', 'window', `
    const ref = value => ({ value }), onMounted = fn => fn(), watch = () => {}, onUnmounted = () => {};
    const currentTab = ref('agent'), agentSection = ref('review'), isLoggedIn = ref(true),
      cloudHydrated = ref(true), performanceAttribution = ref(null), cloudWriteBaseline = { uid: 'owner' };
    ${src.slice(src.indexOf('class CroError'),src.indexOf('async function croBounded('))}
    ${src.slice(src.indexOf('async function croBounded('),src.indexOf('\n}', src.indexOf('async function croBounded('))+2)}
    ${src.slice(src.indexOf('function dailyView('),src.indexOf('function quantSnapshot('))}
    return { readDaily, cloudDaily };
  `);
  const reader = setup(supabase, new EventTarget());
  const data = { ...row, day: '2025-01-02', report: report.replace(day, '2025-01-02') };
  supabase.rpc = () => ({ abortSignal: async () => ({ data }) });
  await reader.readDaily();
  assert.equal(reader.cloudDaily.value.body, data.report);
  change('SIGNED_OUT', null);
  assert.equal(reader.cloudDaily.value, null);
  let started;
  const ready = new Promise(done => { started = done; });
  supabase.rpc = () => ({ abortSignal: () => new Promise(done => { resolve = done; started(); }) });
  const pending = reader.readDaily();
  await ready;
  change('SIGNED_IN', { user: { id: 'other' } });
  resolve({ data });
  await pending;
  assert.equal(reader.cloudDaily.value, null);
});
