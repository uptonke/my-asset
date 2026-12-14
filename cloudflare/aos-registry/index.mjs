import {DurableObject} from 'cloudflare:workers';
import {handleRegistryRequest,routeRequest} from './registry.mjs';
export class PermitRegistry extends DurableObject {
 async fetch(request){return handleRegistryRequest(request,this.env,this.ctx.storage);}
}
export default {fetch:routeRequest};
