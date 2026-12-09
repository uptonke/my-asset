// Read-only private trade observations. Never create human decisions or write ledger.
const LABELS={BASELINE_ONLY:'基準掃描',OBSERVED:'已偵測帳本變動',CORRECTION_REVIEW_REQUIRED:'帳本修正，需核對',NEW_LEDGER_OBSERVATION:'新增帳本觀察',LATE_RECORDED_NOT_PROSPECTIVE:'事後補登，非前瞻',AMBIGUOUS_NOT_ELIGIBLE:'重複或修正，排除',UNAVAILABLE:'資料不足',PRIOR_MARK_WEIGHT_SCENARIO_ONLY:'先前價格固定條件模擬',ARCHIVED_FIXED_WEIGHT_RESEARCH_ONLY:'交易前封存固定權重研究',REPO_ARCHIVED_SUPPORTED_ETF_PROXY:'封存支援 ETF 成分代理',PARTIAL_SUPPORTED_ETF_PROXY:'部分 ETF 成分可核證',RESEARCH_ONLY:'僅供研究'};
export const statusLabel=s=>LABELS[s]||s||'未提供';
export function fmt(n,unit='',delta=false){return typeof n==='number'&&Number.isFinite(n)?(delta&&n>0?'+':'')+n.toFixed(2)+unit:'—';}
export function normalizeTradeObservations(rows){
 if(!Array.isArray(rows)||rows.length>20)throw Error('INVALID_OBSERVATIONS');
 let last=Infinity;
 for(const r of rows){
  if(!Number.isInteger(r.revision)||r.revision<1||r.revision>=last||!r.counts||typeof r.counts!=='object'||Array.isArray(r.counts)||!Array.isArray(r.candidates)||!Object.values(r.counts).every(n=>Number.isInteger(n)&&n>0))throw Error('INVALID_OBSERVATION');
  last=r.revision;
 }
 const latest=rows[0]||null;
 const candidates=[];
 for(let i=0;i<rows.length;i++){
  for(const c of rows[i].candidates){
   if(!c||typeof c.candidate_id!=='string'||!c.trade||typeof c.trade.ticker!=='string')throw Error('INVALID_CANDIDATE');
   // Later deletion/duplication invalidates the display's current observation, even after reinsertion.
   const invalidated=rows.slice(0,i).some(r=>r.counts[c.candidate_id]!==1);
   candidates.push({...c,revision:rows[i].revision,observed_at:rows[i].observed_at,invalidated});
  }
 }
 return {revision:latest?.revision??null,observed_at:latest?.observed_at??null,status:latest?.status??null,ledgerRows:latest?Object.values(latest.counts).reduce((a,b)=>a+b,0):null,revisionCount:rows.length,candidates};
}
export async function readTradeObservations(client){
 const session=await client.auth.getSession();
 const uid=session.data?.session?.user?.id;
 if(session.error||!uid)throw Error('AUTH');
 const result=await client.from('cro_trade_observation_v185').select('revision,observed_at,status,counts,candidates').eq('owner_id',uid).order('revision',{ascending:false}).limit(20);
 const current=await client.auth.getSession();
 if(current.error||current.data?.session?.user?.id!==uid)throw Error('AUTH');
 if(result.error)throw Error(result.error.code==='42P01'||result.error.code==='PGRST205'?'MIGRATION_REQUIRED':'READ_FAILED');
 return normalizeTradeObservations(result.data);
}
export function riskRows(r){
 if(!r)return [];
 const direct=[['cash_pct','現金比例','%'],['max_asset_pct','最大標的權重','%'],['hhi_including_cash','HHI（含現金）',''],['usd_capital_sleeve_pct','USD 資產配置','%']];
 const historical=[['annual_vol_pct','年化波動率','%'],['beta_spy_twd','SPY Beta（TWD）',''],['historical_weekly_var95_loss_pct','歷史 1 週 VaR95（損失）','%'],['historical_weekly_es95_loss_pct','歷史 1 週 ES95（損失）','%']];
 const mc=[['var95_loss_pct','MC 13 週 VaR95（損失）','%'],['es95_loss_pct','MC 13 週 ES95（損失）','%']];
 const lookup=(src,fields)=>fields.map(([k,label,unit])=>({label,pre:fmt(src?.pre?.[k],unit),post:fmt(src?.post?.[k],unit),delta:fmt(src?.delta?.[k],unit==='%'?' pp':'',true)}));
 return [...lookup(r,direct),...lookup(r.archived_risk,historical),...lookup(r.archived_risk?.mc,mc)];
}
