// Fixed synthetic worker; never a shell or live data connector.
import {replayEvidence} from './quant_tool_adapters_v021.mjs';
const chunks=[];let size=0;
try{
 for await(const chunk of process.stdin){
  size+=chunk.length;
  if(size>1048576)throw Error('WORKER_SIZE');
  chunks.push(chunk);
 }
 const x=JSON.parse(Buffer.concat(chunks).toString('utf8'));
 if(Object.keys(x).length!==4||!['name','arguments','manifest','context'].every(k=>Object.hasOwn(x,k)))throw Error('WORKER_FIELDS');
 const output=JSON.stringify(replayEvidence(x.name,x.arguments,x.manifest,x.context));
 if(Buffer.byteLength(output)>262144)throw Error('WORKER_OUTPUT_SIZE');
 process.stdout.write(output);
}catch{
 process.stderr.write('SYNTHETIC_REPLAY_BLOCKED\n');
 process.exitCode=1;
}
