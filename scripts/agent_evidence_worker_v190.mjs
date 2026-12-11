import {buildEvidencePreview} from '../assets/js/agent-evidence-v190.mjs';
let input='';
for await(const chunk of process.stdin)input+=chunk;
try{
 const x=JSON.parse(input);
 process.stdout.write(JSON.stringify(buildEvidencePreview(x.registry,x.provenance,{anchor:x.anchor,now:x.now})));
}catch{
 process.stderr.write('EVIDENCE_PREVIEW_BLOCKED\n');
 process.exitCode=1;
}
