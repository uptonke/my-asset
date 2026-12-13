// DEV 1.0.4: offline mutation witnesses for existing shipped financial semantics.
// Deliberately altered code is evaluated only in isolated memory, never written or deployed.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {buildEvidencePreview} from '../assets/js/agent-evidence-v190.mjs';

const source = fs.readFileSync(new URL('../assets/js/src/app.bundle.source.js', import.meta.url), 'utf8');
const served = fs.readFileSync(new URL('../assets/js/app.bundle.js', import.meta.url), 'utf8');
assert.equal(source, served, 'source/runtime parity');
const start = source.indexOf('function modifiedDietzPeriod(');
const end = source.indexOf('const enrichedHistory', start);
assert.ok(start >= 0 && end > start, 'Dietz function boundary unavailable');
const body = source.slice(start, end);
const t0 = Date.parse('2026-01-01'), t1 = Date.parse('2026-01-05');
const flows = [
  {type:'Deposit', date:'2026-01-03', totalCashFlow:100},
  {type:'Withdraw', date:'2026-01-05', totalCashFlow:-20},
  {type:'Deposit', date:'2026-01-01', totalCashFlow:500},
  {type:'Buy', date:'2026-01-03', totalCashFlow:-50},
  {type:'Deposit', date:'2026-01-06', totalCashFlow:500}
];

function dietz(code, txs) {
  const context = vm.createContext({transactions:{value:txs}});
  vm.runInContext(code, context, {timeout:1000});
  return context.modifiedDietzPeriod(1000, 1185, t0, t1);
}
function checkFormula(code) {
  const x = dietz(code, flows.slice(0, 2));
  assert.ok(x, 'non-null Dietz result');
  // Independent hand calculation: (1185-1000-80)/(1000+50)=0.1.
  assert.ok(Math.abs(x.periodReturn - 0.1) <= 1e-12, 'DIETZ_FORMULA');
  assert.equal(x.denominator, 1050);
  assert.equal(x.totalFlow, 80);
  assert.equal(x.weightedFlow, 50);
}
function checkTemporal(code) {
  const base = dietz(code, flows.slice(0, 2));
  const extra = dietz(code, flows);
  assert.ok(base && extra, 'non-null time-control results');
  assert.equal(extra.totalFlow, base.totalFlow, 'DIETZ_TIME_WINDOW');
  assert.equal(extra.flowCount, base.flowCount, 'DIETZ_FLOW_COUNT');
  assert.equal(extra.periodReturn, base.periodReturn, 'DIETZ_FUTURE_INVARIANCE');
}
function mutate(code, before, after) {
  assert.equal(code.split(before).length, 2, 'mutation target must occur exactly once; review test after refactor');
  return code.replace(before, after);
}
function killed(check, code, expected) {
  // An unrelated exception or syntax error cannot count as a successful witness.
  assert.throws(() => check(code), e => e?.code === 'ERR_ASSERTION' && e.message.includes(expected));
}
checkFormula(body);
checkTemporal(body);
killed(checkFormula, mutate(body, '(end - start - totalFlow) / denominator', '(end - start) / denominator'), 'DIETZ_FORMULA');
killed(checkTemporal, mutate(body, 'txMs <= startMs || txMs > endMs', 'txMs <= startMs'), 'DIETZ_TIME_WINDOW');

const anchor='2026-12-05', now='2026-12-11T00:00:00Z';
const p={as_of:anchor,generated_at:'2026-12-06T00:00:00Z',source_version:'test-v1',source_sha256:'a'.repeat(64)};
const facts={RET_DIETZ:{id:'RET_DIETZ',unit:'%',value:0}};
function preview(provenance) {
  // Isolated preview contract, not strict production admission.
  return buildEvidencePreview(facts, provenance, {anchor,now,strict:false});
}
const good=preview({RET_DIETZ:p});
assert.equal(good.rows.find(r=>r.id==='RET_DIETZ').value,0);
const future=preview({RET_DIETZ:{...p,generated_at:'2026-12-12T00:00:00Z'}});
const row=future.rows.find(r=>r.id==='RET_DIETZ');
assert.equal(row.reason,'FUTURE_SOURCE');
assert.equal(row.value,null);
assert.equal(row.status,'BLOCKED');
assert.equal(future.execution_permission,false);
assert.deepEqual(future.ranking_rows,[]);
console.log('DEV financial TDD: real Dietz formula/time checks, 2/2 targeted mutants rejected, future evidence blocked');
