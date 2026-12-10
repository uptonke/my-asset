import {checkLegacyWitness} from './cro-jump-witness-v18613.mjs';
// Pure shared browser/Node research-only calculations. No I/O.
const num=x=>typeof x==='number'&&Number.isFinite(x);
const must=(ok,code)=>{if(!ok)throw Error(code)};
const sum=a=>a.reduce((s,x)=>s+x,0);
const near=(a,b)=>num(a)&&num(b)&&Math.abs(a-b)<=Math.max(1e-10,1e-9*Math.max(Math.abs(a),Math.abs(b)));
export function metrics(terminal,drawdown){
 must(Array.isArray(terminal)&&Array.isArray(drawdown)&&terminal.length===drawdown.length&&terminal.length>0&&terminal.every(x=>num(x)&&x>-1)&&drawdown.every(x=>num(x)&&x>=0&&x<=1),'INVALID_PATHS');
 const n=terminal.length,t=[...terminal].sort((a,b)=>a-b),d=[...drawdown].sort((a,b)=>a-b),loss=t.map(x=>-x);
 const linear=(a,q)=>{const i=(a.length-1)*q,k=Math.floor(i);return a[k]+(i-k)*(a[Math.min(k+1,a.length-1)]-a[k]);};
 const tail={};for(const q of [.95,.975,.99]){
  const mass=n*(1-q),k=Math.floor(mass);
  tail[String(q)]={var_loss:loss[n-Math.ceil(n*q)],es_loss:(sum(loss.slice(0,k))+(mass-k)*loss[Math.min(k,n-1)])/mass,expected_tail_count:mass};
 }
 return {tail,terminal_return_quantiles:Object.fromEntries([.05,.5,.95].map(q=>[String(q),linear(t,q)])),max_drawdown_quantiles:Object.fromEntries([.5,.95,.99].map(q=>[String(q),linear(d,q)])),loss_probability:terminal.filter(x=>x<0).length/n};
}
export function verifyMetrics(terminal,drawdown,expected){
 const actual=metrics(terminal,drawdown);
 const eq=(a,b)=>num(a)?near(a,b):a&&typeof a==='object'&&b&&typeof b==='object'&&Object.keys(a).every(k=>eq(a[k],b[k]));
 return eq(actual,expected);
}
export function replayWitness(w){
 const {mu,weights,cash,shocks,terminal,drawdown}=w||{};
 must(Array.isArray(mu)&&mu.length>0&&mu.length<=40&&mu.every(num)&&Array.isArray(weights)&&weights.length===mu.length&&weights.every(x=>num(x)&&x>0)&&num(cash)&&cash>=0&&near(sum(weights)+cash,1),'INVALID_WITNESS_WEIGHTS');
 must(Array.isArray(shocks)&&shocks.length===13&&Array.isArray(terminal)&&terminal.length===8&&Array.isArray(drawdown)&&drawdown.length===8,'INVALID_WITNESS_SHAPE');
 const wealth=Array(8).fill(1),peak=[...wealth],dd=Array(8).fill(0);
 for(const step of shocks){
  must(Array.isArray(step)&&step.length===8,'INVALID_WITNESS_SHAPE');
  for(let i=0;i<8;i++){
   must(Array.isArray(step[i])&&step[i].length===mu.length&&step[i].every(num),'INVALID_WITNESS_SHOCK');
   const gross=cash+sum(weights.map((x,j)=>x*Math.exp(mu[j]+step[i][j])));
   must(num(gross)&&gross>0,'INVALID_WITNESS_GROSS');
   wealth[i]*=gross;peak[i]=Math.max(peak[i],wealth[i]);dd[i]=Math.max(dd[i],1-wealth[i]/peak[i]);
  }
 }
 return wealth.every((x,i)=>near(x-1,terminal[i])&&near(dd[i],drawdown[i]));
}
export function checkReference(ref,navDate){
 const models=['NORMAL_SHRINK','STUDENT_T_SHRINK','JUMP_STRESS'],a=ref?.browser_audit;
 must(ref?.status==='RESEARCH_ONLY'&&ref?.simulation?.as_of===navDate&&a?.version==='SAME_SHOCK_PATH_WITNESS_V1'&&a?.input_sha256===ref.simulation.input_sha256&&a?.simulation_count===20000&&models.every(k=>a.models?.[k]),'AUDIT_REFERENCE_UNAVAILABLE');
 const rows=models.map(k=>({model:k,paths:8,pass:replayWitness(a.models[k].witness),fullReducer:a.models[k].full_reducer_match===true}));
 const legacy=ref.legacy_jump_reference, j=legacy?.audit;
 if(j?.version==='LEGACY_JUMP_SAME_SHOCK_V1'){
  let pass=false;
  try{pass=typeof legacy.input_sha256==='string'&&/^[a-f0-9]{64}$/.test(legacy.input_sha256)&&j.input_sha256===legacy.input_sha256&&j.simulation_count===20000&&checkLegacyWitness(j.witness,j.terminal);}catch{}
  rows.push({model:'CRO_LEGACY_JUMP',paths:8,pass,fullReducer:pass&&j.full_path_match===true});
 }
 return rows;
}
export function evaluatePolicyPlan(input,result){
 const {costBps,turnoverCapPct,bufferTickers}=input;
 must(num(costBps)&&costBps>=0&&costBps<=1000&&num(turnoverCapPct)&&turnoverCapPct>=0&&turnoverCapPct<=100&&Array.isArray(bufferTickers)&&bufferTickers.join(',')==='BOXX,SHY','INVALID_POLICY_CONSTRAINTS');
 const turnover=Math.max(result.trim_pp,result.add_pp),cost=(result.trim_pp+result.add_pp)*costBps/10000;
 const cashAfterFee=result.after_cash_pct-cost,postNav=100-cost;
 const buffer=sum(result.plan.rows.filter(r=>bufferTickers.includes(r.ticker)).map(r=>r.postTradeWeightPct));
 const bufferAfterFee=postNav>0?100*buffer/postNav:null,cashWeightAfterFee=postNav>0?100*cashAfterFee/postNav:null;
 const eps=1e-7,reasons=[];
 if(turnover>turnoverCapPct+eps)reasons.push('REBALANCE_TURNOVER_CAP_EXCEEDED');
 if(cashAfterFee<-eps||postNav<=0)reasons.push('REBALANCE_COST_CASH_DEFICIT');
 if(bufferAfterFee!=null&&bufferAfterFee<input.bufferFloorPct-eps)reasons.push('REBALANCE_BUFFER_FLOOR_BREACH');
 if(cashWeightAfterFee!=null&&Math.abs(cashWeightAfterFee-input.targetCashPct)>.05)reasons.push('REBALANCE_TARGET_CASH_RESIDUAL');
 return {research_only:true,execution_permission:false,mode:'EXPLICIT_POLICY_CANDIDATE_NOT_BROWSER_STATE',status:reasons.length?'BLOCKED':'CANDIDATE_PASS',reason:reasons[0]||'REBALANCE_EXPLICIT_POLICY_CANDIDATE',reasons,turnover_pct:turnover,gross_cost_pp:cost,post_cost_cash_weight_pct:cashWeightAfterFee,post_cost_buffer_weight_pct:bufferAfterFee,plan:result.plan,policy_sha256:input.policy_sha256,target_sha256:input.target_sha256,anchor_sha256:input.anchor_sha256};
}
export function previewInput(parent,target,fields,now=Date.now()){
 const ex=parent?.portfolio_risk?.exposure;
 must(ex?.basis==='VALID_AUTOMATED_CAPTURE'&&ex.as_of===parent.nav_as_of&&Array.isArray(ex.holdings)&&num(ex.model_nav_twd)&&ex.model_nav_twd>0,'PREVIEW_NAV_UNAVAILABLE');
 const src=Date.parse(target?.target_source_generated_at), generated=Date.parse(parent.generated_at),expiry=Date.parse(fields.expires);
 must(Number.isFinite(src)&&src<=now&&Number.isFinite(generated)&&generated<=now&&Number.isFinite(expiry)&&expiry>now,'PREVIEW_TIME_INVALID');
 const raw=[fields.band,fields.cost,fields.turnover,fields.floor];
 must(raw.every(v=>typeof v==='string'&&v.trim()&&Number.isFinite(Number(v)))&&['ALLOW','BLOCK'].includes(fields.addMode),'PREVIEW_FIELDS_REQUIRED');
 const [band,cost,turnover,floor]=raw.map(Number);
 must(band>=.5&&band<=10&&Number.isInteger(cost)&&cost>=0&&cost<=1000&&turnover>=0&&turnover<=100&&floor>=0&&floor<=80,'PREVIEW_FIELDS_INVALID');
 const t=target.target_weights_pct, cash=target.cash_target_weight_pct;
 must(t&&Object.keys(t).length>0&&Object.keys(t).length<=39&&Object.values(t).every(v=>num(v)&&v>=0&&v<=100)&&num(cash)&&cash>=0&&near(sum(Object.values(t))+cash,100),'PREVIEW_TARGET_INVALID');
 const h=ex.holdings;
 must(h.length<=40&&new Set(h.map(x=>x.ticker)).size===h.length&&h.every(x=>typeof x.ticker==='string'&&num(x.market_value_twd)&&x.market_value_twd>=0&&num(x.weight)&&x.weight>=0&&near(x.market_value_twd/ex.model_nav_twd,x.weight))&&Math.abs(sum(h.map(x=>x.market_value_twd))-ex.model_nav_twd)<=.01&&near(sum(h.map(x=>x.weight)),1),'PREVIEW_EXPOSURE_INVALID');
 const c=h.filter(x=>x.ticker==='__TWD_CASH__');must(c.length===1,'PREVIEW_CASH_UNAVAILABLE');
 const held=Object.fromEntries(h.filter(x=>x.ticker!=='__TWD_CASH__'&&x.market_value_twd>0).map(x=>[x.ticker,x.weight*100]));
 must(Object.keys(held).every(k=>Object.hasOwn(t,k))&&Object.keys(t).every(k=>Object.hasOwn(held,k)||['BOXX','SHY'].includes(k)),'PREVIEW_UNIVERSE_MISMATCH');
 return {input:{rows:Object.keys(t).sort().map(ticker=>({ticker,currentWeightPct:held[ticker]||0,targetWeightPct:t[ticker]})),bandPp:band,addDisabled:fields.addMode==='BLOCK',targetCashPct:cash,bufferFloorPct:floor,currentBufferPct:(held.BOXX||0)+(held.SHY||0),costBps:cost,turnoverCapPct:turnover,bufferTickers:['BOXX','SHY']},nav:parent.nav_as_of,navValue:ex.model_nav_twd,targetAgeDays:Math.floor((now-src)/86400000),targetAfterNav:src>Date.parse(parent.nav_as_of+'T23:59:59+08:00'),zeroCashTarget:cash===0};
}
