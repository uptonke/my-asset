// Private diagnostic receipt: independent arithmetic replay, never a PIT/market revalidation.
import {metrics} from './agent-nav-research-lanes-v194.mjs';
const DAY=86400000,WEEK=7*DAY,EPS=1e-8;
const bases=['CERTIFIED_ACTUAL','RECORDED_HISTORICAL','RECONSTRUCTED_HISTORICAL'];
const ids=['BASELINE','OFFSET_PLUS_5000','OFFSET_PLUS_10000','WINDOW_MINIMUM_OFFSET'];
const num=x=>typeof x==='number'&&Number.isFinite(x);
const count=x=>Number.isSafeInteger(x)&&x>=0;
const near=(a,b,tol=1e-7)=>a===b||num(a)&&num(b)&&Math.abs(a-b)<=tol+1e-8*Math.max(Math.abs(a),Math.abs(b));
const same=(a,b)=>{
 if(num(a)&&num(b))return near(a,b);
 if(a===b)return true;
 if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;
 const keys=Object.keys(a);return keys.length===Object.keys(b).length&&keys.every(k=>Object.hasOwn(b,k)&&same(a[k],b[k]));
};
const iso=t=>new Date(t).toISOString().slice(0,10);
const date=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&num(Date.parse(s))&&iso(Date.parse(s))===s?Date.parse(s):NaN;
const mean=xs=>xs.length?xs.reduce((a,b)=>a+b,0)/xs.length:null;
export function windows(xs,end,rf){
 const segments=[];for(let i=0;i<xs.length;){
  if(xs[i]===null){i++;continue;}const a=i;while(i<xs.length&&xs[i]!==null)i++;segments.push([a,i]);
 }
 const one=p=>p?{start:iso(end-p[1]*WEEK),end:iso(end-p[0]*WEEK),...metrics(xs.slice(...p),rf)}:{start:null,end:null,...metrics([],rf)};
 let longest=null;for(const p of segments)if(!longest||p[1]-p[0]>longest[1]-longest[0])longest=p;
 return {valid_weeks:xs.filter(x=>x!==null).length,latest:one(segments[0]?.[0]===0?segments[0]:null),longest:one(longest)};
}
function proofOK(p,t,d,stamp){
 if(!p||p.version!=='2.4.13'||p.policy!=='crypto_usd_spot_utc_v2412'||p.instrument_id!==t||p.currency!=='USD'||
    p.basis!=='completed_utc_spot_close'||p.source!=='Coinbase Exchange spot USD'||p.cross_check_source!=='Kraken spot USD'||
    p.expected_session!==iso(d)||p.bucket_start_utc!==d/1000||p.bucket_end_utc!==(d+DAY)/1000||stamp<d+DAY||
    p.venue_limit!==.005||p.reference_limit!==.01||!count(p.overlap_count)||p.overlap_count<5||p.overlap_count>14||
    !num(p.coinbase_close)||p.coinbase_close<=0||!num(p.kraken_close)||p.kraken_close<=0)return false;
 const gap=Math.abs(p.coinbase_close-p.kraken_close)/((p.coinbase_close+p.kraken_close)/2);
 return num(p.target_gap)&&Math.abs(gap-p.target_gap)<=1e-12&&gap<=.005&&num(p.venue_max_gap)&&p.venue_max_gap>=0&&p.venue_max_gap<=.005&&p.venue_max_gap+1e-12>=gap&&
        num(p.reference_max_gap)&&p.reference_max_gap>=0&&p.reference_max_gap<=.01;
}
function dietz(ds,shift){
 if(!ds||ds.some(([mv,c])=>c+shift<-EPS||mv+c+shift<=0))return null;
 const a=ds[0][0]+ds[0][1]+shift,b=ds[7][0]+ds[7][1]+shift;
 let flow=0,weighted=0;for(let j=1;j<=7;j++){flow+=ds[j][2];weighted+=ds[j][2]*(7-j)/7;}
 const den=a+weighted,r=(b-a-flow)/den;return den>0&&num(r)&&r>-1?r:null;
}
export function validateNavRemediation(v,l,c){
 try{
  if(!v||!l||!c||v.version!=='CRO_NAV_REMEDIATION_V196'||v.nav_date!==l.nav_date||v.nav_date!==c.nav_date||v.detail_sha256!==l.detail_sha256||v.detail_sha256!==c.detail_sha256||
   v.research_only!==true||['execution_permission','ranking_permission','ledger_write_permission','pit_permission'].some(k=>v[k]!==false))return false;
  const end=date(v.nav_date),first=end-364*DAY,rf=l.rf_pct,root=v.cash_root;
  if(!num(end)||new Date(end).getUTCDay()!==6||!root||root.independent_cash_evidence!==false||
   !['post_anchor_days','zero_offset_negative_days','offset_only_negative_days'].every(k=>count(root[k]))||
   root.post_anchor_days!==[...c.daily_mask].filter(x=>x!=='U').length||root.zero_offset_negative_days>root.post_anchor_days||root.offset_only_negative_days>c.negative_days)return false;
  const within=d=>num(date(d))&&date(d)>=first&&date(d)<=end;
  if(!Array.isArray(root.largest_residuals)||root.largest_residuals.length>5||root.largest_residuals.some(r=>!Array.isArray(r)||r.length!==4||!within(r[0])||!num(r[1])||!num(r[2])||!count(r[3])))return false;
  if(!Array.isArray(root.capture_components)||root.capture_components.length>8||root.capture_components.some(r=>!Array.isArray(r)||r.length!==6||!within(r[0])||!r.slice(1).every(num)||Math.abs(r[1]-r.slice(2).reduce((a,b)=>a+b,0))>.011))return false;
  const reasons=['MISSING_PRICE','MISSING_SESSION_PRICE','MISSING_FX','MISSING_SESSION_FX','INVALID_PRICE','INVALID_FX','OTHER'];
  if(!count(v.gap_count)||!Array.isArray(v.gaps)||v.gaps.length!==Math.min(v.gap_count,24)||v.gaps.some(g=>!Array.isArray(g)||g.length!==3||!within(g[0])||typeof g[1]!=='string'||!g[1].length||g[1].length>48||!reasons.includes(g[2]))||
   new Set(v.gaps.map(g=>JSON.stringify(g))).size!==v.gaps.length)return false;
  if(!Array.isArray(v.patches)||v.patches.length>12)return false;
  const patches=new Map(),impacted=new Set();let prev=first-1;
  for(const p of v.patches){
   const d=date(p.date),stamp=Date.parse(p.captured_at);
   if(!within(p.date)||d>=end||d<=prev||new Date(d).getUTCDay()===6||p.capture_date!==iso(d+DAY)||!num(stamp)||
      p.basis!=='CAPTURED_FULL_DAY_MARKS_HYBRID'||!num(p.mark_twd)||p.mark_twd<=0||!num(p.cash_twd)||
      !Array.isArray(p.symbols)||!p.symbols.length||p.symbols.length>2||!p.symbols.every((t,i)=>['BTC-USD','ETH-USD'].includes(t)&&(i===0||p.symbols[i-1]<t))||
      !Array.isArray(p.proofs)||p.proofs.length!==p.symbols.length||!p.proofs.every((z,i)=>proofOK(z,p.symbols[i],d,stamp)))return false;
   prev=d;patches.set(p.date,p);impacted.add(Math.floor((end-d)/WEEK));
  }
  if(!Array.isArray(v.intervals)||v.intervals.length>12)return false;
  const inputs=new Map();let prevI=-1;
  for(const item of v.intervals){
   if(!Array.isArray(item)||item.length!==2)return false;
   const [i,ds]=item;
   if(!count(i)||i>=52||i<=prevI||!impacted.has(i)||!Array.isArray(ds)||ds.length!==8)return false;
   prevI=i;
   for(let j=0;j<8;j++){
    const x=ds[j],d=end-i*WEEK-(7-j)*DAY,p=patches.get(iso(d));
    if(!Array.isArray(x)||x.length!==3||!x.every(num)||x[0]<0||c.daily_mask[(d-first)/DAY]!==(x[1]<-EPS?'N':'P')||
       (p&&(!near(p.mark_twd,x[0])||!near(p.cash_twd,x[1]))))return false;
   }
   inputs.set(i,ds);
  }
  if(!Array.isArray(v.source_windows)||v.source_windows.length!==3||!same(v.source_windows,bases.map((basis,i)=>({basis,...windows(l.rows.map(r=>r[i+1]),end,rf)}))))return false;
  if(!Array.isArray(v.preview_returns)||v.preview_returns.length!==4||!Array.isArray(v.scenarios)||v.scenarios.length!==4)return false;
  for(let j=0;j<4;j++){
   const old=c.scenarios[j].returns,after=v.preview_returns[j],shift=c.scenarios[j].shift_twd;
   if(!Array.isArray(after)||after.length!==52||after.some(x=>x!==null&&(!num(x)||x<=-1)))return false;
   for(let i=0;i<52;i++){
    if(!impacted.has(i)){if(after[i]!==old[i])return false;continue;}
    if(old[i]!==null)return false;
    const expected=dietz(inputs.get(i),shift);
    if(expected===null?after[i]!==null:!num(after[i])||Math.abs(after[i]-expected)>6e-11)return false;
   }
   const restored=after.flatMap((x,i)=>old[i]===null&&x!==null?[iso(end-i*WEEK)]:[]);
   const rec=after.flatMap((x,i)=>x!==null&&l.rows[i][2]!==null?[100*(x-l.rows[i][2])]:[]);
   const paired=after.flatMap((x,i)=>x!==null&&old[i]!==null?[100*(x-old[i])]:[]);
   const w=windows(after,end,rf),{start:unusedStart,end:unusedEnd,...latest}=w.latest;
   const expected={id:ids[j],shift_twd:shift,before:windows(old,end,rf),after:w,restored_weeks:restored,
    comparison:{...latest,valid_weeks:w.valid_weeks,recorded_pairs:rec.length,recorded_mae_pp:mean(rec.map(Math.abs)),baseline_pairs:paired.length,baseline_mean_diff_pp:mean(paired)}};
   if(!same(v.scenarios[j],expected))return false;
  }
  return true;
 }catch{return false;}
}
