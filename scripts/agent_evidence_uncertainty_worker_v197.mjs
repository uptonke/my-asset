import fs from 'node:fs';
import {buildUncertainty} from '../assets/js/agent-stat-uncertainty-v197.mjs';
try{
 const {detail,identity}=JSON.parse(fs.readFileSync(0,'utf8'));
 process.stdout.write(JSON.stringify(buildUncertainty(detail,identity)));
}catch{process.stderr.write('STAT_UNCERTAINTY_BLOCKED');process.exitCode=1;}
