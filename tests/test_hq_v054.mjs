import { test } from 'node:test';
import assert from 'node:assert/strict';
import { projectBrief, macroState } from '../assets/hq/macro.mjs';

const now = Date.parse('2026-12-27T01:03:00Z');
const item = '**1. 合成國際事件** 🔍 值得追蹤\n核心事實：合成資料\n背景／影響：摘要\n來源：測試\n地區：虛構';
const empty = '過去24小時未發現符合門檻的事件，因此不補項。';
const text = '【今日日期】\n2026-12-27\n【地緣政治】\n' + item + '\n【其他重要國際新聞】\n' + empty +
  '\n【今日總覽】\n摘要\n<caption>查核限制：來源不足</caption>';
const row = projectBrief(text, now);

test('morning briefing counts entries, strips metadata and distinguishes replay from live', () => {
  assert.equal(row.count, 1);
  assert.equal(row.headline, '合成國際事件');
  assert.equal(row.limited, true);
  assert.equal(macroState(row, true, now).live, true);
  assert.equal(macroState(row, false, now).live, false);
  const zero = projectBrief(text.replace(item, empty), now);
  assert.equal(zero.count, 0);
  assert.equal(zero.headline, null);
  assert.equal(projectBrief(text.replace(empty, item.replace('合成國際事件', '其他事件')), now).count, 2);
  assert.equal(projectBrief(text.replace('**1. 合成國際事件** 🔍 值得追蹤', '1.\n標題：合成國際事件'), now).headline, row.headline);
});

test('Taipei midnight clears the headline even on a paused HQ clock', () => {
  const midnight = Date.parse('2026-12-27T16:00:00Z');
  assert.equal(macroState(row, true, midnight - 1).live, true);
  assert.deepEqual(macroState(row, true, midnight), { live: false, label: '今日晨報未交付 · 已過期 2026-12-27' });
  for (const change of [{ version: 'v2' }, { at: now + 1 }, { count: -1 }, { headline: '' },
    { at: null }, { date: '2026-12-26' }, { extra: 'private' }])
    assert.equal(macroState({ ...row, ...change }, true, now), null);
  for (const bad of [text.slice(0, 50), text.replace('來源：', ''), text.replace(empty, ''), text.replace('2026-12-27', '2026-12-26')])
    assert.throws(() => projectBrief(bad, now));
});
