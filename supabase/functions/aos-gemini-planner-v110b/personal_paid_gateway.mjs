// Manual candidate: owner public verification key only. Registry pins unset; no admission.
import {createPlannerGateway} from './planner.mjs';
import {createBoundDiagnosticGateway} from './diagnostic_gateway_v110b7.mjs';
import {prepareV110B5} from './review_permit_v110b5.mjs';
import {createPermitConsumer} from './permit_consumption.mjs';
import {createRegistryHttpAdapter} from './registry_http_adapter.mjs';
import {createPersonalAdmission,personalSnapshot,validPins} from './personal_paid_admission.mjs';
import {PROFILE} from './personal_paid_cost.mjs';
export const PERSONAL_PINS=Object.freeze({
 reviewJwk:Object.freeze({
  kty:'EC',crv:'P-256',
  x:'-zlFZhx3SE_RSP8IXs89R5b_Ez1Qv_XsilHloeBRSb0',
  y:'us7n64-8R4XK01oPPJlBDS8OnmWu5_8vTluKzZgm-Es',
  ext:true,key_ops:Object.freeze(['verify'])
 }),
 endpoint:null,generation:null
});
export function createPersonalPaidGateway(env,fetcher=fetch,{pins=PERSONAL_PINS,consumptionDeadlineMs=2000}={}){
 // Only trusted source/test constructor can supply pins. Freeze copied config.
 const pinned=Object.freeze({...pins,reviewJwk:pins?.reviewJwk?Object.freeze({...pins.reviewJwk,key_ops:pins.reviewJwk.key_ops===undefined?undefined:Object.freeze([...pins.reviewJwk.key_ops])}):null});
 const diagnostic=createBoundDiagnosticGateway(env,fetcher);
 return req=>{
  if(env('AOS_GEMINI_ENABLED')!=='true'||env('AOS_GEMINI_PROFILE')!==PROFILE||!validPins(pinned))return diagnostic(req);
  const secret=env('AOS_REGISTRY_CONSUMER_KEY');
  const consume=createRegistryHttpAdapter({endpoint:pinned.endpoint,generation:pinned.generation,secret,fetcher});
  const options={bound:true,prepareRequest:prepareV110B5,configurationSnapshot:()=>personalSnapshot(env),consumePermit:createPermitConsumer({consume,generation:pinned.generation,deadlineMs:consumptionDeadlineMs})};
  return createPlannerGateway(env,fetcher,createPersonalAdmission(env,pinned,{consumerKey:secret}),options)(req);
 };
}
