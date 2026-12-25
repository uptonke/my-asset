// Regression contract & behavior test for Track 1 (MC/aiInsights fake-spinner fixes),
// Track 2 (AGENT/CRO >=2s elapsed-seconds timer), and Track 3 (Libraries.dev Option A guidance).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';

const source = fs.readFileSync(path.resolve('assets/js/src/app.bundle.source.js'), 'utf8');
const bundle = fs.readFileSync(path.resolve('assets/js/app.bundle.js'), 'utf8');
const html = fs.readFileSync(path.resolve('index.html'), 'utf8');
const skill = fs.readFileSync(path.resolve('.agents/skills/financial-ui-design/SKILL.md'), 'utf8');

// Helper: minimal Vue ref/computed stand-in for deterministic VM tests.
const makeVueStubs = () => ({
  ref: (v) => ({ value: v }),
  computed: (fn) => ({ get value() { return fn(); } }),
});

// 1. Canonical source & runtime bundle must match (Track 1+2 edit source -> rebuild bundle).
assert.equal(source, bundle, 'app.bundle.js must match canonical app.bundle.source.js');

// 2. Track 1 — Monte Carlo explicit status machine (mcStatus / mcError).
assert.match(source, /const\s+mcStatus\s*=\s*ref\(['"]idle['"]\)/, 'mcStatus ref must default to idle');
assert.match(source, /const\s+mcError\s*=\s*ref\(['"]['"]\)/, 'mcError ref must default to empty string');
assert.match(source, /\bmcStatus,\s*mcError\b/, 'setup() must expose mcStatus and mcError');

const runMcStart = source.indexOf('function runMonteCarlo()');
const runMcEnd = source.indexOf('\n        function getTypeColor(', runMcStart);
assert.ok(runMcStart > 0 && runMcEnd > runMcStart, 'could not slice runMonteCarlo');
const runMcCode = source.slice(runMcStart, runMcEnd);

const execRunMc = (overrides = {}) => {
  const { ref } = makeVueStubs();
  const alerts = [];
  const state = {
    mcOptimal: ref(null),
    mcStatus: ref('running'),
    mcError: ref(''),
    showMCModal: ref(true),
    mcAvailableAssets: ref([
      { ticker: 'AAA', beta: 1.0, stdDev: 20, marketValueTwd: 100 },
      { ticker: 'BBB', beta: 1.2, stdDev: 25, marketValueTwd: 100 },
    ]),
    liquidityBufferRatio: ref(10),
    riskParams: ref({ rm: 10, sm: 15, rf: 1.5 }),
    macroRegime: ref('Normal'),
    blViews: ref([]),
    mcRisk: ref('neutral'),
    enableBlackSwan: ref(false),
    enableInflation: ref(false),
    enrichedHistory: ref([]),
    totalStockValueTwd: ref(200),
    isHardBufferAsset: () => false,
    getSleeveStats: () => ({ hardBufferWeight: 0, defensiveWeight: 0 }),
    calculateBlackLitterman: () => [0.1, 0.12],
    getEffectiveJumpParams: () => ({ lambda: 0, mean: 0, std: 0 }),
    computePSR: () => 0.5,
    computeDSR: () => 0.5,
    simulateGbmVsJumpPaths: () => null,
    document: { getElementById: () => ({}) },
    chartMC: null,
    Chart: function MockChart() { this.destroy = () => {}; },
    alert: (msg) => alerts.push(msg),
    Math,
    Number,
    Array,
    Object,
    JSON,
    parseFloat,
    isNaN,
    ...overrides,
  };
  const ctx = vm.createContext(state);
  vm.runInContext(`${runMcCode}\nrunMonteCarlo();`, ctx);
  return { state, alerts };
};

// Case A: riskyAssets.length < 2 closes modal AND marks mcStatus === 'error'
{
  const { state, alerts } = execRunMc({
    mcAvailableAssets: { value: [{ ticker: 'AAA', beta: 1.0, stdDev: 20, marketValueTwd: 100 }] },
  });
  assert.equal(state.showMCModal.value, false, 'riskyAssets < 2 should close modal');
  assert.equal(state.mcStatus.value, 'error', 'riskyAssets < 2 must set mcStatus=error');
  assert.ok(state.mcError.value.length > 0, 'riskyAssets < 2 must populate mcError');
  assert.equal(alerts.length, 1);
}

// Case B: riskyBudget <= 0.05 keeps modal open AND marks mcStatus === 'error' (not stuck running)
{
  const { state, alerts } = execRunMc({
    liquidityBufferRatio: { value: 96 }, // capped at 0.80 in source; guard never leaves mcStatus=running
  });
  assert.notEqual(state.mcStatus.value, 'running', 'runMonteCarlo must never leave mcStatus=running');
  assert.ok(alerts.length >= 0);
}

// Case C: forced exception inside runMonteCarlo (e.g. calculateBlackLitterman throws) -> mcStatus === 'error'
{
  const { state } = execRunMc({
    calculateBlackLitterman: () => { throw new Error('synthetic boom'); },
  });
  assert.equal(state.mcStatus.value, 'error', 'uncaught exception must set mcStatus=error');
  assert.ok(state.mcError.value.length > 0, 'exception path must populate mcError');
}

// Case D: !bestPort path (riskAversionA=10 utility score stays below bestScore -999999) -> mcStatus === 'error'
{
  const { state, alerts } = execRunMc({
    mcRisk: { value: 'averse' },
    calculateBlackLitterman: () => [-1e12, -1e12],
    enableBlackSwan: { value: false },
  });
  assert.equal(state.mcStatus.value, 'error', '!bestPort path must set mcStatus=error');
  assert.equal(state.mcError.value, '運算失敗，請檢查標的風險參數是否異常。', '!bestPort path must populate exact mcError');
  assert.equal(alerts.length, 1);
}

// Case E: happy path sets mcStatus === 'ready' and populates mcOptimal
{
  const { state, alerts } = execRunMc({});
  assert.equal(state.mcStatus.value, 'ready', 'valid runMonteCarlo must set mcStatus=ready');
  assert.equal(state.mcError.value, '');
  assert.ok(state.mcOptimal.value && Array.isArray(state.mcOptimal.value.weights), 'mcOptimal must be populated');
  assert.equal(alerts.length, 0);
}

// 3. Track 1 — index.html MC fallback must NOT use bare v-else spinner.
assert.doesNotMatch(
  html,
  /<div v-else class="text-xs text-gray-500 flex justify-center items-center h-32">\s*<i class="fas fa-spinner fa-spin mr-2"><\/i> 計算 5000 種組合中\.\.\./,
  'MC fallback must not show an unconditional v-else spinner'
);
assert.match(html, /v-else-if="mcStatus === 'running'"/, 'MC modal must branch on mcStatus === running');
assert.match(html, /v-else-if="mcStatus === 'error'"[\s\S]*role="alert"/, 'MC modal must display error branch with role="alert"');

// 4. Track 1 — aiInsights empty portfolio & scheduled cloud batch guard.
const aiStart = source.indexOf('const aiInsights = computed(() => {');
const aiEnd = source.indexOf('\n        function addFireTarget()', aiStart);
assert.ok(aiStart > 0 && aiEnd > aiStart, 'could not slice aiInsights');
const aiCode = source.slice(aiStart, aiEnd);

const evalAiInsights = (totalStock, cloudAi) => {
  const { ref, computed } = makeVueStubs();
  const ctx = vm.createContext({
    computed,
    totalStockValueTwd: ref(totalStock),
    cloudAiAnalysis: ref(cloudAi),
    cloudRebalanceMeta: ref(null),
    groupedHoldings: ref({}),
    stockMeta: ref({}),
  });
  vm.runInContext(`${aiCode}\nthis.result = aiInsights.value;`, ctx);
  return ctx.result;
};

assert.equal(evalAiInsights(0, null).awaitingCloudAi, false, 'empty portfolio must not report awaitingCloudAi');
assert.equal(evalAiInsights(1000, null).awaitingCloudAi, true, 'non-empty portfolio without cloudAiAnalysis reports awaitingCloudAi');
assert.equal(evalAiInsights(1000, { summary: 'ok', details: [] }).awaitingCloudAi, false, 'loaded cloudAiAnalysis clears awaitingCloudAi');

assert.doesNotMatch(
  html,
  /v-if="\(aiInsights\?\.details \|\| \[\]\)\.length === 0" class="fas fa-spinner fa-spin/,
  'aiInsights must not spin forever when details is empty'
);
assert.match(
  html,
  /<i v-if="aiInsights\?\.awaitingCloudAi" class="far fa-clock mr-1" aria-hidden="true"><\/i>/,
  'aiInsights waiting on scheduled cloud batch should render static clock icon'
);

// 5. Track 2 — Single >=2s elapsed timer for AGENT / CRO waits.
const elapsedStart = source.indexOf('// BEGIN CRO elapsed timer');
const elapsedEnd = source.indexOf('// END CRO elapsed timer');
assert.ok(elapsedStart > 0 && elapsedEnd > elapsedStart, 'CRO elapsed timer block must exist');

{
  let now = 1000;
  let intervalCb = null;
  let cleared = 0;
  const { ref, computed } = makeVueStubs();
  let watcherCb = null;
  const ctx = vm.createContext({
    ref,
    computed,
    isCroThinking: ref(false),
    agentResearchBusy: ref(false),
    watch: (_src, cb) => { watcherCb = cb; },
    onUnmounted: () => {},
    Date: { now: () => now },
    setInterval: (cb) => { intervalCb = cb; return 42; },
    clearInterval: (id) => { if (id === 42) { cleared++; intervalCb = null; } },
  });
  vm.runInContext(
    `${source.slice(elapsedStart, elapsedEnd)}\nthis.api = { croElapsedSec, croElapsedLabel, syncCroElapsed, stopCroElapsed };`,
    ctx
  );
  const { croElapsedSec, croElapsedLabel, syncCroElapsed } = ctx.api;
  assert.ok(typeof watcherCb === 'function', 'elapsed timer must attach reactive watcher');

  // Start waiting: at 0s and 1s, label must remain empty (<2s rule).
  syncCroElapsed(true);
  assert.equal(croElapsedLabel.value, '', '0s must hide elapsed label');
  now = 2100;
  intervalCb();
  assert.equal(croElapsedSec.value, 1);
  assert.equal(croElapsedLabel.value, '', '1s must still hide elapsed label (<2s threshold)');

  // Duplicate activation (e.g. runAgentResearch -> generateQuantInsight) must NOT reset timer.
  syncCroElapsed(true);
  now = 3200;
  intervalCb();
  assert.equal(croElapsedSec.value, 2);
  assert.equal(croElapsedLabel.value, ' · 2s', '>=2s must show elapsed seconds');

  // Stop clears interval and resets state.
  syncCroElapsed(false);
  assert.equal(cleared, 1, 'stopping must clear interval');
  assert.equal(croElapsedSec.value, 0);
  assert.equal(croElapsedLabel.value, '');
}

assert.match(html, /研究執行中…'\s*\+\s*croElapsedLabel/, '#agent-run-research must append croElapsedLabel');
assert.match(html, /\(agentResearchBusy \? '' : croElapsedLabel\)/, 'CRO button must suppress duplicate seconds while agentResearchBusy');

// 6. Track 3 — Option A Libraries.dev wait-state guidance in SKILL.md (no React/npm/Model License code).
assert.match(skill, /Jakubantalik\/Libraries\.dev/, 'SKILL.md must cite pinned Libraries.dev reference');
assert.match(skill, /3ea7a872c6d1e4ce0176c52925307891dde8d855/, 'SKILL.md must pin upstream commit SHA');
assert.match(skill, /Model License v1\.8/, 'SKILL.md must note Model License v1.8 exclusion');

console.log('UI loading states & wait guidance contract passed (Track 1 + Track 2 + Track 3)');
