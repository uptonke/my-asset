import test from 'node:test';
import assert from 'node:assert/strict';
import {validIdentity,exactPublication,admissionDecision} from '../supabase/functions/perf-report-control-v100/dispatch-contract-v103.mjs';
const identity={request_id:'12345678-1234-1234-1234-123456789abc',run_id:42,attempt:1,head_sha:'a'.repeat(40),source_fingerprint:'b'.repeat(64)};
const receipt={...identity,report_id:'87654321-4321-4321-4321-abcdef123456',detail_sha256:'c'.repeat(64)};
test('exact synthetic report binding',()=>{
 assert.equal(validIdentity(identity),true);
 assert.equal(exactPublication(identity,receipt,{...receipt}),true);
 for(const [key,value] of Object.entries({request_id:'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',run_id:43,attempt:2,head_sha:'d'.repeat(40),source_fingerprint:'e'.repeat(64),report_id:'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',detail_sha256:'f'.repeat(64)})){
  assert.equal(exactPublication(identity,receipt,{...receipt,[key]:value}),false,key);
  if(Object.hasOwn(identity,key))assert.equal(exactPublication(identity,{...receipt,[key]:value},{...receipt,[key]:value}),false,key);
 }
});
test('malformed evidence and unsupported fields deny',()=>{
 for(const v of [null,{}, {...receipt,attempt:'1'}, {...receipt,run_id:0}, {...receipt,extra:true}, {...receipt,detail_sha256:'x'.repeat(64)}])assert.equal(exactPublication(identity,v,receipt),false);
});
test('all gates required; no live admission even if all are true',()=>{
 const gates={sharedLeaseVerified:true,dedicatedActorVerified:true,baseContractVerified:true,publisherBindingVerified:true};
 assert.equal(admissionDecision(gates),'OFFLINE_CONTRACT_ONLY');
 for(const k of Object.keys(gates))assert.equal(admissionDecision({...gates,[k]:false}),'BLOCKED');
 assert.equal(admissionDecision(),'BLOCKED');
});
