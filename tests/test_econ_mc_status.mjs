import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const source=readFileSync('assets/js/src/app.bundle.source.js','utf8');
const start=source.indexOf('const mcResearchState = computed(');
assert.ok(start>=0);
const state=new Function('performanceAttribution','computed',source.slice(start,source.indexOf('const econSelectedAsset =',start))+'return mcResearchState;');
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

const weeklyStart=source.indexOf('function weeklyResearchStatus(');
assert.ok(weeklyStart>=0);
const weekly=new Function(source.slice(source.indexOf("const econPages ="),source.indexOf("const econPage ="))+source.slice(weeklyStart,source.indexOf('const weeklyResearch =',weeklyStart))+'return weeklyResearchStatus;')();
const report={nav_as_of:'2026-01-10',pnl:{SI:{end:'2026-01-10',end_nav_twd:1234}},
    financial_econometrics:mc,monte_carlo_research:mc,
    monte_carlo_prospective:{...mc,status:'WEEK_ALREADY_ARCHIVED'},
    monte_carlo_dcc_prospective:{...mc,trade_signal_enabled:false,status:'WAITING_FOR_FRESH_WEEK'}};
const snapshot=value=>weekly(value,read(value).status,'尚未載入');
assert.equal(snapshot(null).nav,null);
assert.equal(snapshot(report).nav,1234);
assert.equal(snapshot({...report,nav_as_of:'2026-01-11'}).nav,null);
assert.deepEqual(snapshot(report).rows.map(r=>r.tone),['ok','ok','ok','pending','idle']);
assert.equal(snapshot({...report,monte_carlo_dcc_prospective:{...report.monte_carlo_dcc_prospective,trade_signal_enabled:true}}).rows[3].tone,'blocked');
assert.match(snapshot({...report,monte_carlo_research:{...mc,status:'BLOCKED'}}).summary,/蒙地卡羅/);
assert.equal(snapshot({...report,financial_econometrics:{...mc,status:'UNKNOWN'}}).rows[0].tone,'pending');
assert.equal(weekly(report,read(report).status,'正式推論受阻').rows[4].tone,'blocked');
