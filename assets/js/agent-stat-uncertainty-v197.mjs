// Shared deterministic statistical research engine. No decision or ranking permission.
import {metrics} from './agent-nav-research-lanes-v194.mjs';
export const VERSION='CRO_STAT_UNCERTAINTY_V197';
const DAY=86400000,WEEK=7*DAY,MIN=26,FORMAL=52,DRAWS=1000,SEED=1972026;
const mean=x=>x.reduce((a,b)=>a+b,0)/x.length;
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const clean=x=>finite(x)?Math.round(x*1e9)/1e9:null;
const cdf=x=>{const t=1/(1+.2316419*Math.abs(x)),d=.3989422804014327*Math.exp(-x*x/2),p=1-d*t*(.31938153+t*(-.356563782+t*(1.781477937+t*(-1.821255978+t*1.330274429))));return x>=0?p:1-p;};
function quantile(xs,q){const a=xs.slice().sort((x,y)=>x-y),i=(a.length-1)*q,k=Math.floor(i);return clean(a[k]+(a[Math.min(k+1,a.length-1)]-a[k])*(i-k));}
function boot(xs,rf,b){
 const n=xs.length,groups=[[],[],[]];let state=SEED;
 for(let k=0;k<DRAWS;k++){
  const r=[];while(r.length<n){state=(Math.imul(1664525,state)+1013904223)>>>0;const s=Math.floor(state/4294967296*(n-b+1));r.push(...xs.slice(s,s+b));}
  const m=metrics(r.slice(0,n),rf);
  [m.annualized_dietz_pct,m.annualized_vol_pct,m.sharpe].forEach((v,i)=>{if(finite(v))groups[i].push(v);});
 }
 return {block_weeks:b,draws:DRAWS,intervals:groups.map(g=>({valid_draws:g.length,ci95:g.length>=950?[quantile(g,.025),quantile(g,.975)]:null}))};
}
function hac(xs,lag){
 const n=xs.length,m=mean(xs),d=xs.map(x=>x-m);
 const gamma=k=>d.slice(k).reduce((s,x,i)=>s+x*d[i],0)/n;
 const g0=gamma(0);if(g0<=1e-24)return null;
 let lrv=g0;for(let k=1;k<=lag;k++)lrv+=2*(1-k/(lag+1))*gamma(k);
 if(!finite(lrv)||lrv<=1e-24)return null;
 const se=Math.sqrt(lrv/n),z=m/se;
 return {lag_weeks:lag,annual_arithmetic_excess_mean_pct:clean(m*5200),annual_excess_mean_ci95:[clean((m-1.95996398454*se)*5200),clean((m+1.95996398454*se)*5200)],mean_se_weekly_pct:clean(se*100),effective_n_capped:clean(Math.min(n,n*g0/lrv)),p_one_sided_positive:clean(1-cdf(z))};
}
function psr(xs,rf){
 const n=xs.length,m=mean(xs),d=xs.map(x=>x-m),m2=mean(d.map(x=>x*x));
 if(m2<=1e-24)return null;
 const sr=(m-Math.expm1(Math.log1p(rf/100)/52))/Math.sqrt(m2*n/(n-1));
 const skew=mean(d.map(x=>x**3))/m2**1.5,kurt=mean(d.map(x=>x**4))/m2**2;
 const term=1-skew*sr+(kurt-1)*sr*sr/4;if(!finite(term)||term<=0)return null;
 const p=cdf(sr/Math.sqrt(term/(n-1))),need=sr>0?Math.ceil(1+term*(1.64485362695147/sr)**2):null;
 return {weekly_sharpe:clean(sr),skew:clean(skew),kurtosis:clean(kurt),psr_zero_pct:clean(p*100),min_track_weeks:Number.isSafeInteger(need)?Math.max(2,need):null,assumption:'IID_MOMENT_APPROXIMATION'};
}
function lane(id,raw,end,rf,actual){
 const newest=[];for(const x of raw){if(x===null)break;if(!finite(x)||x<=-1)throw Error('RETURN');newest.push(x);}
 const xs=newest.reverse(),n=xs.length,point=metrics(xs,rf),eligible=n>=MIN&&finite(point.sharpe);
 const status=n<MIN?'INSUFFICIENT_SAMPLE':!eligible?'DEGENERATE_SAMPLE':'DIAGNOSTIC_ONLY';
 return {id,weeks:n,start:n?new Date(end-n*WEEK).toISOString().slice(0,10):null,end:n?new Date(end).toISOString().slice(0,10):null,
  point, status,actual_policy_weeks_met:actual&&n>=FORMAL,formal_inference_permission:false,
  bootstrap:eligible?[2,4,8].map(b=>boot(xs,rf,b)):[],hac:eligible?[1,4].map(k=>hac(xs.map(x=>x-Math.expm1(Math.log1p(rf/100)/52)),k)):[],
  psr:eligible?psr(xs,rf):null,dsr_status:'BLOCKED_NO_TRIAL_REGISTRY',remaining_52:Math.max(0,FORMAL-n)};
}
export function buildUncertainty(detail,identity){
 const h=detail?.health,l=h?.nav_research_lanes,v=h?.nav_remediation;
 if(!l||detail.nav_date!==l.nav_date||!Array.isArray(l.rows)||l.rows.length!==52||!finite(l.rf_pct)||l.rf_pct<=-100)throw Error('SOURCE_UNAVAILABLE');
 const end=Date.parse(l.nav_date);
 if(!finite(end)||l.rows.some((r,i)=>r[0]!==new Date(end-i*WEEK).toISOString().slice(0,10)))throw Error('DATE_GRID');
 const raw=[1,2,3].map(i=>l.rows.map(r=>r[i]));
 const rows=['CERTIFIED_ACTUAL','RECORDED_HISTORICAL','RECONSTRUCTED_HISTORICAL'].map((id,i)=>lane(id,raw[i],end,l.rf_pct,i===0));
 if(v){
  if(v.nav_date!==l.nav_date||v.detail_sha256!==l.detail_sha256||v.ranking_permission!==false||v.pit_permission!==false)throw Error('SOURCE_MISMATCH');
  const ids=['BASELINE','OFFSET_PLUS_5000','OFFSET_PLUS_10000','WINDOW_MINIMUM_OFFSET'];
  if(!Array.isArray(v.preview_returns)||v.preview_returns.length!==4||v.preview_returns.some(x=>!Array.isArray(x)||x.length!==52))throw Error('SOURCE_MISMATCH');
  ids.forEach((id,i)=>{raw.push(v.preview_returns[i]);rows.push(lane('HYBRID_'+id,v.preview_returns[i],end,l.rf_pct,false));});
 }
 // Fixed family, no choice of best scenario; Holm is exploratory HAC mean test, not DSR or formal promotion.
 const tests=rows.flatMap((r,i)=>r.hac[1]?[{i,p:r.hac[1].p_one_sided_positive}]:[]).sort((a,b)=>a.p-b.p||a.i-b.i);
 let last=0;const holm=rows.map(r=>({id:r.id,adjusted_p:null}));
 tests.forEach((t,i)=>{last=Math.max(last,Math.min(1,t.p*(7-i)));holm[t.i].adjusted_p=clean(last);});
 const paired=rows.flatMap((r,i)=>{
  if(i===1)return [];
  const diffs=[];for(let j=0;j<52;j++){if(raw[i][j]===null||raw[1][j]===null)break;diffs.push(100*(raw[i][j]-raw[1][j]));}
  const n=diffs.length,ds=diffs.reverse(),draws=[];let state=SEED;
  if(n>=MIN)for(let k=0;k<DRAWS;k++){const x=[];while(x.length<n){state=(Math.imul(1664525,state)+1013904223)>>>0;const a=Math.floor(state/4294967296*(n-4+1));x.push(...ds.slice(a,a+4));}draws.push(mean(x.slice(0,n)));}
  return [{id:r.id,reference:'RECORDED_HISTORICAL',weeks:n,start:n?new Date(end-n*WEEK).toISOString().slice(0,10):null,end:n?l.nav_date:null,mean_weekly_diff_pp:n?clean(mean(ds)):null,paired_block4_ci95_pp:draws.length?[quantile(draws,.025),quantile(draws,.975)]:null}];
 });
 return {version:VERSION,nav_date:l.nav_date,run_id:String(identity.run_id),run_attempt:identity.run_attempt,detail_sha256:l.detail_sha256,rf_pct:l.rf_pct,
  bootstrap_draws:DRAWS,bootstrap_seed:SEED,diagnostic_min_weeks:MIN,policy_min_weeks:FORMAL,rows,holm_family_size:7,holm_available_tests:tests.length,holm,paired,
  dsr_status:'BLOCKED_NO_TRIAL_REGISTRY',research_only:true,ranking_permission:false,execution_permission:false,ledger_write_permission:false,pit_permission:false};
}
const same=(a,b)=>{if(a===b)return true;if(finite(a)&&finite(b))return Math.abs(a-b)<=1e-7+1e-8*Math.max(Math.abs(a),Math.abs(b));if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;const k=Object.keys(a);return k.length===Object.keys(b).length&&k.every(x=>Object.hasOwn(b,x)&&same(a[x],b[x]));};
export function validateUncertainty(v,detail,identity){try{return same(v,buildUncertainty(detail,identity));}catch{return false;}}
