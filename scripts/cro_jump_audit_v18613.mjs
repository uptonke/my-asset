import {checkLegacyFull} from '../assets/js/cro-jump-witness-v18613.mjs';
let raw='';for await(const chunk of process.stdin)raw+=chunk;
try{const d=JSON.parse(raw);if(!checkLegacyFull(d.shocks,d.terminal,d.expected))throw Error('MISMATCH');process.stdout.write('PASS');}catch{process.exitCode=1;}
