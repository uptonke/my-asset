// Usage: node scripts/replay_agent_inference_v1812.mjs exported-record.json
import fs from 'node:fs';
import {auditReplay} from '../supabase/functions/agent-gemini-v1805/audit.mjs';
import {diagnoseGrouped} from '../supabase/functions/agent-gemini-v1805/proxy.mjs';
if(process.argv.length!==3)throw Error('Provide one private audit JSON file');
const row=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
console.log(JSON.stringify(auditReplay(row,diagnoseGrouped),null,2));
