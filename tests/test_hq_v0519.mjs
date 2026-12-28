import assert from 'node:assert/strict';
import { test } from 'node:test';
import { quantSummary } from '../assets/hq/quant.mjs';
import { quantView } from '../assets/hq/display.mjs';

const now = Date.parse('2026-12-25T05:00:00Z');
const freshAt = now - 3600000;
const expiredAt = now - 8 * 86400000;
const base = {
  version: 'AOS_QUANT_STATUS_V1',
  sent: now,
  econ: freshAt,
  gmm: 'OK',
  alignment: 'OK',
  factor: 'RESEARCH_ONLY',
  acf: 'CLEAR',
  mc: 'RESEARCH_ONLY',
  mcAt: freshAt,
};

function frameFrom(item) {
  const lines = item ? quantSummary(item, now, true) : null;
  if (!lines) return { quant: null, expiredQuant: null };
  return lines[0] === '資料已過期' ? { quant: null, expiredQuant: lines } : { quant: lines, expiredQuant: null };
}

test('quantView distinguishes live, stale and unknown without lighting LIVE on stale or unknown', () => {
  const live = quantView(frameFrom(base));
  assert.equal(live.source, 'live');
  assert.equal(live.live, true);
  assert.equal(live.badge, 'LIVE');
  assert.equal(live.label, 'LIVE · 終端機已連線');
  assert.equal(live.guide, null);
  assert.match(live.note, /自動載入/);
  assert.doesNotMatch([live.label, ...live.lines, live.guide ?? '', live.note].join(' '), /展開/);

  const stale = quantView(frameFrom({ ...base, econ: expiredAt, mc: 'STALE', mcAt: null }));
  assert.equal(stale.source, 'stale');
  assert.equal(stale.live, false);
  assert.equal(stale.label, '資料已過期');
  assert.equal(stale.badge, '已過期');
  assert.match(stale.guide, /7 日.*停止分享.*重新開啟/);
  const staleText = [stale.label, stale.badge, ...stale.lines, stale.guide, stale.note].join(' ');
  assert.doesNotMatch(staleText, /LIVE|已有研究結果|ACF|展開/);

  const unknown = quantView(frameFrom(null));
  assert.equal(unknown.source, 'unknown');
  assert.equal(unknown.live, false);
  assert.equal(unknown.label, '終端機未連線');
  assert.equal(unknown.badge, '');
  assert.equal(unknown.guide, null);
  assert.match(unknown.lines.join(' '), /開啟 HQ 量化研究部.*自動載入/);
  assert.doesNotMatch([unknown.label, ...unknown.lines, unknown.note].join(' '), /LIVE|ACF|Monte Carlo|過期/);
});

test('quantView preserves AOS per-module freshness and PR #495 MC last success time', () => {
  const econOnlyExpired = quantView(frameFrom({ ...base, econ: expiredAt }));
  assert.equal(econOnlyExpired.source, 'live');
  assert.equal(econOnlyExpired.live, true);
  assert.equal(econOnlyExpired.badge, 'LIVE');
  assert.match(econOnlyExpired.lines.join(' '), /ECON · 基礎報告已過期/);
  assert.match(econOnlyExpired.lines.join(' '), /Monte Carlo · .*已有研究結果/);

  const mcBlockedWithLast = quantView(frameFrom({
    ...base,
    mc: 'BLOCKED',
    mcLastSuccess: now - 7 * 86400000,
  }));
  assert.equal(mcBlockedWithLast.source, 'live');
  assert.match(mcBlockedWithLast.lines.at(-1), /受阻.*上次成功/);

  const staleWithLast = quantView(frameFrom({
    ...base,
    econ: expiredAt,
    mc: 'BLOCKED',
    mcAt: expiredAt,
    mcLastSuccess: expiredAt - 86400000,
  }));
  assert.equal(staleWithLast.source, 'stale');
  assert.equal(staleWithLast.live, false);
  assert.match(staleWithLast.lines.at(-1), /已過期.*上次成功/);
});

test('quantView keeps retry guidance for failed or unloaded detail and clears old hints after reconnect', () => {
  const loading = quantView(frameFrom({ ...base, gmm: 'LOADING', alignment: 'UNKNOWN', factor: 'LOADING', acf: 'LOADING' }));
  assert.equal(loading.source, 'live');
  assert.equal(loading.guide, null);
  assert.match(loading.lines.join(' '), /明細載入中/);

  const failed = quantView(frameFrom({ ...base, gmm: 'FAILED', alignment: 'UNKNOWN', factor: 'FAILED', acf: 'FAILED', mc: 'NOT_RUN', mcAt: null }));
  assert.equal(failed.source, 'live');
  assert.equal(failed.guide, null);
  assert.match(failed.lines.join(' '), /明細載入失敗.*停止分享後重新開啟/);

  const unloaded = quantView(frameFrom({ ...base, gmm: 'UNKNOWN', alignment: 'UNKNOWN', factor: 'UNKNOWN', acf: 'UNKNOWN' }));
  assert.equal(unloaded.source, 'live');
  assert.match(unloaded.guide, /停止分享後重新開啟/);
  assert.doesNotMatch(unloaded.guide, /展開/);

  const reconnected = quantView(frameFrom(base));
  assert.equal(reconnected.source, 'live');
  assert.equal(reconnected.guide, null);
  assert.doesNotMatch(reconnected.lines.join(' '), /停止分享|載入失敗|已過期|未載入/);
});
