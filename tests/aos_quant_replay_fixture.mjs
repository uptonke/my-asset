// Test-only cross-language bridge. Never used by a production caller.
import {replayEvidence} from '../aos/quant_tool_adapters_v021.mjs';
let raw='';
for await(const chunk of process.stdin){
 raw+=chunk;
 if(raw.length>262144)throw Error('TEST_INPUT_SIZE');
}
try{
 const x=JSON.parse(raw);
 process.stdout.write(JSON.stringify(replayEvidence(x.name,x.arguments,x.manifest,x.context)));
}catch{
 process.stderr.write('SYNTHETIC_REPLAY_BLOCKED\n');
 process.exitCode=1;
}
