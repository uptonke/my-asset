// Explicit b.5 candidate. Requires separate SQL migration and review.
// Default pinned review key is null; even flag=true cannot authorize a probe.
import {createPlannerGateway} from './planner.mjs';
import {createRuntimeAcceptanceGateway} from './runtime_acceptance_v110b3.mjs';
import {createReviewedAdmission,prepareV110B5,PINNED_REVIEW_JWK,snapshotReviewConfig} from './review_permit_v110b5.mjs';
import {createPermitConsumer,PINNED_REGISTRY_GENERATION_SHA256} from './permit_consumption.mjs';
// Injection is a trusted constructor/test seam, never an HTTP request field.
// Production entrypoint supplies no adapter or generation: fail closed.
export function createBoundGateway(env,fetcher=fetch,{reviewJwk=PINNED_REVIEW_JWK,inboundDeadlineMs=5000,consume,registryGeneration=PINNED_REGISTRY_GENERATION_SHA256,consumptionDeadlineMs=2000}={}){
 const options={bound:true,prepareRequest:prepareV110B5,inboundDeadlineMs,configurationSnapshot:()=>snapshotReviewConfig(env),
  consumePermit:createPermitConsumer({consume,generation:registryGeneration,deadlineMs:consumptionDeadlineMs})};
 const probe=createPlannerGateway(env,fetcher,createReviewedAdmission(env,{reviewJwk}),options);
 const diagnostic=createRuntimeAcceptanceGateway(env,fetcher,options);
 return req=>env('AOS_GEMINI_ENABLED')==='false'?diagnostic(req):probe(req);
}
