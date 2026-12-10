import {verifyMetrics,replayWitness} from '../assets/js/cro-research-preview-v18612.mjs';
let raw='';for await(const chunk of process.stdin)raw+=chunk;
try {
 const d=JSON.parse(raw);
 if(d.terminal.length!==20000||d.drawdown.length!==20000||!verifyMetrics(d.terminal,d.drawdown,d.expected)||!replayWitness(d.witness))throw Error('PARITY_FAILED');
 process.stdout.write('PASS');
} catch {process.exitCode=1;}
