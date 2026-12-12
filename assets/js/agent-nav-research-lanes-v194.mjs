// Read-only private receipt validation. No research lane can promote a CRO metric.
const bases=['CERTIFIED_ACTUAL','RECORDED_HISTORICAL','RECONSTRUCTED_HISTORICAL'];
const reasons=new Set(['OK','SOURCE_UNAVAILABLE','DAILY_GAP','NEGATIVE_IMPLIED_CASH','INCOMPLETE_MARKS','NO_VALID_RECORDED_ANCHOR','NONPOSITIVE_NAV','IDENTITY_OR_FLOW_MISMATCH','DIETZ_INVALID']);
const finite=v=>typeof v==='number'&&Number.isFinite(v);
const near=(a,b)=>a===null&&b===null||finite(a)&&finite(b)&&Math.abs(a-b)<=1e-7+1e-8*Math.max(Math.abs(a),Math.abs(b));
const mean=xs=>xs.reduce((a,b)=>a+b,0)/xs.length;
const safe=x=>finite(x)?x:null;
export function metrics(xs,rf){
 const n=xs.length,l=xs.reduce((a,b)=>a+Math.log1p(b),0);
 const cumulative=n?safe(100*Math.expm1(l)):null,annual=n>=2?safe(100*Math.expm1(l*365.25/(7*n))):null;
 const m=n?mean(xs):0,sd=n>=2?Math.sqrt(xs.reduce((a,b)=>a+(b-m)**2,0)/(n-1)):null;
 return {weeks:n,linked_dietz_pct:cumulative,annualized_dietz_pct:annual,
  annualized_vol_pct:sd===null?null:safe(sd*Math.sqrt(52)*100),
  sharpe:sd>1e-12?safe((m-Math.expm1(Math.log1p(rf/100)/52))/sd*Math.sqrt(52)):null};
}
const exactKeys=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
export function validateNavResearchLanes(v,a,selection){
 if(!a||!v||v.version!=='CRO_NAV_LANES_V194'||v.nav_date!==a.nav_date||v.research_only!==true||v.execution_permission!==false||v.ranking_permission!==false||
  !finite(v.rf_pct)||v.rf_pct<=-100||!Array.isArray(a.anchors)||a.anchors.length!==53||!Array.isArray(v.rows)||v.rows.length!==52||
  !Array.isArray(v.lanes)||v.lanes.length!==3||!Array.isArray(v.comparisons)||v.comparisons.length!==3)return false;
 const source=v.reconstruction_source;
 if(source==='VERIFIED_ECON_DETAIL'){if(typeof v.detail_sha256!=='string'||!/^[a-f0-9]{64}$/.test(v.detail_sha256))return false;}
 else if(source!=='UNAVAILABLE'||v.detail_sha256!==null)return false;
 for(let i=0;i<52;i++){
  const r=v.rows[i];
  if(!Array.isArray(r)||r.length!==6||r[0]!==a.anchors[i][0]||!reasons.has(r[4])||
   !r.slice(1,4).every(x=>x===null||finite(x)&&x>-1)||!(r[5]===null||finite(r[5]))||
   (r[1]!==null)!==(i<a.verified_weeks)||(i<a.verified_weeks&&r[1]!==r[2])||
   (r[3]!==null)!==(r[4]==='OK'))return false;
  if(source==='UNAVAILABLE'&&(r[3]!==null||r[5]!==null||r[4]!=='SOURCE_UNAVAILABLE'))return false;
  if(r[2]!==null&&a.anchors.slice(i,i+2).some(x=>['NAV_MISSING','NAV_DUPLICATE'].includes(x[1])))return false;
 }
 for(let k=1;k<=3;k++){
  const xs=[];for(const r of v.rows){if(r[k]===null)break;xs.push(r[k]);}
  const l=v.lanes[k-1],m=metrics(xs,v.rf_pct),n=xs.length;
  if(!exactKeys(l,['basis','valid_intervals','start','end','weeks','linked_dietz_pct','annualized_dietz_pct','annualized_vol_pct','sharpe','qualification'])||
   l.basis!==bases[k-1]||l.valid_intervals!==v.rows.filter(r=>r[k]!==null).length||
   l.start!==(n?a.anchors[n][0]:null)||l.end!==(n?v.nav_date:null)||l.weeks!==n||
   l.qualification!==(k===1?'ACTUAL_POLICY_ONLY':'DIAGNOSTIC_ONLY')||
   Object.keys(m).some(key=>!near(l[key],m[key])))return false;
 }
 for(const [index,[i,j]] of [[1,2],[1,3],[2,3]].entries()){
  const c=v.comparisons[index],d=v.rows.filter(r=>r[i]!==null&&r[j]!==null).map(r=>100*(r[j]-r[i]));
  if(!exactKeys(c,['left','right','matched_weeks','mean_diff_pp','mean_abs_diff_pp','max_abs_diff_pp'])||
   c.left!==bases[i-1]||c.right!==bases[j-1]||c.matched_weeks!==d.length||
   !near(c.mean_diff_pp,d.length?mean(d):null)||!near(c.mean_abs_diff_pp,d.length?mean(d.map(Math.abs)):null)||
   !near(c.max_abs_diff_pp,d.length?Math.max(...d.map(Math.abs)):null))return false;
 }
 const stats=selection?.statistical_governance?.rows,keys={RET_DIETZ:'annualized_dietz_pct',EFF_VOL:'annualized_vol_pct',EFF_SHARPE:'sharpe'};
 if(!Array.isArray(stats)||stats.some(r=>Object.hasOwn(keys,r.id)&&
  (!finite(v.lanes[0][keys[r.id]])||!finite(r.value)||Math.abs(v.lanes[0][keys[r.id]]-r.value)>Math.max(.0051,1e-5*Math.max(Math.abs(v.lanes[0][keys[r.id]]),Math.abs(r.value))))))return false;
 const g=v.rows.filter(r=>r[5]!==null).map(r=>Math.abs(r[5])),r=v.nav_residuals;
 return exactKeys(r,['matched_endpoints','mean_abs_nav_diff_pct','max_abs_nav_diff_pct'])&&r.matched_endpoints===g.length&&
  near(r.mean_abs_nav_diff_pct,g.length?mean(g):null)&&near(r.max_abs_nav_diff_pct,g.length?Math.max(...g):null);
}
