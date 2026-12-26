import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const source=readFileSync('assets/js/src/app.bundle.source.js','utf8');
const start=source.indexOf('const mcResearchState = computed(');
assert.ok(start>=0);
const state=new Function('performanceAttribution','computed',source.slice(start,source.indexOf('const mcOptReportReadStatus',start))+'return mcResearchState;');
const read=value=>state({value},get=>get());
const mc={research_only:true,execution_permission:false,status:'RESEARCH_ONLY'};
assert.equal(read(null).status,'尚無私人報告');
assert.equal(read({}).status,'本期未包含');
for(const mode of ['BASE','ECON']){
    assert.equal(read({ops_metadata:{mode}}).status,'本期未啟用');
}
for(const state of ['STALE_NOT_ACTIVE','STALE_RETENTION_SIZE_LIMIT']){
    assert.equal(read({ops_metadata:{modules:{monte_carlo_research:{state}}}}).status,'舊結果已失效');
}
assert.equal(read({monte_carlo_research:mc}).status,'RESEARCH_ONLY');
assert.equal(read({monte_carlo_research:{...mc,status:'BLOCKED'}}).status,'BLOCKED');
assert.equal(read({monte_carlo_research:{...mc,status:'BLOCKED',reason:'PRIVATE_RESEARCH_BUILD_FAILED'}}).status,'報告產生失敗');
assert.equal(read({monte_carlo_research:{...mc,execution_permission:true}}).status,'無法顯示');
assert.equal(read({monte_carlo_research:{...mc,research_only:false}}).status,'無法顯示');
