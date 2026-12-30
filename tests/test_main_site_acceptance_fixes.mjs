// Regression tests for main-site acceptance findings (2026-12-30):
// - P1 (b): HOLD action filter buttons (holdingsActionFilter) filter filteredGroupedHoldings and match holdingsActionSummary counts
// - (c): Missing target weight is NOT treated as 0% target (excluded from trim/add/drift/watch/alerts/topDriftList, displayed as '—')
// - P2 #1: MON decisionCenter populates subline/topAlert/metrics/quickActions/scriptSummary/whyNowSummary/nextSteps + doNotDoList + governanceLogicLine
// - P2 #2: MON rebalance alerts vs HOLD Drift threshold differences explicitly disclosed
// - P2 #3: PORT overview & footer clearly distinguish canonical UI 5.0.0 from module layout spec PORT UI v4.6.2.1a
// - P2 #4: HOLD sort dropdown clearly discloses category-group-scoped sorting
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';

const source = fs.readFileSync(path.resolve('assets/js/src/app.bundle.source.js'), 'utf8');
const html = fs.readFileSync(path.resolve('index.html'), 'utf8');

const makeVueStubs = () => ({
  ref: (v) => ({ value: v }),
  computed: (fn) => ({ get value() { return fn(); } }),
});

// Helper: extract computed/function block between exact markers.
function sliceBetween(text, startMarker, endMarker) {
  const start = text.indexOf(startMarker);
  assert.ok(start >= 0, `missing start marker: ${startMarker}`);
  const end = text.indexOf(endMarker, start);
  assert.ok(end > start, `missing end marker: ${endMarker}`);
  return text.slice(start, end);
}

// 1. P1 (b) + (c): Real groupedHoldings + filteredGroupedHoldings + holdingsAlertCount + holdingsActionSummary
//    executed with synthetic holdings INCLUDING one holding with MISSING target weight.
{
  const { ref, computed } = makeVueStubs();

  // Slice groupedHoldings + filteredGroupedHoldings + holdingsAlertCount block
  const groupedStart = source.indexOf('const groupedHoldings = computed(() => {');
  const groupedEnd = source.indexOf('\n        const totalStockValueTwd = computed(', groupedStart);
  assert.ok(groupedStart > 0 && groupedEnd > groupedStart, 'could not slice groupedHoldings..holdingsAlertCount');
  const holdingsBlock = source.slice(groupedStart, groupedEnd);

  // Also slice classify helper if defined before groupedHoldings (or inside/near it)
  const helperMarker = '// BEGIN HOLD action classification';
  const helperEndMarker = '// END HOLD action classification';
  const helperBlock = source.includes(helperMarker)
    ? sliceBetween(source, helperMarker, helperEndMarker)
    : '';

  const actionSummaryCode = sliceBetween(
    source,
    'const holdingsActionSummary = computed(() => {',
    '\n        const rebalancePostTradeEstimate = computed('
  );

  // Synthetic portfolio:
  // - AAA (美股): value 400 (40%), target 25% -> gap = -15pp (trim, drift, overweight, high_risk)
  // - BBB (美股): value 200 (20%), target 30% -> gap = +10pp (add, drift, overweight, low risk)
  // - CCC (台股): value 250 (25%), target 27% -> gap = +2pp (watch since 1.5 <= 2 < 3, overweight, high_risk)
  // - NO_TGT (台股): value 150 (15%), MISSING target (not in target_weights_pct, no target_weight, no mcOptimal)
  //   -> MUST NOT be treated as 0% target, MUST NOT be in trim/add/drift/watch/holdingsAlertCount!
  const holdingsFlat = ref([
    { ticker: 'AAA', category: '美股', shares: 4, totalCostTwd: 360, manualPrice: 100 },
    { ticker: 'BBB', category: '美股', shares: 2, totalCostTwd: 200, manualPrice: 100 },
    { ticker: 'CCC', category: '台股', shares: 2.5, totalCostTwd: 240, manualPrice: 100 },
    { ticker: 'NO_TGT', category: '台股', shares: 1.5, totalCostTwd: 150, manualPrice: 100 },
  ]);

  const ctx = vm.createContext({
    ref,
    computed,
    Math,
    Number,
    String,
    Boolean,
    Array,
    Object,
    Map,
    Set,
    parseFloat,
    isNaN,
    transactions: ref([]),
    holdingsFlat,
    effectivePriceMap: ref({ AAA: 100, BBB: 100, CCC: 100, NO_TGT: 100 }),
    effectiveExchangeRate: ref(1),
    stockMeta: ref({
      AAA: { target_weight: 0.25, risk: 'High', beta: 1.1, std: 20 },
      BBB: { target_weight: 0.30, risk: 'Low', beta: 0.4, std: 8 },
      CCC: { target_weight: 0.27, risk: 'High', beta: 1.0, std: 18 },
      NO_TGT: { risk: 'Low', beta: 0.8, std: 12 }, // intentionally NO target_weight
    }),
    cloudRebalanceMeta: ref({
      target_vector_complete: true,
      target_weights_pct: { AAA: 25, BBB: 30, CCC: 27 }, // NO_TGT intentionally absent
    }),
    mcOptimal: ref(null),
    statChartNumber: (v) => (v !== null && v !== undefined && v !== '' && Number.isFinite(Number(v)) ? Number(v) : null),
    holdingsSearch: ref(''),
    holdingsView: ref('all'),
    holdingsActionFilter: ref('all'),
    holdingsSort: ref('value_desc'),
    tradeBufferBasePct: ref(3.0),
    holdPlanByTicker: ref(new Map()),
  });

  vm.runInContext(`
    ${helperBlock}
    ${holdingsBlock}
    const filteredHoldingsGroups = computed(() => filteredGroupedHoldings.value || {});
    const flattenHoldingRows = (useFiltered = false) => {
      const groups = useFiltered ? filteredHoldingsGroups.value : groupedHoldings.value;
      const rows = [];
      Object.entries(groups || {}).forEach(([catName, group]) => {
        (group?.items || []).forEach(s => rows.push({ ...s, categoryName: s.categoryName || catName }));
      });
      return rows;
    };
    ${actionSummaryCode}
    this.api = {
      groupedHoldings,
      filteredGroupedHoldings,
      filteredHoldingsCount,
      holdingsAlertCount,
      holdingsActionSummary,
      holdingsActionFilter,
      holdingsSort,
      holdingsSearch,
      flattenHoldingRows
    };
  `, ctx);

  const api = ctx.api;
  const allRows = api.flattenHoldingRows(false);
  const byTicker = Object.fromEntries(allRows.map(r => [r.ticker, r]));

  // (c) Missing target must NOT become 0% target or fake -15% drift!
  assert.equal(byTicker.NO_TGT.hasTargetWeight, false, 'NO_TGT must have hasTargetWeight === false');
  assert.equal(byTicker.NO_TGT.blendedWeight, null, 'NO_TGT blendedWeight must be null (not 0)');
  assert.equal(byTicker.NO_TGT.weightGap, null, 'NO_TGT weightGap must be null (not -15)');

  // Valid targets remain intact
  assert.equal(byTicker.AAA.hasTargetWeight, true);
  assert.equal(byTicker.AAA.blendedWeight, 25);
  assert.ok(Math.abs(byTicker.AAA.weightGap - (-15)) < 1e-9, 'AAA weightGap should be -15pp');
  assert.ok(Math.abs(byTicker.BBB.weightGap - 10) < 1e-9, 'BBB weightGap should be +10pp');
  assert.ok(Math.abs(byTicker.CCC.weightGap - 2) < 1e-9, 'CCC weightGap should be +2pp');

  // holdingsActionSummary counts must NOT include NO_TGT in trim/add/drift/watch
  const summary = api.holdingsActionSummary.value;
  assert.equal(summary.total, 4);
  assert.equal(summary.trim, 1, 'only AAA should be trim (NO_TGT must NOT be counted as trim)');
  assert.equal(summary.add, 1, 'only BBB should be add');
  assert.equal(summary.drift, 2, 'only AAA and BBB should be drift (NO_TGT must NOT be counted)');
  assert.equal(summary.watch, 1, 'only CCC should be watch');
  assert.equal(summary.highRisk, 2, 'AAA and CCC are High risk');
  assert.equal(summary.overweight, 3, 'AAA (40%), BBB (20%), CCC (25%) are >= 20%');

  // holdingsAlertCount must NOT count NO_TGT (15%, low risk, no target)
  // AAA: overweight + drift 15 >= 5 -> alert
  // BBB: drift 10 >= 5 -> alert
  // CCC: overweight (25% > 20%) -> alert
  // NO_TGT: 15% (not overweight), no target (not drift), no high scores -> NOT alert
  assert.equal(api.holdingsAlertCount.value, 3, 'NO_TGT missing target must not inflate holdingsAlertCount');

  // P1 (b): Every holdingsActionFilter button MUST filter filteredGroupedHoldings and match summary count!
  const expectFilter = (filterVal, expectedTickers) => {
    api.holdingsActionFilter.value = filterVal;
    const visibleTickers = Array.from(api.flattenHoldingRows(true), r => r.ticker).sort();
    assert.deepEqual(
      visibleTickers,
      [...expectedTickers].sort(),
      `holdingsActionFilter='${filterVal}' must filter list to ${JSON.stringify(expectedTickers)}`
    );
    assert.equal(
      api.filteredHoldingsCount.value,
      expectedTickers.length,
      `filteredHoldingsCount must match for '${filterVal}'`
    );
  };

  expectFilter('all', ['AAA', 'BBB', 'CCC', 'NO_TGT']);
  expectFilter('trim', ['AAA']);
  expectFilter('add', ['BBB']);
  expectFilter('drift', ['AAA', 'BBB']);
  expectFilter('watch', ['CCC']);
  expectFilter('high_risk', ['AAA', 'CCC']);
  expectFilter('overweight', ['AAA', 'BBB', 'CCC']);
  expectFilter('locked', []);

  // Sorting by drift_desc within category 台股 must place CCC (+2pp) BEFORE NO_TGT (missing target)
  api.holdingsActionFilter.value = 'all';
  api.holdingsSort.value = 'drift_desc';
  const twTickers = Array.from(api.filteredGroupedHoldings.value['台股'].items, r => r.ticker);
  assert.deepEqual(twTickers, ['CCC', 'NO_TGT'], 'missing-target holding must sort after valid-target holding under drift_desc');
}

// 2. P2 #1 & #2: MON decisionCenter + allocationGovernance + doNotDoList + governanceLogicLine
{
  const { ref, computed } = makeVueStubs();
  const decisionCode = sliceBetween(
    source,
    'const decisionCenter = computed(() => {',
    '\n        const activeFireStageIndex = computed('
  );
  const govCode = sliceBetween(
    source,
    'const allocationGovernance = computed(() => {',
    '\n        const navOverlayMode = ref('
  );

  const ctx = vm.createContext({
    ref,
    computed,
    Math,
    Number,
    String,
    Boolean,
    Array,
    Object,
    cloudHydrated: ref(true),
    groupedHoldings: ref({
      '美股': {
        items: [
          { ticker: 'AAA', totalWeight: 0.40, blendedWeight: 25, weightGap: -15, hasTargetWeight: true },
          { ticker: 'NO_TGT', totalWeight: 0.15, blendedWeight: null, weightGap: null, hasTargetWeight: false },
        ]
      }
    }),
    isCashNegative: ref(false),
    cashBalance: ref(50000),
    formatNumber: (n) => String(Math.round(Number(n) || 0)),
    tradeBufferBasePct: ref(3.0),
    holdingsActionSummary: ref({ total: 2, trim: 1, add: 0, drift: 1, locked: 0, watch: 0, highRisk: 1, overweight: 1 }),
    rebalanceMonitor: ref({
      alertCount: 4,
      trimCount: 2,
      addCount: 1,
      blockedAddCount: 1,
      driftCount: 3,
      bufferGapPct: '0.0',
      currentBufferPct: '10.0',
      bufferFloorPct: '10.0',
      bufferBlockingRiskBuys: false,
      ruleThresholdPp: 1,
      isAuthoritative: true,
      thresholdLabel: '後端規則引擎 ±1pp（含阻擋／緩衝）'
    }),
    tailStatsLite: ref({ jdCrashProb: '2.0', evtShapeXi: '0.10' }),
    syntheticRiskMeta: ref({ status: 'OK', confidence: 'HIGH', metrics: { sample_count: 1000 } }),
  });

  vm.runInContext(`
    ${govCode}
    ${decisionCode}
    this.result = {
      ag: allocationGovernance.value,
      dc: decisionCenter.value,
      hasDoNotDo: typeof doNotDoList !== 'undefined' ? doNotDoList.value : null,
      hasGovLine: typeof governanceLogicLine !== 'undefined' ? governanceLogicLine.value : null
    };
  `, ctx);

  const { ag, dc } = ctx.result;

  // Decision center must NOT fall back to "資料載入中" / "等待資料載入" once hydrated
  assert.ok(dc.subline && !dc.subline.includes('載入中'), `decisionCenter.subline must be populated, got: ${dc.subline}`);
  assert.ok(dc.topAlert && dc.topAlert.title && dc.topAlert.detail, 'decisionCenter.topAlert must be populated');
  assert.ok(Array.isArray(dc.metrics) && dc.metrics.length >= 4, 'decisionCenter.metrics must be populated');
  assert.ok(Array.isArray(dc.quickActions) && dc.quickActions.length >= 2, 'decisionCenter.quickActions must be populated');
  assert.ok(dc.scriptSummary && !dc.scriptSummary.includes('等待資料載入'), `decisionCenter.scriptSummary must be populated, got: ${dc.scriptSummary}`);
  assert.ok(dc.whyNowSummary && !dc.whyNowSummary.includes('等待資料載入'), `decisionCenter.whyNowSummary must be populated, got: ${dc.whyNowSummary}`);
  assert.ok(Array.isArray(dc.nextSteps) && dc.nextSteps.length >= 3, 'decisionCenter.nextSteps must have 3 steps');

  // Missing-target holding MUST NOT appear in topDriftList
  assert.ok(!dc.topDriftList.some(r => r.ticker === 'NO_TGT'), 'NO_TGT must not appear in decisionCenter.topDriftList');

  // P2 #2: Threshold difference explicitly disclosed in allocationGovernance softFlags
  const rbFlag = ag.softFlags.find(f => f.code === 'REBALANCE_ALERTS');
  assert.ok(rbFlag, 'expected REBALANCE_ALERTS soft flag when alertCount >= 3');
  assert.match(rbFlag.detail, /±1pp|門檻/, 'REBALANCE_ALERTS must disclose threshold basis');
  assert.match(rbFlag.detail, /±3pp|持倉/, 'REBALANCE_ALERTS must note difference from HOLD drift threshold');

  // doNotDoList and governanceLogicLine must be declared and exported in setup()
  assert.match(source, /const\s+doNotDoList\s*=\s*computed\(/, 'doNotDoList must be declared');
  assert.match(source, /const\s+governanceLogicLine\s*=\s*computed\(/, 'governanceLogicLine must be declared');
  const exportTail = source.slice(source.lastIndexOf('return {'));
  assert.match(exportTail, /\bdoNotDoList\b/, 'doNotDoList must be exported from setup()');
  assert.match(exportTail, /\bgovernanceLogicLine\b/, 'governanceLogicLine must be exported from setup()');
}

// 3. HTML contract checks for P1(c) missing target display, P2 #2 thresholds, P2 #3 version clarity, P2 #4 group sort label
{
  // (c) HOLD template must guard missing blendedWeight/weightGap instead of calling .toFixed on null/0
  assert.doesNotMatch(
    html,
    /\{\{\s*stock\.blendedWeight\.toFixed\(1\)\s*\}\}%(?!\s*:)/,
    'index.html must not unconditionally call stock.blendedWeight.toFixed(1) when target may be missing'
  );
  assert.doesNotMatch(
    html,
    /\{\{\s*row\.targetWeightPct\.toFixed\(1\)\s*\}\}%(?!\s*:)/,
    'index.html cockpit table must guard row.targetWeightPct before calling toFixed'
  );
  assert.match(html, /stock\.hasTargetWeight/, 'index.html must check stock.hasTargetWeight before rendering target/drift');

  // Filter buttons must expose accessible toggle state
  assert.match(html, /type="button"[\s\S]{0,200}:aria-pressed="holdingsActionFilter === opt\.value"/, 'HOLD filter buttons should declare type="button" and aria-pressed');

  // P2 #2: HOLD toolbar discloses ±tradeBufferBasePct threshold & Rebalance Monitor discloses thresholdLabel
  assert.match(html, /tradeBufferBasePct/, 'HOLD toolbar should disclose active drift threshold');
  assert.match(html, /rebalanceMonitor\?\.thresholdLabel/, 'Rebalance monitor KPI should disclose thresholdLabel');

  // P2 #3: PORT overview header badge shows UI 5.0.0 (not competing PORT UI v4.6.2.1a); PORT UI v4.6.2.1a retained inside .port-version-detail as module spec
  assert.match(
    html,
    /<span class="management-version"[^>]*>UI 5\.0\.0<\/span>/,
    'PORT overview prominent badge should show canonical UI 5.0.0'
  );
  assert.match(
    html,
    /class="port-version-detail"[\s\S]*PORT UI v4\.6\.2\.1a/,
    'PORT UI v4.6.2.1a should be preserved inside .port-version-detail as module layout spec'
  );

  // P2 #4: HOLD sort dropdown clearly labels group-scoped sorting
  const selectMatch = html.match(/<select[^>]*aria-label="庫存排序"[^>]*>([\s\S]*?)<\/select>/);
  assert.ok(selectMatch, 'HOLD sort select must exist');
  assert.match(selectMatch[1], /群組內|分類內/, 'HOLD sort option label must disclose group-scoped sorting');
}

console.log('Main-site acceptance regression tests passed (P1 b/c + P2 #1-#4)');
