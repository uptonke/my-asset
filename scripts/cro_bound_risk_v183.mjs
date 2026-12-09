// Map only producer-receipted modules, matching browser display precision.
import {buildSelfFinancingRebalancePlan,simulateJumpDiffusionMoments,getEffectiveJumpParams} from './cro_shared_core_v183.mjs';
const num=x=>typeof x==='number'&&Number.isFinite(x)?x:null;
const rounded=(x,d=2)=>num(x)===null?null:Number(x.toFixed(d));
const pair=(a,b,d=2)=>[rounded(a,d),rounded(b,d)];
export function boundRiskPayload(bound){
 const m=bound?.modules||{},c=bound?.coverage||{},p={};
 if(c.XRAY==='RECEIPTED_HOLDINGS_EX_CASH'&&m.xray){
  const x=m.xray;p.portfolio_xray={pc1_explained:rounded(x.pca?.pc1_explained,1),usd_exposure_pct:rounded(x.fx?.net_fx_exposure_pct,1)};
  if(c.ETF_LOOKTHROUGH==='RECEIPTED_HOLDINGS_EX_CASH'&&m.lookthrough){
   const l=m.lookthrough;
   Object.assign(p.portfolio_xray,{etf_lookthrough_status:l.status,etf_supported_sleeve_pct_of_portfolio:num(l.held_supported_etf_sleeve_pct),etf_mapped_underlying_pct_of_portfolio:num(l.mapped_equity_portfolio_pct),etf_supported_sleeve_equity_coverage_pct:num(l.held_supported_sleeve_coverage_pct),etf_top_underlying:(l.top_underlying||[]).map(x=>({portfolioWeightPct:num(x.portfolio_weight_pct)})),etf_pairwise_constituent_overlap:(l.pairwise_overlap||[]).map(x=>({overlapPct:num(x.overlap_pct)})),etf_missing_funds:l.missing_funds,etf_stale_funds:l.stale_funds,etf_nonofficial_source_funds:l.nonofficial_funds});
  }
 }
 if(c.CRISIS==='RECEIPTED_CURRENT_WEIGHT_PROXY'&&m.tail){
  const t=m.tail,i=t.tail_inference||{};
  p.tail_crash_radar_1w={crisis_correlation:rounded(t.crisis_window_correlation),downside_beta:rounded(t.downside_beta),crisis_sample_count:num(t.crisis_sample_count),downside_sample_count:num(i.downside_sample_count),crisis_correlation_ci95_block_bootstrap:pair(i.crisis_corr_ci95_low,i.crisis_corr_ci95_high),downside_beta_ci95_block_bootstrap:pair(i.downside_beta_ci95_low,i.downside_beta_ci95_high),tail_ci_level_pct:num(i.ci_level)===null?null:rounded(i.ci_level*100,0)};
  if(c.TAIL==='RECEIPTED_HISTORICAL_PROXY_ONLY')p.same_horizon_tail_comparison={historical_horizon_weeks:t.historical_horizon_weeks,historical_sample_count:t.historical_horizon_sample_count,historical_current_weight_var95:rounded(t.historical_var95_horizon),historical_current_weight_es95:rounded(t.historical_es95_horizon)};
 }
 if(c.EVT==='RECEIPTED_CURRENT_WEIGHT_PROXY'&&m.evt){
  const e=m.evt;p.evt_tail_1d_robust={return_frequency:e.return_frequency,horizon_days:e.horizon_days,daily_sample_count:e.sample_count,evt_var95:rounded(e.var95_pct),evt_es95:rounded(e.es95_pct),evt_shape_xi:rounded(e.shape_xi,4),evt_shape_xi_ci95_block_bootstrap:pair(e.shape_xi_ci95_low,e.shape_xi_ci95_high,4),evt_threshold:num(e.threshold_loss_pct)===null?null:rounded(-Math.abs(e.threshold_loss_pct)),evt_exceedance_count:e.exceedance_count,threshold_valid_count:e.threshold_valid_count,xi_sign_stability:e.shape_xi_sign_stability};
 }
 return p;
}
// Explicit scenario only. No implicit target, policy or approval; not current production veto.
export function researchRebalance({rows,bandPp,addDisabled,targetCashPct,bufferFloorPct,currentBufferPct}){
 if(!Array.isArray(rows)||!rows.length||rows.length>40||new Set(rows.map(r=>r.ticker)).size!==rows.length||rows.some(r=>typeof r.ticker!=='string'||!r.ticker||num(r.currentWeightPct)===null||num(r.targetWeightPct)===null||r.currentWeightPct<0||r.targetWeightPct<0)||num(bandPp)===null||bandPp<.5||bandPp>10||typeof addDisabled!=='boolean'||[targetCashPct,bufferFloorPct,currentBufferPct].some(v=>num(v)===null||v<0||v>100)||rows.reduce((s,r)=>s+r.currentWeightPct,0)>100+1e-7||Math.abs(rows.reduce((s,r)=>s+r.targetWeightPct,0)+targetCashPct-100)>1e-7)throw Error('INVALID_EXPLICIT_RESEARCH_POLICY');
 const locked=addDisabled||currentBufferPct<bufferFloorPct-1e-7;
 const plan=buildSelfFinancingRebalancePlan(rows,bandPp,locked,100-targetCashPct);
 const delta=plan.rows.map(r=>r.postTradeWeightPct-r.currentWeightPct);
 const afterCash=100-plan.rows.reduce((s,r)=>s+r.postTradeWeightPct,0);
 return {research_only:true,execution_permission:false,mode:'EXPLICIT_SCENARIO_NOT_CURRENT_POLICY',plan,addDisabled:locked,trim_pp:delta.reduce((s,d)=>s+Math.max(0,-d),0),add_pp:delta.reduce((s,d)=>s+Math.max(0,d),0),after_cash_pct:afterCash,target_cash_pct:targetCashPct,within_cash_tolerance:Math.abs(afterCash-targetCashPct)<=.05,nonnegative_cash:afterCash>=-1e-7};
}
// Seeded browser moment helper, NOT the separate backend 13-week CRO jump-stress model.
export function researchJumpMoments({assets,weights,muWeekly,sigmaWeekly,horizonWeeks,nSims,seed}){
 if(!Array.isArray(assets)||!Array.isArray(weights)||assets.length!==weights.length||!assets.length||assets.some(a=>typeof a?.ticker!=='string'||!a.ticker)||weights.some(w=>num(w)===null||w<0)||Math.abs(weights.reduce((s,w)=>s+w,0)-1)>1e-7||num(muWeekly)===null||Math.abs(muWeekly)>1||num(sigmaWeekly)===null||sigmaWeekly<0||sigmaWeekly>1||!Number.isInteger(horizonWeeks)||horizonWeeks<1||horizonWeeks>52||!Number.isInteger(nSims)||nSims<400||nSims>10000||!Number.isInteger(seed)||seed<1||seed>=4294967296)throw Error('INVALID_JUMP_SCENARIO');
 const p=getEffectiveJumpParams(assets,weights);
 return {research_only:true,execution_permission:false,mode:'BROWSER_MOMENT_SCENARIO_NOT_CRO_STRESS',parameters:p,seed,horizonWeeks,nSims,...simulateJumpDiffusionMoments({muWeekly,sigmaWeekly,jumpLambdaAnnual:p.lambda,jumpMean:p.mean,jumpStd:p.std,horizonWeeks,nSims,seed})};
}
