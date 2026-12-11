import {buildEvidencePreview} from '../assets/js/agent-evidence-v190.mjs';
import {reviewComparison} from '../assets/js/agent-cro-review-v191.mjs';
let input='';
for await(const chunk of process.stdin)input+=chunk;
try{
 const x=JSON.parse(input);
 const preview=buildEvidencePreview(x.registry,x.provenance,{anchor:x.anchor,now:x.now});
 const result=x.legacy?{...preview,cro_review:reviewComparison(preview,x.legacy)}:preview;
 process.stdout.write(JSON.stringify(result));
}catch{
 process.stderr.write('EVIDENCE_PREVIEW_BLOCKED\n');
 process.exitCode=1;
}
