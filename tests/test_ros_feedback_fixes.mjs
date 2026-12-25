// Regression contract & behavioral test for Research OS 4.8.9 real-device trial feedback fixes.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const html = fs.readFileSync(path.resolve('index.html'), 'utf8');
const src = fs.readFileSync(path.resolve('assets/js/src/app.bundle.source.js'), 'utf8');
const css = fs.readFileSync(path.resolve('assets/css/102-research-os-shell.css'), 'utf8');

// 1. Focus destination clarity & restrained #terminal-main focus indicator under .ros-active.
assert.ok(html.includes('工作區入口（導覽後焦點移至主區）'), 'palette must clarify route focus lands on main');
assert.ok(html.includes('已載入持倉（唯讀檢視 · 焦點移至檢視器）'), 'palette must clarify holding focus lands on inspector');
assert.match(css, /#app\.terminal-bbg>\.terminal-main\.ros-active:focus-visible\s*\{[^}]*box-shadow:inset 0 2px 0 0 var\(--ros-accent\)/, 'restrained top-edge focus indicator required on #terminal-main.ros-active');

// 2. HOLD Beta/SD numeric inputs widened within existing 104px colgroup under .ros-active.
assert.match(css, /#app\.terminal-bbg \.ros-active #holdingsBodyScroll td input\.w-12\s*\{[^}]*min-width:76px/, 'HOLD Beta/SD inputs must widen inside 104px colgroup under .ros-active');

// 3. Holding search ranking (exact > prefix > substring > category), NFKC normalization, match count, and helpful empty hint.
assert.ok(src.includes('const rosHoldingMatchList = computed('), 'rosHoldingMatchList required');
assert.ok(src.includes('.normalize(\'NFKC\')'), 'NFKC normalization required for IME input');
assert.ok(html.includes('顯示前 {{ rosHoldingResults.length }} / 共 {{ rosHoldingMatchCount }} 檔'), 'palette must disclose capped match count');
assert.ok(html.includes('找不到符合的頁面或持倉（'), 'empty state must preserve /找不到/ and explain accepted input');

// Behavioral ranking test extracted directly from source.
const listMatch = src.match(/const rosHoldingMatchList = computed\(\(\) => \{([\s\S]*?)\n        \}\);/);
assert.ok(listMatch, 'rosHoldingMatchList block extracted');
const makeList = new Function('rosQuery', 'rosAllHoldings', 'computed', 'return computed(() => {' + listMatch[1] + '});');
const holdings = {
  value: [
    { ticker: 'AVUV', category: '美股', marketValueTwd: 500000 },
    { ticker: 'NVDA', category: '美股', marketValueTwd: 400000 },
    { ticker: 'SGOV', category: '美股', marketValueTwd: 300000 },
    { ticker: 'VTI', category: '美股', marketValueTwd: 200000 },
    { ticker: 'VXUS', category: '美股', marketValueTwd: 150000 },
    { ticker: 'VT', category: '美股', marketValueTwd: 120000 },
    { ticker: 'VOO', category: '美股', marketValueTwd: 110000 },
    { ticker: 'VTV', category: '美股', marketValueTwd: 100000 },
    { ticker: 'V', category: '美股', marketValueTwd: 50000 }
  ]
};
const rankedV = makeList({ value: 'v' }, holdings, (f) => f());
assert.equal(rankedV[0].ticker, 'V', 'exact short ticker match V must rank #1 even with smallest market value');
const rankedVt = makeList({ value: 'ＶＴ' }, holdings, (f) => f());
assert.equal(rankedVt[0].ticker, 'VT', 'full-width IME query ＶＴ must match VT #1');
assert.equal(rankedVt[1].ticker, 'VTI', 'prefix match VTI must rank ahead of VTV/AVUV');
const rankedEmpty = makeList({ value: '   ' }, holdings, (f) => f());
assert.equal(rankedEmpty.length, 0, 'blank query returns zero holdings');
console.log('Research OS feedback regression test passed');
