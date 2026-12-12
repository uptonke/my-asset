import {metrics} from './agent-nav-research-lanes-v194.mjs';
const ids=['BASELINE','OFFSET_PLUS_5000','OFFSET_PLUS_10000','WINDOW_MINIMUM_OFFSET'];
const num=x=>typeof x==='number'&&Number.isFinite(x);
const count=x=>Number.isSafeInteger(x)&&x>=0;
const near=(a,b)=>a===null&&b===null||num(a)&&num(b)&&Math.abs(a-b)<=1e-7+1e-8*Math.max(Math.abs(a),Math.abs(b));
const dateAt=(end,i)=>new Date(end-(364-i)*86400000).toISOString().slice(0,10);
const mean=xs=>xs.length?xs.reduce((a,b)=>a+b,0)/xs.length:null;
const keys=['ledger_events','duplicate_candidate_groups','duplicate_candidate_excess','unknown_type_events','currency_mismatch_events','currency_unverified_events','unverified_settlement_events','unverified_fx_events','cutoff_pairs','audt_intervals','audt_timing_pairs'];
export function validateCashReconciliation(v,l){
 if(!v||!l||v.version!=='CRO_CASH_RECONCILIATION_V195'||l.reconstruction_source!=='VERIFIED_ECON_DETAIL'||v.nav_date!==l.nav_date||v.detail_sha256!==l.detail_sha256||
  v.research_only!==true||v.execution_permission!==false||v.ranking_permission!==false||v.ledger_write_permission!==false)return false;
 const end=Date.parse(v.nav_date),anchor=Date.parse(v.anchor_date),m=v.daily_mask,min=v.minimum_cash_twd;
 if(!num(end)||!num(anchor)||anchor>end||typeof m!=='string'||!/^[UNP]{365}$/.test(m)||!num(min)||!num(v.opening_offset_twd))return false;
 const negative=[...m].filter(c=>c==='N').length;
 if(negative!==v.negative_days||(min < -1e-8)!==(negative>0))return false;
 const ep=[];let start=null;
 for(let i=0;i<=365;i++){if(m[i]==='N'&&start===null)start=i;if(m[i]!=='N'&&start!==null){ep.push([dateAt(end,start),dateAt(end,i-1),i-start]);start=null;}}
 if(JSON.stringify(ep)!==JSON.stringify(v.episodes)||!Array.isArray(v.triggers)||v.triggers.length!==Math.min(12,ep.length))return false;
 if(v.triggers.some((t,i)=>!t||t.date!==ep[i][0]||!count(t.event_count)||!num(t.closing_cash_twd)||t.closing_cash_twd>=-1e-8||
  !Array.isArray(t.flows_twd)||t.flows_twd.length!==7||!t.flows_twd.every(num)||!near(t.net_flow_twd,t.flows_twd.reduce((a,b)=>a+b,0))))return false;
 const d=v.diagnostics;
 if(!d||keys.some(k=>!count(d[k]))||keys.slice(1,8).some(k=>d[k]>d.ledger_events)||
  !['bridge_max_error_twd','decimal_max_error_twd','cent_rounding_max_delta_twd'].every(k=>num(d[k])&&d[k]>=0)||d.bridge_max_error_twd>.01||
  !['MATCHED_SOURCE','UNAVAILABLE'].includes(d.audt_status)||(d.audt_status==='UNAVAILABLE'&&(d.audt_intervals||d.audt_timing_pairs)))return false;
 if(['prior_mae_twd','eod_mae_twd'].some(k=>d.cutoff_pairs===0?d[k]!==null:!num(d[k])||d[k]<0))return false;
 if(!Array.isArray(v.scenarios)||v.scenarios.length!==4||!num(v.latest_recorded_nav_twd)||v.latest_recorded_nav_twd<=0)return false;
 const baseline=l.rows.map(r=>r[3]),recorded=l.rows.map(r=>r[2]),shifts=[0,5000,10000,Math.ceil(Math.max(0,-min)*100)/100];
 for(let i=0;i<4;i++){
  const s=v.scenarios[i],xs=s?.returns;
  if(!s||s.id!==ids[i]||!near(s.shift_twd,shifts[i])||!count(s.negative_days)||s.negative_days>negative||
   !Array.isArray(xs)||xs.length!==52||!xs.every(x=>x===null||num(x)&&x>-1))return false;
  if(i===0&&(s.negative_days!==negative||xs.some((x,j)=>!near(x,baseline[j]))))return false;
  if(i===0&&xs.some((x,j)=>x!==null&&m.slice(357-j*7,365-j*7)!=='PPPPPPPP'))return false;
  if(i>0&&baseline.some((y,j)=>y!==null&&(xs[j]===null||Math.abs(xs[j])>Math.abs(y)+1e-9||xs[j]*y< -1e-12)))return false;
  const n=s.latest_nav_twd,recordedNav=v.latest_recorded_nav_twd;
  if(n!==null&&(!num(n)||n<=0))return false;
  if(!near(s.latest_nav_diff_twd,n===null?null:n-recordedNav))return false;
  if(i===0&&(!near(n===null?null:100*(n-recordedNav)/recordedNav,l.rows[0][5])))return false;
  if(i>0&&v.scenarios[0].latest_nav_twd!==null&&!near(n,v.scenarios[0].latest_nav_twd+shifts[i]))return false;
  if(shifts[i]>=Math.max(0,-min)&&s.negative_days!==0)return false;
  const latest=[];for(const x of xs){if(x===null)break;latest.push(x);}
  const stats=metrics(latest,l.rf_pct);
  if(Object.keys(stats).some(k=>!near(stats[k],s[k]))||s.valid_weeks!==xs.filter(x=>x!==null).length)return false;
  const p=xs.flatMap((x,j)=>x!==null&&recorded[j]!==null?[100*(x-recorded[j])]:[]);
  const b=xs.flatMap((x,j)=>x!==null&&baseline[j]!==null?[100*(x-baseline[j])]:[]);
  if(s.recorded_pairs!==p.length||s.baseline_pairs!==b.length||!near(s.recorded_mae_pp,mean(p.map(Math.abs)))||!near(s.baseline_mean_diff_pp,mean(b)))return false;
 }
 return true;
}
