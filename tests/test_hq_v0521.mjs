import assert from 'node:assert/strict';
import { test } from 'node:test';
import { dailyReadingGuide } from '../assets/hq/display.mjs';

test('dailyReadingGuide explains local and cloud reading locations without assuming login, cloud activation or delivery', () => {
  const guide = dailyReadingGuide('./index.html');
  assert.match(guide.title, /個人研究日報/);
  assert.match(guide.note, /不假設已登入.*雲端已啟用.*今日已交付/);
  assert.match(guide.local.body, /--tw-close.*--auto-daily.*私人終端機/);
  assert.match(guide.local.body, /不會執行分析或變更授權/);
  assert.deepEqual(guide.local.destination, { kind: 'grants', plan: 'daily' });
  assert.match(guide.cloud.body, /若已啟用.*已登入.*AGENT → 研究工作台 → 查看最新日報/);
  assert.match(guide.cloud.body, /缺件或失敗.*舊報告/);
  assert.match(guide.cloud.action, /需登入/);
  assert.equal(guide.cloud.href, './index.html');
});

test('dailyReadingGuide reuses only the plain Terminal entry and strips any query, hash or external URL', () => {
  for (const candidate of [
    undefined,
    null,
    '',
    './index.html?uid=private',
    './index.html#daily-secret',
    'https://example.com/index.html',
    'javascript:alert(1)',
  ]) {
    const guide = dailyReadingGuide(candidate);
    assert.equal(guide.cloud.href, './index.html');
    assert.doesNotMatch(guide.cloud.href, /[?#]/);
  }
});
