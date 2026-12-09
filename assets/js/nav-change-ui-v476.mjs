// PERF v4.7.6–8: read-only presentation and adjacent money aggregation.
export {browserLiveMarks,liveNavChange} from './live-nav-change-v475.mjs';
const TOL=.02;
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const sum=a=>a.reduce((s,v)=>s+v,0);
const near=(a,b)=>finite(a)&&finite(b)&&Math.abs(a-b)<=TOL;
const moneyKeys=['net_external_flow_twd','price_twd','fx_twd','interaction_twd','execution_vs_close_twd','unallocated_asset_pnl_twd','recorded_other_cashflow_twd','unexplained_twd'];
const rowKeys=['price_twd','fx_twd','interaction_twd','execution_vs_close_twd'];
const statuses=['RESEARCH_ONLY','PARTIAL'];
export const periods=['LIVE','LATEST','1D','1W','1M','3M','6M','1Y','YTD','ALL','CUSTOM'];
export const componentNames=Object.freeze({net_external_flow_twd:'外部淨入出金',price_twd:'原幣價格',fx_twd:'匯率',interaction_twd:'價格×匯率',execution_vs_close_twd:'成交與收盤差',unallocated_asset_pnl_twd:'未拆解標的損益',endpoint_only_asset_pnl_twd:'僅端點標的損益',recorded_other_cashflow_twd:'其他帳載現金流',cash_floor_change_twd:'負現金截斷變動',opening_rounding_twd:'期初四捨五入',unexplained_twd:'未解釋差額'});
export const shortNames=Object.freeze({net_external_flow_twd:'入出金',price_twd:'價格',fx_twd:'FX',interaction_twd:'交互',execution_vs_close_twd:'成交差',unallocated_asset_pnl_twd:'未拆解',endpoint_only_asset_pnl_twd:'端點損益',recorded_other_cashflow_twd:'其他現金',cash_floor_change_twd:'現金截斷',opening_rounding_twd:'四捨五入',unexplained_twd:'殘差'});
const unavailable=(reason,extra={})=>({status:'UNAVAILABLE',reason,...extra});
const validDate=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
export function navDates(report){
 const a=report?.custom_intervals;
 if(!Array.isArray(a)||report.custom_basis!=='ADJACENT_OBSERVED_MONEY_SUM')return [];
 if(a.some(r=>!validDate(r.start)||!validDate(r.end)||r.start>=r.end))return [];
 return [...new Set(a.flatMap(r=>[r.start,r.end]))].sort();
}
export function customNavWindow(report,start,end){
 const context={start,end,valuation_basis:'ADJACENT_OBSERVED_MONEY_SUM'};
 const dates=navDates(report);
 if(!dates.includes(start)||!dates.includes(end)||start>=end)return unavailable('CUSTOM_EXACT_SNAPSHOTS_REQUIRED',context);
 const rows=report.custom_intervals.filter(r=>r.start>=start&&r.end<=end).sort((a,b)=>a.start.localeCompare(b.start));
 const expected=dates.filter(d=>d>=start&&d<=end);
 if(rows.length!==expected.length-1||rows.some((r,i)=>r.start!==expected[i]||r.end!==expected[i+1]||!statuses.includes(r.status)))return unavailable('CUSTOM_INTERVAL_GAP',context);
 const components=Object.fromEntries(moneyKeys.map(k=>[k,0])), securities=new Map(), buckets=Object.create(null), cash=Object.create(null), missing=[];
 const opening=rows[0]?.start_nav_twd,closing=rows.at(-1)?.end_nav_twd;
 if(!finite(opening)||opening<=0||!finite(closing)||closing<=0)return unavailable('CUSTOM_IDENTITY_FAILED',context);
 const add=(obj,k,v)=>{if(!finite(v))throw Error('INVALID_AMOUNT');obj[k]=(obj[k]||0)+v;};
 try{
  for(const [i,r] of rows.entries()){
   if(!finite(r.start_nav_twd)||!finite(r.end_nav_twd)||!near(r.nav_change_twd,r.end_nav_twd-r.start_nav_twd)||!near(r.identity_error_twd,0)||i&&!near(rows[i-1].end_nav_twd,r.start_nav_twd))throw Error('CHAIN');
   if(!r.components_twd||!moneyKeys.every(k=>finite(r.components_twd[k]))||!near(sum(moneyKeys.map(k=>r.components_twd[k])),r.nav_change_twd)||!near(r.actual_pnl_twd,r.nav_change_twd-r.components_twd.net_external_flow_twd))throw Error('IDENTITY');
   for(const k of moneyKeys)add(components,k,r.components_twd[k]);
   const sr=r.security_rows,br=r.bucket_pnl_twd;
   if(!Array.isArray(sr)||!br||!Array.isArray(r.missing)||!r.cashflow_totals_twd||new Set(sr.map(x=>x.ticker)).size!==sr.length)throw Error('ROWS');
   const asset=sum(rowKeys.map(k=>r.components_twd[k]))+r.components_twd.unallocated_asset_pnl_twd;
   if(!near(sum(sr.map(x=>x.pnl_twd)),asset)||!near(sum(Object.values(br)),asset))throw Error('ASSET_IDENTITY');
   for(const x of sr){
    if(typeof x.ticker!=='string'||!x.ticker||!finite(x.pnl_twd))throw Error('SECURITY');
    const a=securities.get(x.ticker)||{ticker:x.ticker,pnl_twd:0,bucket:x.bucket,status:'DECOMPOSED',...Object.fromEntries(rowKeys.map(k=>[k,0]))};
    if(a.bucket!==x.bucket)a.bucket='MIXED';
    a.pnl_twd+=x.pnl_twd;
    if(x.status!=='DECOMPOSED'||!rowKeys.every(k=>finite(x[k]))){a.status='ENDPOINT_ONLY';for(const k of rowKeys)a[k]=null;}
    else if(a.status==='DECOMPOSED'){for(const k of rowKeys)a[k]+=x[k];}
    securities.set(x.ticker,a);
   }
   for(const [k,v] of Object.entries(br))add(buckets,k,v);
   for(const [k,v] of Object.entries(r.cashflow_totals_twd))add(cash,k,v);
   for(const m of r.missing)missing.push({...m,start:r.start,end:r.end});
  }
  const change=closing-opening,error=change-sum(Object.values(components)),asset=sum(rowKeys.map(k=>components[k]))+components.unallocated_asset_pnl_twd;
  if(!near(error,0)||!near(sum([...securities.values()].map(x=>x.pnl_twd)),asset)||!near(sum(Object.values(buckets)),asset))throw Error('TOTAL');
  const partial=rows.some(r=>r.status==='PARTIAL')||missing.length>0||Math.abs(components.unexplained_twd)>Math.max(10,opening*.001);
  return {...context,status:partial?'PARTIAL':'RESEARCH_ONLY',start_nav_twd:opening,end_nav_twd:closing,nav_change_twd:change,nav_change_pct:change/opening*100,
   actual_pnl_twd:change-components.net_external_flow_twd,dietz_return_pct:null,components_twd:components,security_rows:[...securities.values()],bucket_pnl_twd:buckets,cashflow_totals_twd:cash,missing,identity_error_twd:error,interval_count:rows.length,residual_materiality_twd:Math.max(10,opening*.001)};
 }catch{return unavailable('CUSTOM_IDENTITY_FAILED',context);}
}
// Presentation only: stable economic ordering, preserve source amounts.
export function orderedComponents(w){
 const entries=Object.entries(w?.components_twd||{}),order=Object.keys(componentNames);
 return entries.sort(([a],[b])=>(order.includes(a)?order.indexOf(a):order.length)-(order.includes(b)?order.indexOf(b):order.length)||a.localeCompare(b));
}
export function navMoney(v,signed=true){
 if(!finite(v))return '—';
 if(v===0)return '0';
 const abs=Math.abs(v),sign=v<0?'−':signed?'+':'';
 if(abs<.005)return sign+'<0.01';
 return sign+abs.toLocaleString('zh-TW',{minimumFractionDigits:abs<10?2:0,maximumFractionDigits:abs<10?2:0});
}
// Presentation tolerance only, restricted to arithmetic dust in residuals.
// A real fractional-cent residual (e.g. 0.001 TWD) is still visible.
export const RESIDUAL_DISPLAY_EPS=1e-8;
export function residualDisplayValue(v){
 return finite(v)&&Math.abs(v)<=RESIDUAL_DISPLAY_EPS?0:v;
}
export function navResidualMoney(v){return navMoney(residualDisplayValue(v));}
export function navTone(v){return finite(v)&&v>0?'nav-change-up':finite(v)&&v<0?'nav-change-down':'';}
export function waterfall(w){
 if(!w||w.status==='UNAVAILABLE'||!finite(w.start_nav_twd)||!finite(w.end_nav_twd)||!w.components_twd)return null;
 const components=orderedComponents(w);
 if(!components.every(([k,v])=>Object.hasOwn(componentNames,k)&&finite(v))||!near(w.end_nav_twd-w.start_nav_twd,sum(components.map(x=>x[1]))))return null;
 let running=w.start_nav_twd;
 const changes=components.filter(([k,v])=>k==='unexplained_twd'?residualDisplayValue(v)!==0:v!==0).map(([k,v])=>{const from=running;running+=v;return {key:k,label:shortNames[k],from,to:running,amount:v,tone:k==='unexplained_twd'?'residual':v<0?'negative':'positive'};});
 const values=[w.start_nav_twd,w.end_nav_twd,...changes.flatMap(r=>[r.from,r.to])];
 const min=Math.min(...values),max=Math.max(...values),pad=Math.max((max-min)*.12,Math.abs(w.start_nav_twd)*.002,1);
 const lo=min<0?min-pad:Math.max(0,min-pad),hi=max+pad;
 const y=v=>22+(hi-v)/(hi-lo)*150;
 const pct=v=>100*(v-lo)/(hi-lo);
 const rows=[{key:'start',label:'期初',from:lo,to:w.start_nav_twd,amount:w.start_nav_twd,tone:'total'},...changes,{key:'end',label:'期末',from:lo,to:w.end_nav_twd,amount:w.end_nav_twd,tone:'total'}].map((r,i)=>({...r,x:78+i*90,y:y(Math.max(r.from,r.to)),height:Math.max(.6,Math.abs(y(r.from)-y(r.to))),connector:y(r.to),leftPct:pct(Math.min(r.from,r.to)),widthPct:Math.abs(pct(r.to)-pct(r.from)),endPct:pct(r.to)}));
 return {rows,width:Math.max(320,78+rows.length*90+12),lo,hi,ticks:[hi,(hi+lo)/2,lo].map(v=>({value:v,y:y(v)}))};
}
export function navRanking(w,mode='absolute',filter=''){
 const rows=Array.isArray(w?.security_rows)?w.security_rows:[];
 const q=String(filter).trim().toUpperCase();
 return rows.filter(r=>finite(r.pnl_twd)&&String(r.ticker).toUpperCase().includes(q)).sort((a,b)=>mode==='loss'?a.pnl_twd-b.pnl_twd:mode==='gain'?b.pnl_twd-a.pnl_twd:Math.abs(b.pnl_twd)-Math.abs(a.pnl_twd)||String(a.ticker).localeCompare(String(b.ticker)));
}
