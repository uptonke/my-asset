// V103 offline contract only. No network, credentials, persistence or dispatch authority.
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const sha = /^[0-9a-f]{40}$/;
const digest = /^[0-9a-f]{64}$/;
const positive = n => Number.isSafeInteger(n) && n > 0;
const exactKeys = (v, keys) => v !== null && typeof v === 'object' && !Array.isArray(v) && Object.keys(v).length === keys.length && keys.every(k => Object.hasOwn(v,k));
const identityKeys = ['request_id','run_id','attempt','head_sha','source_fingerprint'];
export function validIdentity(v) {
 return exactKeys(v,identityKeys) && typeof v.request_id === 'string' && uuid.test(v.request_id) &&
 positive(v.run_id) && positive(v.attempt) && typeof v.head_sha === 'string' && sha.test(v.head_sha) &&
 typeof v.source_fingerprint === 'string' && digest.test(v.source_fingerprint);
}
// A pure comparison, not authentication. Caller must obtain both identities from
// separately authenticated, immutable execution and publisher evidence.
export function exactPublication(expected, receipt, active) {
 const keys = [...identityKeys,'report_id','detail_sha256'];
 const valid = v => exactKeys(v,keys) && validIdentity(Object.fromEntries(identityKeys.map(k=>[k,v[k]]))) &&
 typeof v.report_id === 'string' && uuid.test(v.report_id) &&
 typeof v.detail_sha256 === 'string' && digest.test(v.detail_sha256);
 if (!validIdentity(expected) || !valid(receipt) || !valid(active)) return false;
 return identityKeys.every(k=>expected[k]===receipt[k]) && keys.every(k=>receipt[k]===active[k]);
}
// GitHub concurrency is not a global reservation. Only a future durable,
// shared coordinator can establish exclusivity; absent proof deny admission.
export function admissionDecision({sharedLeaseVerified=false, dedicatedActorVerified=false, baseContractVerified=false, publisherBindingVerified=false}={}) {
 if (sharedLeaseVerified!==true || dedicatedActorVerified!==true || baseContractVerified!==true || publisherBindingVerified!==true)
  return 'BLOCKED';
 return 'OFFLINE_CONTRACT_ONLY';
}
