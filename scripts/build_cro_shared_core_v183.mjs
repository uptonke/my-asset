// Regenerate the pure shared mirror or check exact byte parity with browser production.
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
const root=new URL('../',import.meta.url);
const src=fs.readFileSync(new URL('assets/js/src/app.bundle.source.js',root),'utf8');
const bundle=fs.readFileSync(new URL('assets/js/app.bundle.js',root),'utf8');
if(src!==bundle)throw Error('Browser source/bundle mismatch');
const parts=[["const CRO_GROUPS=","function croRender("],["const CRO_V130=","function croReviewChecks("],["function normCdf(","function computeDSR("],["        function validatedXirr(","        watch([enrichedHistory, riskParams, dataFrequency]"],["function currentReturnInputs(","function fullRolling12m("],["function croCompact(","function croCompression("]];
const slice=(s,a,b)=>{const i=s.indexOf(a),j=s.indexOf(b,i+1);if(i<0||j<=i||s.indexOf(a,i+1)>=0)throw Error('bad source marker '+a);return s.slice(i,j).trimEnd();};
const dietz=slice(src,'        function modifiedDietzPeriod(','        // Modified Dietz 週期報酬');
const extra=[["        function buildSelfFinancingRebalancePlan(","        const rebalanceCockpitRows ="],["function getJumpParamsForAsset(","function simulateGbmVsJumpPaths("]].map(([a,b])=>slice(src,a,b)).join("\n\n");
const out="// GENERATED from assets/js/src/app.bundle.source.js; do not edit manually.\nclass CroError extends Error {constructor(code){super(code);this.code=code;}}\n"+parts.map(([a,b])=>slice(src,a,b)).join("\n\n")+"\n\nfunction makeDietz(ledger){const transactions={value:ledger};\n"+dietz+"\nreturn modifiedDietzPeriod;\n}\n"+extra+"\nexport {croRegistry,croFocusCandidates,croRankRules,croCompareRanks,croCompact,croValidateSelection,croFixedWeekly,croWeeklyRisk,computePSR,computeMinTrackRecordLength95,validatedXirr,compatibleAlphaCache,croCommonEligible,makeDietz,buildSelfFinancingRebalancePlan,getEffectiveJumpParams,simulateJumpDiffusionMoments};\n";
const dest=fileURLToPath(new URL('scripts/cro_shared_core_v183.mjs',root));
if(process.argv.includes('--check')){if(fs.readFileSync(dest,'utf8')!==out)throw Error('CRO server/browser source drift; regenerate and review');console.log('CRO shared source parity passed');}
else fs.writeFileSync(dest,out);
