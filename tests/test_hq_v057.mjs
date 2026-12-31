import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { cloudState } from '../assets/hq/macro.mjs';
import { createHandler } from '../supabase/functions/muse-brief/handler.mjs';
import { checkWindow, museSender } from '../aos/morning_delivery.mjs';

const now = Date.parse('2026-12-27T01:15:00Z');
const row = { version: 'AOS_MACRO_BRIEF_V1', date: '2026-12-27', at: now, count: 1,
  headline: '合成晨報', limited: false };

test('HQ distinguishes no delivery, dated expiry, current, and read failure', () => {
  assert.equal(cloudState(null, now).label, '今日晨報未交付');
  assert.match(cloudState({ expired: '2026-12-26' }, now).label, /今日晨報未交付.*過期.*2026-12-26/);
  assert.equal(cloudState({ expired: row.date }, now), null);
  assert.equal(cloudState(false, now), null);
  assert.equal(cloudState({ ...row, body: 'private' }, now), null);
  assert.equal(cloudState(row, now).live, false);
  assert.match(cloudState(row, now).label, /已交付/);
  assert.match(cloudState(row, now + 86400000).label, /過期.*2026-12-27/);
});

test('Muse and repair credentials have separate verbs and failures leave no payload in logs', async t => {
  t.mock.method(Date, 'now', () => now);
  const logs = [], calls = [];
  const publish = 'a'.repeat(64), recovery = 'b'.repeat(64);
  const handle = createHandler(key => key === 'MUSE_PUBLISH_TOKEN' ? publish : recovery, async (op, body) => {
    calls.push([op, body]);
    if (op === 'repair') throw Error('private');
    return op === 'check' ? 'MISSING' : 'STORED';
  }, record => logs.push(record));
  const send = (op, token, data) => handle(new Request('https://example.test/' + op, {
    method: 'POST', headers: { 'x-muse-token': token, 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }));
  assert.equal((await send('publish', recovery, row)).status, 403);
  assert.equal((await send('check', publish, null)).status, 403);
  assert.equal((await send('publish', publish, { ...row, body: 'private' })).status, 400);
  assert.equal(calls.length, 0);
  assert.equal((await send('publish', publish, row)).status, 200);
  assert.equal((await send('repair', recovery, row)).status, 503);
  assert.equal(logs.length, 5);
  assert.doesNotMatch(JSON.stringify(logs), /private|合成晨報|[ab]{64}/);

  // Hardening checks: reject query strings, unexpected path prefixes, duplicate JSON keys, oversized body; accept charset.
  const rawPost = (path, body, ct = 'application/json') => handle(new Request('https://example.test' + path, {
    method: 'POST', headers: { 'x-muse-token': publish, 'Content-Type': ct }, body,
  }));
  assert.equal((await rawPost('/publish?x=1', JSON.stringify(row))).status, 405);
  assert.equal((await rawPost('/extra/publish', JSON.stringify(row))).status, 405);
  assert.equal((await rawPost('/functions/v1/muse-brief/publish', JSON.stringify(row), 'application/json; charset=utf-8')).status, 200);
  assert.equal((await rawPost('/publish', JSON.stringify(row).replace('"count":1', '"count":1,"count":2'))).status, 400);
  assert.equal((await rawPost('/publish', ' '.repeat(2049))).status, 400);
  const full = { ...row, version:'AOS_MACRO_BRIEF_V2', items:[{
    title:row.headline, summary:'摘要', source:'範例社', published_at:now-1,
  }] };
  assert.equal((await send('publish', publish, full)).status, 200);
  assert.equal((await send('publish', publish, { ...full, items:[{ ...full.items[0], secret:'private' }] })).status, 400);
  assert.doesNotMatch(JSON.stringify(logs), /private|摘要|範例社/);
});

test('09:15 checks first, uses only a saved Muse result and alerts if absent', async () => {
  let loads = 0;
  const load = async () => { loads++; return row; };
  assert.equal(await checkWindow(async () => 'PRESENT', load, now), 'PRESENT');
  assert.equal(loads, 0);
  const send = async (op, payload) => op === 'check' ? 'MISSING' : payload === row ? 'STORED' : 'INVALID';
  assert.equal(await checkWindow(send, load, now), 'STORED');
  await assert.rejects(checkWindow(send, async () => null, now), /MUSE_MISSING/);
  await assert.rejects(checkWindow(send, load, now - 1), /TOO_EARLY/);
});

test('Muse submission logs a failed transport without a credential or article', async t => {
  const records = [];
  t.mock.method(globalThis, 'fetch', async () => { throw Error('offline'); });
  await assert.rejects(museSender('private', value => records.push(value))('publish', row));
  assert.equal(records[0].outcome, 'UNCONFIRMED');
  assert.doesNotMatch(JSON.stringify(records), /private|合成晨報/);
});

test('Terminal forwards only the summary contract or the expired date to HQ', async () => {
  const src = readFileSync('assets/js/src/app.bundle.source.js', 'utf8');
  const read = new Function(src.slice(src.indexOf('async function morningStatus('),
    src.indexOf('const morningOpen =')) + 'return morningStatus;')();
  const client = (data, error) => ({ rpc(name) { assert.equal(name, 'morning_status_v1'); return { data, error }; } });
  assert.deepEqual(await read(client(row)), row);
  assert.deepEqual(await read(client({ expired: '2026-12-25' })), { expired: '2026-12-25' });
  assert.equal(await read(client(null)), null);
  assert.equal(await read(client(null, {})), false);
  assert.equal(await read(client({ ...row, body: 'private' })), false);
});

test('HQ entry and direct reconnect only share after Terminal login', { timeout: 4000 }, async t => {
  const src = readFileSync('assets/js/src/app.bundle.source.js', 'utf8');
  const setup = new Function('window', 'supabase', `
    const ref = value => ({value}), onUnmounted = () => {};
    const isLoggedIn = ref(false), cloudHydrated = ref(false), cloudWriteBaseline = {uid:'owner'};
    let changed;
    const watch = (inputs, fn) => { changed = fn; };
    ${src.slice(src.indexOf('async function morningStatus('), src.indexOf('const historyIntegrityBadge ='))}
    return { enterHQ, stopMorning, login(value) {
      isLoggedIn.value = cloudHydrated.value = value;
      changed();
    }};
  `);
  const origin = 'https://example.test';
  const host = new EventTarget();
  let key, opened, reads = 0;
  Object.assign(host, { crypto, BroadcastChannel, open: url => { opened = url; },
    location: new URL(origin + '/app/index.html#hq-morning'), history: { replaceState() {} },
    opener: { location: new URL(origin + '/app/hq.html'), postMessage(data, target) {
      assert.equal(target, origin);
      key = data;
    } } });
  const wrong = Object.assign(new EventTarget(), {
    ...host, opener: { ...host.opener, location: new URL(origin + '/other/hq.html') }
  });
  const denied = setup(wrong, { rpc() { throw Error('unexpected read'); } });
  denied.login(true);
  assert.equal(key, undefined);
  const session = setup(host, { rpc() { reads++; return { data: row }; } });
  assert.equal(host.opener, null);
  t.after(session.stopMorning);
  assert.equal(key, undefined);
  assert.equal(reads, 0);
  session.login(true);
  assert.match(key, /^morning-[a-f0-9-]{36}$/);
  assert.equal(opened, undefined);
  const channel = new BroadcastChannel(key);
  t.after(() => channel.close());
  const next = () => new Promise(resolve => { channel.onmessage = e => resolve(e.data); });
  const first = next();
  channel.postMessage('READ');
  assert.deepEqual(await first, { row });
  const stopped = next();
  session.login(false);
  assert.equal(await stopped, null);
  assert.equal(reads, 1);
  session.login(true);
  session.enterHQ({ preventDefault() {} });
  assert.match(opened, /^\.\/hq\.html#office-morning-[a-f0-9-]{36}$/);
});
