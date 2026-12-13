// No network or private data. Inspect only the existing canonical exports.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {VERSION,METRICS,SOURCE_CONTRACTS} from '../assets/js/agent-evidence-v190.mjs';
const catalog=JSON.parse(readFileSync(new URL('../aos/quant_tool_catalog_v020.json',import.meta.url),'utf8'));
assert.equal(catalog.canonical_registry.version,VERSION);
let count=0;
const seen=new Set();
for(const t of catalog.tools){
 assert.ok(!seen.has(t.name));seen.add(t.name);
 assert.ok(readFileSync(new URL('../'+t.source.path,import.meta.url),'utf8').includes('def '+t.source.entry+'('));
 if(t.state==='UNBOUND'){assert.deepEqual(t.metrics,[]);continue;}
 assert.equal(t.state,'PROPOSED_RECEIPT_READ');
 assert.ok(t.metrics.length>0);
 for(const m of t.metrics){
  const canonical=METRICS[m.id],source=SOURCE_CONTRACTS[m.id];
  assert.ok(canonical&&source);
  assert.deepEqual(m,{id:m.id,module:canonical.module,unit:canonical.unit,...source});
  assert.ok(t.modules.includes(m.module));count++;
 }
}
assert.equal(seen.size,12);
assert.equal(count,50);
console.log('AOS_QUANT_REGISTRY_PARITY_OK tools='+seen.size+' metric_bindings='+count);
