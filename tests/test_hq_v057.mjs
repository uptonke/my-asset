import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { macroState } from '../assets/hq/macro.mjs';

const src = readFileSync('assets/js/src/app.bundle.source.js', 'utf8');
const read = new Function(src.slice(src.indexOf('async function morningStatus('), src.indexOf('const morningOpen =')) + 'return morningStatus;')();
const now = Date.parse('2026-12-27T01:10:00Z');
const data = { brief_date: '2026-12-27', completed_at: new Date(now).toISOString(), item_count: 1,
  headline: '合成晨報', limited: false, body: 'private' };
function client(result) {
  return {
    from(name) { assert.equal(name, 'aos_morning_brief_v1'); return this; },
    select(fields) { assert.equal(fields, 'brief_date,completed_at,item_count,headline,limited'); return this; },
    eq(field, date) { assert.equal(field, 'brief_date'); assert.equal(date, data.brief_date); return this; },
    maybeSingle() { return result; },
  };
}

test('cloud projection selects only today in Taipei and never forwards the body', async () => {
  const row = await read(client({ data }), now);
  assert.equal('body' in row, false);
  assert.equal(macroState(row, true, now).live, true);
  assert.equal(macroState(row, true, now + 86400000).live, false);
  assert.equal(await read(client({ data: null }), now), null);
  await assert.rejects(read(client({ error: {} }), now));
  await assert.rejects(read(client({ data: { ...data, brief_date: '2026-12-26' } }), now));
});

import { deliverySQL } from '../aos/morning_delivery.mjs';

test('delivery refuses stale, failed and partial runs and treats news as data', () => {
  const result = { completed_at: data.completed_at, content_truncated: false, is_failure_message: false,
    content_text: "【今日日期】\n2026-12-27\n【地緣政治】\n1. It's news\n核心事實：a\n背景／影響：b\n來源：c\n地區：d\n【其他重要國際新聞】\n過去24小時未發現符合門檻的事件，因此不補項。\n【今日總覽】\n摘要" };
  const query = deliverySQL(result, now);
  assert.doesNotMatch(query, /It's news/);
  assert.match(query, /excluded.completed_at > old.completed_at/);
  assert.throws(() => deliverySQL(result, now + 86400000));
  for (const change of [{ content_truncated: true }, { is_failure_message: true }, { content_text: 'invalid' }])
    assert.throws(() => deliverySQL({ ...result, ...change }, now));
});
