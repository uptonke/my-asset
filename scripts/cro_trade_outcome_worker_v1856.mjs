import {tradeWeek} from './cro_trade_outcome_v1856.mjs';
let raw='';for await(const chunk of process.stdin)raw+=chunk;
try{process.stdout.write(JSON.stringify(tradeWeek(JSON.parse(raw))));}catch(_){process.stdout.write(JSON.stringify({status:'UNAVAILABLE',reason:'WEEK_ADAPTER_FAILURE'}));}
