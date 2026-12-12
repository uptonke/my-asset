import {buildEvidencePreview} from '../assets/js/agent-evidence-v190.mjs';
import {reviewComparison} from '../assets/js/agent-cro-review-v191.mjs';
import {buildSelectionPreview,validateSelection,CONTRACT} from '../assets/js/agent-cro-selection-v191.mjs';
let input='';
for await(const chunk of process.stdin)input+=chunk;
try{
 const x=JSON.parse(input);
 const preview=buildEvidencePreview(x.registry,x.provenance,{anchor:x.anchor,now:x.now});
 let result=preview;
 if(x.legacy){
  const cr=reviewComparison(preview,x.legacy),selection=buildSelectionPreview(preview,x.legacy,cr);
  if(selection.schema&&!validateSelection(JSON.stringify({contract:CONTRACT,focus_ids:selection.rule_focus}),selection))throw Error('SELECTION_PARITY');
  result={...preview,cro_review:cr,cro_selection:{contract:CONTRACT,provider_permission:false,execution_permission:false,
   eligible_count:selection.rows.length,statistical_governance:selection.statistical_governance,legacy_details:selection.legacy_details,review_details:selection.review_details}};
 }
 process.stdout.write(JSON.stringify(result));
}catch{
 process.stderr.write('EVIDENCE_PREVIEW_BLOCKED\n');
 process.exitCode=1;
}
