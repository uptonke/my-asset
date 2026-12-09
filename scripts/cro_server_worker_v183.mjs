import {buildServerCRO} from './cro_server_adapter_v183.mjs';
let input='';for await(const chunk of process.stdin)input+=chunk;
try{process.stdout.write(JSON.stringify(buildServerCRO(JSON.parse(input))));}catch(_){process.stderr.write('SERVER_CRO_CONTEXT_BLOCKED\n');process.exitCode=1;}
