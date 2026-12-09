import {evaluateArchived} from './cro_counterfactual_v1710.mjs';
let text='';
for await(const chunk of process.stdin)text+=chunk;
try{process.stdout.write(JSON.stringify(evaluateArchived(JSON.parse(text))));}
catch(_){process.stderr.write('COUNTERFACTUAL_EVALUATOR_FAILED\n');process.exitCode=1;}
