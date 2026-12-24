// Regression contract for the HOLD sort dropdown (index.html <-> canonical JS).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const src = fs.readFileSync(path.join(root, 'assets/js/src/app.bundle.source.js'), 'utf8');

const selectMatch = html.match(/<select[^>]*aria-label="庫存排序"[^>]*>([\s\S]*?)<\/select>/);
assert.ok(selectMatch, 'HOLD sort <select aria-label="庫存排序"> must exist');
const selectTag = selectMatch[0];
const modelMatch = selectTag.match(/v-model="([^"]+)"/);
assert.ok(modelMatch, 'HOLD sort <select> must have v-model');
const modelVar = modelMatch[1];

const optionsMatch = selectMatch[1].match(/v-for="[^"]+\s+in\s+([^"]+)"/);
assert.ok(optionsMatch, 'HOLD sort <option> must bind v-for options');
const optionsVar = optionsMatch[1].trim();

const returnBlockMatch = src.match(/return\s*\{([\s\S]*?)\n\s*\};\s*\n\s*\}\s*\}\)\.mount\('#app'\)/);
const exportText = returnBlockMatch ? returnBlockMatch[1] : src.slice(src.lastIndexOf('return {'));
const isExported = (name) => new RegExp(`\\b${name}\\b`).test(exportText);

assert.ok(
  new RegExp(`const\\s+${modelVar}\\s*=`).test(src) && isExported(modelVar),
  `v-model target "${modelVar}" must be declared and returned in app.bundle.source.js`
);
assert.ok(
  new RegExp(`const\\s+${optionsVar}\\s*=`).test(src) && isExported(optionsVar),
  `v-for options "${optionsVar}" must be declared and returned in app.bundle.source.js`
);

const optionsDefMatch = src.match(new RegExp(`const\\s+${optionsVar}\\s*=\\s*(?:Object\\.freeze\\()?(\\[[\\s\\S]*?\\])\\)?\\s*;`));
assert.ok(optionsDefMatch, `${optionsVar} must be a static array of { value, label } options`);
const options = Function(`"use strict"; return (${optionsDefMatch[1]});`)();
assert.ok(Array.isArray(options) && options.length >= 5, 'expected at least 5 sort options');
assert.equal(new Set(options.map((o) => o.value)).size, options.length, 'sort option values must be unique');
for (const opt of options) {
  assert.ok(typeof opt.value === 'string' && opt.value.length > 0, 'option value must be non-empty string');
  assert.ok(typeof opt.label === 'string' && opt.label.trim().length > 0, 'option label must be non-empty string');
}

const defaultMatch = src.match(new RegExp(`const\\s+${modelVar}\\s*=\\s*ref\\('([^']+)'\\)`));
assert.ok(defaultMatch, `${modelVar} must initialize with a string ref`);
assert.ok(options.some((o) => o.value === defaultMatch[1]), `default sort "${defaultMatch[1]}" must exist in ${optionsVar}`);

// Every declared option other than default must have an explicit sorter case.
const sorterMatch = src.match(/const sorter = \(a, b\) => \{([\s\S]*?)\n\s*\};/);
assert.ok(sorterMatch, 'filteredGroupedHoldings sorter function must exist');
for (const opt of options) {
  if (opt.value !== defaultMatch[1]) {
    assert.ok(sorterMatch[1].includes(`case '${opt.value}':`), `sorter must handle "${opt.value}"`);
  }
}

// Execute the real sorter body on deterministic synthetic holdings.
const sorterFn = Function('sortKey', 'a', 'b', sorterMatch[1]);
const synA = { ticker: 'SYN-A', marketValueTwd: 420000, totalWeight: 57.5, unrealizedPLTwd: 20000, returnRate: 0.05, weightGap: 2.0 };
const synB = { ticker: 'SYN-B', marketValueTwd: 310000, totalWeight: 42.5, unrealizedPLTwd: -10000, returnRate: -0.0313, weightGap: -8.5 };
const orderFor = (key) => [synB, synA].sort((a, b) => sorterFn(key, a, b)).map((x) => x.ticker);

assert.deepEqual(orderFor('value_desc'), ['SYN-A', 'SYN-B']);
assert.deepEqual(orderFor('weight_desc'), ['SYN-A', 'SYN-B']);
assert.deepEqual(orderFor('pl_desc'), ['SYN-A', 'SYN-B']);
assert.deepEqual(orderFor('return_desc'), ['SYN-A', 'SYN-B']);
assert.deepEqual(orderFor('drift_desc'), ['SYN-B', 'SYN-A']);

console.log(`HOLD sort contract passed (${options.length} options bound to "${modelVar}")`);
