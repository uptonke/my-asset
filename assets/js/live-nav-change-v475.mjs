// PERF v4.7.5: read-only browser-mark endpoint attribution, never a live feed.
const TOL=.02, Q=1e-7;
const num=x=>{if(typeof x!=='number'&&!(typeof x==='string'&&x.trim()))throw Error('INVALID_NUMBER');const n=Number(x);if(!Number.isFinite(n))throw Error('INVALID_NUMBER');return n;};
const date=x=>{const s=String(x||'');if(!/^\d{4}-\d{2}-\d{2}$/.test(s)||!Number.isFinite(Date.parse(s))||new Date(s+'T00:00:00Z').toISOString().slice(0,10)!==s)throw Error('INVALID_DATE');return s;};
const sum=xs=>xs.reduce((a,b)=>a+b,0);
const near=(a,b,t=TOL)=>Math.abs(a-b)<=t;
const qtyNear=(a,b)=>near(a,b,Q);
const base={version:'v4.7.5',research_only:true,execution_permission:false,formal_attribution_permission:false,quote_timestamps_verified:false};
const unavailable=(reason,extra={})=>({...base,...extra,status:'UNAVAILABLE',reason});
const taipeiDate=now=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit'}).format(now);
const ticker=x=>String(x||'').trim().toUpperCase();
function marks(rows) {
  if(!Array.isArray(rows))throw Error('MISSING_HOLDINGS');
  const out=new Map();
  for(const r of rows){
    const t=ticker(r.ticker),q=num(r.shares),p=num(r.native_price),f=num(r.fx_to_twd),v=num(r.market_value_twd);
    if(!t||out.has(t)||q<=0||p<=0||f<=0||v<=0||!['TWD','USD'].includes(r.currency)||(r.currency==='TWD'&&!near(f,1,1e-10))||!near(q*p*f,v))throw Error('INVALID_HOLDING_MARK');
    out.set(t,{...r,ticker:t,shares:q,native_price:p,fx_to_twd:f,market_value_twd:v});
  }
  return out;
}
function ledgerRows(raw,end){
  if(!Array.isArray(raw))throw Error('MISSING_LEDGER');
  return raw.map(x=>{
    const d=date(x.date),type=String(x.type||'').toLowerCase(),flow=num(x.totalCashFlow),t=ticker(x.ticker);
    if(d>end)throw Error('FUTURE_LEDGER');
    if(!['buy','sell','deposit','withdraw','income','expense'].includes(type))throw Error('UNKNOWN_LEDGER_TYPE');
    const trade=type==='buy'||type==='sell',q=trade?num(x.shares):0;
    if((trade&&(!t||q<=0))||(['buy','withdraw','expense'].includes(type)&&flow>0)||(['sell','deposit','income'].includes(type)&&flow<0)||(trade&&flow===0))throw Error('INVALID_LEDGER_SIGN');
    return {d,type,t,flow,q:type==='sell'?-q:q};
  });
}
function quantities(rows){
  const m=new Map();
  for(const r of rows)if(r.q)m.set(r.t,(m.get(r.t)||0)+r.q);
  return m;
}
function inventoryCheck(rows,m){
  const q=quantities(rows);
  for(const t of new Set([...q.keys(),...m.keys()])){
    if(!qtyNear(q.get(t)||0,m.get(t)?.shares||0))throw Error('LEDGER_QUANTITY_MISMATCH');
  }
}
// Adapter mirrors groupedHoldings display marks. No network or source writes.
// Evaluation time is not a quote timestamp. price_map can be stale/manual.
export function browserLiveMarks({groups,priceMap,cash,fx,nav,now=new Date()}){
  if(!groups||!priceMap)throw Error('MISSING_BROWSER_MARKS');
  return {date:taipeiDate(now),evaluated_at:now.toISOString(),cash_twd:cash,nav_twd:nav,
    holdings:Object.values(groups).flatMap(g=>g.items.map(h=>({
      ticker:h.ticker,category:h.category,currency:h.isUSD?'USD':'TWD',shares:h.shares,
      native_price:h.fetchedPrice,fx_to_twd:h.isUSD?fx:1,market_value_twd:h.marketValueTwd,
      price_source:h.manualPrice?'manual':Number(priceMap[h.ticker])>0?'price_map':'cost_fallback',quote_as_of:null
    })))};
}
export function liveNavChange({history,ledger,live,hydrated=false}={}){
  try{
    if(!hydrated)return unavailable('CLOUD_NOT_HYDRATED');
    if(!Array.isArray(history)||!history.length||!live)return unavailable('MISSING_ENDPOINT');
    const end=date(live.date), evaluated=new Date(live.evaluated_at);
    if(!Number.isFinite(evaluated.getTime())||taipeiDate(evaluated)!==end)throw Error('INVALID_EVALUATION_TIME');
    const dates=history.map(h=>date(h.date));
    if(new Set(dates).size!==dates.length||dates.some(d=>d>end))throw Error('INVALID_HISTORY_DATES');
    const h=[...history].sort((a,b)=>b.date.localeCompare(a.date))[0],v=h.valuation;
    const opening=num(h.assets),closing=num(live.nav_twd);
    if(opening<=0||closing<=0)throw Error('INVALID_NAV');
    const context={start:h.date,end,evaluated_at:live.evaluated_at,start_nav_twd:opening,end_nav_twd:closing,nav_change_twd:closing-opening};
    if(!v||v.capture_mode!=='automated_completed_daily_marks'||v.quote_dates_verified!==true)return unavailable('LATEST_SNAPSHOT_NOT_AUTOMATED_PIT',context);
    const cutoff=date(v.cutoff_date),prior=new Date(h.date+'T00:00:00Z');prior.setUTCDate(prior.getUTCDate()-1);
    if(v.date!==h.date||cutoff!==prior.toISOString().slice(0,10))throw Error('INVALID_ANCHOR_CUTOFF');
    const captured=new Date(v.captured_at);
    if(!Number.isFinite(captured.getTime())||taipeiDate(captured)!==h.date||captured>evaluated)throw Error('INVALID_ANCHOR_TIME');
    const a=marks(v.holdings),b=marks(live.holdings),tx=ledgerRows(ledger,end),before=tx.filter(r=>r.d<=cutoff),events=tx.filter(r=>r.d>cutoff);
    if(before.length!==num(v.ledger_count))throw Error('ANCHOR_LEDGER_COUNT_MISMATCH');
    inventoryCheck(before,a);inventoryCheck(tx,b);
    const cash0=num(v.cash_twd),cash1=num(live.cash_twd),safe0=Math.max(0,cash0),safe1=Math.max(0,cash1);
    if(!near(cash0,sum(before.map(r=>r.flow)))||!near(cash1,sum(tx.map(r=>r.flow)))||!near(cash1-cash0,sum(events.map(r=>r.flow))))throw Error('LEDGER_CASH_MISMATCH');
    const mark0=sum([...a.values()].map(r=>r.market_value_twd))+safe0;
    const mark1=sum([...b.values()].map(r=>r.market_value_twd))+safe1;
    if(!near(mark0,num(v.nav_unrounded_twd))||!near(mark0,opening,.50001)||!near(mark1,closing)||!near(safe0,num(v.nav_cash_twd)))throw Error('ENDPOINT_NAV_MISMATCH');
    const external=sum(events.filter(r=>['deposit','withdraw'].includes(r.type)).map(r=>r.flow));
    const other=sum(events.filter(r=>['income','expense'].includes(r.type)).map(r=>r.flow));
    const rows=[],missing=[],buckets=Object.create(null);
    const components={net_external_flow_twd:external,price_twd:0,fx_twd:0,interaction_twd:0,
      endpoint_only_asset_pnl_twd:0,recorded_other_cashflow_twd:other,
      cash_floor_change_twd:(safe1-cash1)-(safe0-cash0),opening_rounding_twd:mark0-opening,unexplained_twd:0};
    for(const t of new Set([...a.keys(),...b.keys(),...events.filter(r=>r.q).map(r=>r.t)])){
      const x=a.get(t),y=b.get(t),trades=events.filter(r=>r.t===t&&r.q);
      const pnl=(y?.market_value_twd||0)-(x?.market_value_twd||0)+sum(trades.map(r=>r.flow));
      if(y&&!['price_map','manual'].includes(y.price_source)){missing.push({ticker:t,reason:'COST_OR_UNSUPPORTED_MARK'});continue;}
      if(x&&y&&(x.currency!==y.currency||x.category!==y.category)){missing.push({ticker:t,reason:'MARK_IDENTITY_CHANGED'});continue;}
      const category=y?.category||x?.category||'UNCLASSIFIED';
      const row={ticker:t,category,pnl_twd:pnl,price_twd:null,fx_twd:null,interaction_twd:null,
        opening_quote_as_of:x?.quote_as_of||null,closing_quote_as_of:null,closing_price_source:y?.price_source||null};
      if(x&&y&&!trades.length&&qtyNear(x.shares,y.shares)){
        const q=x.shares,dp=y.native_price-x.native_price,df=y.fx_to_twd-x.fx_to_twd;
        row.price_twd=q*dp*x.fx_to_twd;row.fx_twd=q*x.native_price*df;row.interaction_twd=q*dp*df;
        if(!near(row.price_twd+row.fx_twd+row.interaction_twd,pnl))throw Error('SECURITY_IDENTITY');
        for(const k of ['price_twd','fx_twd','interaction_twd'])components[k]+=row[k];
        row.status='DECOMPOSED_PROVISIONAL';
      }else{
        components.endpoint_only_asset_pnl_twd+=pnl;row.status='ENDPOINT_ONLY';
      }
      rows.push(row);buckets[category]=(buckets[category]||0)+pnl;
    }
    components.unexplained_twd=closing-opening-sum(Object.values(components));
    const error=closing-opening-sum(Object.values(components));
    if(!near(error,0)||!near(sum(rows.map(r=>r.pnl_twd)),components.price_twd+components.fx_twd+components.interaction_twd+components.endpoint_only_asset_pnl_twd))throw Error('NAV_IDENTITY');
    const partial=missing.length>0||rows.some(r=>r.status==='ENDPOINT_ONLY')||cash0<-.01||cash1<-.01||Math.abs(components.unexplained_twd)>Math.max(10,opening*.001);
    return {...base,...context,status:partial?'PROVISIONAL_PARTIAL':'PROVISIONAL',anchor_cutoff:cutoff,anchor_captured_at:v.captured_at,
      valuation_basis:'BROWSER_DISPLAY_MARKS',anchor_ledger_fingerprint_verified:false,corporate_actions_verified:false,
      actual_pnl_twd:closing-opening-external,components_twd:components,security_rows:rows.sort((x,y)=>x.pnl_twd-y.pnl_twd),
      category_pnl_twd:buckets,missing,identity_error_twd:error,
      warnings:['QUOTE_AGE_UNKNOWN','FX_TIMESTAMP_UNKNOWN','ANCHOR_FINGERPRINT_NOT_VERIFIED','CORPORATE_ACTIONS_NOT_VERIFIED']};
  }catch(e){return unavailable(e instanceof Error&&/^[A-Z_]+$/.test(e.message)?e.message:'INVALID_INPUT');}
}
