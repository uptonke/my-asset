import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { researchIntent } from '../aos/research_intent.mjs';

test('HQ uses the AOS parser without a network dependency', () => {
  assert.deepEqual(readFileSync('assets/hq/aos-research-intent.mjs'), readFileSync('aos/research_intent.mjs'));
});

test('local utterances resolve only to an existing research plan', () => {
  for (const [plan, phrases] of [
    ['holdings', ['幫我分析持倉', '請檢查我的持倉集中度。', '我的持股是不是太集中？', '看一下我的持倉風險', '分析投資組合', '麻煩幫我檢查一下我的目前持倉配置']],
    ['tw-close', ['幫我算今天的台股損益', '今天台股賺了多少？', '我想知道今天台股損益如何？', '台股盤後分析', '請分析今日盤後損益', '  核對 台股 收盤 損益  ']],
    ['daily', ['幫我產生今天的個人研究日報', '整理一份研究日報', '請給我今天的日報。', '我要今日研究日報', '產生個人研究日報']],
  ]) {
    for (const phrase of phrases) assert.equal(researchIntent(phrase), plan, phrase);
  }
});

test('ambiguous, private, negated, scheduled and side-effect requests never select a plan', () => {
  for (const value of [null, undefined, 1, {}, ['持倉分析'], '', '幫我看看', '報告', '不要分析持倉',
    '分析持倉再產生日報', '今天的日報和盤後分析', '每天幫我產生日報', '分析昨天台股損益',
    '分析持倉\n', '產生\u200b日報', '分析持倉並下單', '幫我買台積電', '核准日報', '退回日報',
    '幫我分析2330持倉', '持倉100萬元', '分析持倉，門檻20%', '持倉分析<script>', '寄出日報',
    '分析持倉' + ' '.repeat(100), '{"action":"analyze"}']) assert.equal(researchIntent(value), null);
});
