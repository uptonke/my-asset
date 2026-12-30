// GENERATED from assets/js/src/app.bundle.source.js; do not edit manually.
class CroError extends Error {constructor(code){super(code);this.code=code;}}
const CRO_GROUPS=['RETURN','EFFICIENCY','XRAY','REBALANCE','CRISIS','TAIL','EVT'];
const CRO_CONTRACT='CRO_EVIDENCE_SELECTION_V120';
const CRO_STAMP='[AGENT 1.2.0｜證據式解讀｜僅供審查]';
function croProtectedNav(row){return row?.valuation?.capture_mode==='automated_completed_daily_marks';}
function croAlphaFrequency(row){
 const min=row?.minPeriodDays,max=row?.maxPeriodDays,n=row?.n,a=Date.parse(row?.sampleStart),b=Date.parse(row?.sampleEnd);
 if(![min,max,n,a,b].every(Number.isFinite)||n<2||min<=0||max<min)return 'UNKNOWN';
 if(min!==max)return 'MIXED_INTERVALS';
 if(min!==7)return 'NON_WEEKLY';
 if((b-a)/86400000!==(n-1)*7)return 'GAPPED_WEEKLY';
 return 'CONTIGUOUS_WEEKLY';
}
function croNumber(raw,unit='',min=-Infinity,max=Infinity,integer=false){
    if(typeof raw==='string'){
        let t=raw.trim();
        if(unit&&t.endsWith(unit))t=t.slice(0,-unit.length).trim();
        if(!/^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$/.test(t))return null;
        raw=Number(t);
    }
    return typeof raw==='number'&&Number.isFinite(raw)&&raw>=min&&raw<=max&&(!integer||Number.isInteger(raw))?(Object.is(raw,-0)?0:raw):null;
}

function croCommonEligible(common,ends){
 const date=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x))&&new Date(Date.parse(x)).toISOString().slice(0,10)===x&&new Date(Date.parse(x)).getUTCDay()===6;
 if(common?.version!=='1.5.6'||common.status!=='AVAILABLE_RESEARCH_ONLY'||common.research_only!==true||common.execution_permission!==false||!Array.isArray(ends)||!Array.isArray(common.sample_dates))return false;
 const d=common.sample_dates,n=d.length;
 if(n<26||new Set(d).size!==n||!d.every(date)||!Number.isInteger(common.expected)||n>common.expected||n/common.expected<.8||n!==common.n||JSON.stringify(d)!==JSON.stringify(ends))return false;
 return ['SPY_PRICE','SPY_ADJ','TWII_PRICE','TW50_ADJ'].every(k=>{
  const z=common.benchmarks?.[k],p=z?.primary,ci=p?.ci95;
  return z?.status==='AVAILABLE_RESEARCH_ONLY'&&z.method==='CALENDAR_WEEK_BARTLETT_OLS_V1'&&z.research_only===true&&z.execution_permission===false&&z.n===n&&z.expected===common.expected&&z.sample_start===d[0]&&z.sample_end===d.at(-1)&&z.primary_lag===4&&p?.lag===4&&p.status==='ASYMPTOTIC_RESEARCH_ONLY'&&Array.isArray(ci)&&ci.length===2&&[z.alpha_annualized_pct,z.beta,p.p_two_sided,...ci].every(Number.isFinite)&&p.p_two_sided>=0&&p.p_two_sided<=1&&ci[0]<=z.alpha_annualized_pct&&z.alpha_annualized_pct<=ci[1];
 });
}
function croInferenceDashboard(snapshot){
 const c=snapshot?.context,w=c?.weekly,h=w?.hac,common=c?.common_jensen,j=c?.fixed_jensen;
 const fmt=(v,d=2)=>Number.isFinite(v)?v.toFixed(d):'—';
 const forest=(label,value,ci,unit='')=>{
  if(!Number.isFinite(value)||!Array.isArray(ci)||ci.length!==2||!ci.every(Number.isFinite)||ci[0]>value||ci[1]<value)return null;
  const lo=Math.min(0,ci[0]),hi=Math.max(0,ci[1]),range=hi-lo||1;
  return {label,value:fmt(value)+unit,low:fmt(ci[0])+unit,high:fmt(ci[1])+unit,left:(ci[0]-lo)/range*100,right:(ci[1]-lo)/range*100,point:(value-lo)/range*100,zero:(0-lo)/range*100};
 };
 const alpha=(k,label,z)=>({key:k,label,n:z?.n??'—',p:fmt(z?.primary?.p_two_sided,3),status:z?.status??'UNAVAILABLE',plot:forest(label,z?.alpha_annualized_pct,z?.primary?.ci95,'%')});
 return {psr:fmt(w?.psr),sharpe:fmt(w?.sharpe),p:fmt(h?.primary?.p_one_sided,3),sharpePlot:forest('Sharpe',h?.annualized_sharpe,h?.primary?.ci95),
 lags:(h?.sensitivity||[]).map(z=>({lag:z.lag,se:fmt(z.se),p:fmt(z.p_one_sided,3),status:z.status})),
 commonStatus:common?.status??'UNAVAILABLE',eligible:c?.common_eligible===true,n:common?.n??'—',expected:common?.expected??'—',
 alphas:[alpha('SPY_ADJ','SPY 含息代理',common?.benchmarks?.SPY_ADJ),alpha('TW50_ADJ','0050 含息代理',common?.benchmarks?.TW50_ADJ),alpha('SPY_PRICE','SPY 價格',common?.benchmarks?.SPY_PRICE),alpha('TWII_PRICE','台股加權價格',common?.benchmarks?.TWII_PRICE)],
 legacy:[alpha('SPY','SPY 原固定週價格',j?.benchmarks?.SPY),alpha('TWII','台股原固定週價格',j?.benchmarks?.['^TWII'])]};
}

function croRegistry(p){
    if(p?.report_metadata?.not_an_execution_order!==true||p?.return_metrics?.strict_twr_available!==false)
        throw new CroError('FACT_CONTRACT');
    const facts=Object.create(null);
    const add=(id,group,label,value,unit='',min=-Infinity,max=Infinity,integer=false,eligible=true)=>{
        const n=eligible?croNumber(value,unit,min,max,integer):null;
        facts[id]=Object.freeze({id,group,label,value:n,unit});
        return n;
    };
    const flag=(id,group,label,value,allowed)=>{
        facts[id]=Object.freeze({id,group,label,value:allowed.includes(value)?value:null,unit:''});
    };
    const r=p.return_metrics||{},e=p.risk_efficiency||{},x=p.portfolio_xray||{},b=p.regime_rebalance_monitor||{},c=p.tail_crash_radar_1w||{},t=p.same_horizon_tail_comparison||{},v=p.evt_tail_1d_robust||{};
    const n=add('EFF_N','EFFICIENCY','PSR 樣本數',e.historical_psr_sample_n,'',0,1e7,true);
    // Initial frontend defaults are numeric zero, not necessarily measured results.
    const rawN=croNumber(e.raw_return_sample_n??e.historical_psr_sample_n,'',0,1e7,true),riskN=croNumber(e.weekly_risk_sample_n??e.historical_psr_sample_n,'',0,1e7,true);
    const history=rawN!==null&&rawN>=2,riskReady=riskN!==null&&riskN>=2;
    add('RET_DIETZ','RETURN','年化 Modified Dietz 報酬',r.modified_dietz_return_annualized,'%',-100,Infinity,false,history);
    add('RET_MWR','RETURN','年化資金加權報酬 MWR／XIRR',r.money_weighted_return_mwr_xirr_annualized,'%',-100);
    add('RET_CAPM','RETURN','CAPM Alpha 代理值',r.capm_alpha_proxy,'%',-Infinity,Infinity,false,history);
    for(const [prefix,label,z] of [['SPY','SPY',r.realized_jensen_vs_spy||{}],['TWII','台股指數',r.realized_jensen_vs_twii||{}]]){
        const count=add(prefix+'_N','RETURN',label+'迴歸樣本',z.n,'',0,1e7,true);
        const valid=count!==null&&count>=3;
        const inferenceOK=valid&&(z.frequency_status===undefined||z.frequency_status==='CONTIGUOUS_WEEKLY');
        flag(prefix+'_FREQ','RETURN',label+'迴歸頻率',z.frequency_status,['CONTIGUOUS_WEEKLY','MIXED_INTERVALS','NON_WEEKLY','GAPPED_WEEKLY','UNKNOWN']);
        add(prefix+'_ALPHA','RETURN',label+'年化 Jensen Alpha',z.alpha_annualized_pct,'%',-Infinity,Infinity,false,valid);
        add(prefix+'_T','RETURN',label+' HAC t 統計量',z.hac_t_stat,'',-Infinity,Infinity,false,inferenceOK);
        add(prefix+'_P','RETURN',label+' HAC p 值',z.hac_p_value,'',0,1,false,inferenceOK);
        add(prefix+'_LO','RETURN',label+' 95% CI 下限',z.ci95_annualized_pct?.[0],'%',-Infinity,Infinity,false,inferenceOK);
        add(prefix+'_HI','RETURN',label+' 95% CI 上限',z.ci95_annualized_pct?.[1],'%',-Infinity,Infinity,false,inferenceOK);
    }
    const common=r.common_weekly,commonOK=croCommonEligible(common,r.weekly_end_dates);
    for(const [id,label,k] of [['SPY_ADJ','SPY 含息代理年化 Jensen Alpha','SPY_ADJ'],['TW50_ADJ','0050 含息代理年化 Jensen Alpha','TW50_ADJ']]){
        const z=common?.benchmarks?.[k];
        add(id+'_ALPHA','RETURN',label,z?.alpha_annualized_pct,'%',-Infinity,Infinity,false,commonOK);
        add(id+'_P','RETURN',label+' HAC p',z?.primary?.p_two_sided,'',0,1,false,commonOK);
        add(id+'_LO','RETURN',label+' CI 下限',z?.primary?.ci95?.[0],'%',-Infinity,Infinity,false,commonOK);
        add(id+'_HI','RETURN',label+' CI 上限',z?.primary?.ci95?.[1],'%',-Infinity,Infinity,false,commonOK);
    }
    flag('ALPHA_COMMON','RETURN','共同週樣本資格',commonOK?'ELIGIBLE':'UNAVAILABLE',['ELIGIBLE','UNAVAILABLE']);
    add('RET_SPREAD','RETURN','基準 Alpha 差異',r.realized_jensen_benchmark_alpha_spread_pp,'pp',-Infinity,Infinity,false,facts.SPY_ALPHA.value!==null&&facts.TWII_ALPHA.value!==null);
    add('EFF_SHARPE','EFFICIENCY','歷史 Sharpe',e.historical_sharpe,'',-Infinity,Infinity,false,riskReady);
    add('EFF_PSR','EFFICIENCY','PSR（基準 Sharpe = 0）',e.historical_psr,'%',0,100,false,riskReady&&n!==null&&n>=2&&e.historical_psr_benchmark_sharpe===0);
    add('EFF_MIN','EFFICIENCY','MinTRL95 所需觀測數',e.historical_psr_min_track_record_95_obs,'',1,1e9,true,history);
    add('EFF_VOL','EFFICIENCY','年化波動率',e.portfolio_volatility,'%',0,Infinity,false,riskReady);
    add('EFF_SORTINO','EFFICIENCY','Sortino',e.sortino_ratio,'',-Infinity,Infinity,false,riskReady);
    flag('EFF_CONF','EFFICIENCY','週樣本推論狀態',e.weekly_inference_status,['GAPPED_MODEL_CONDITIONAL','MODEL_CONDITIONAL','INSUFFICIENT','UNAVAILABLE']);
    add('EFF_TREYNOR','EFFICIENCY','Treynor（完整期間 Dietz／設定 Beta）',e.treynor_ratio,'',-Infinity,Infinity,false,history);
    add('EFF_DRAG','EFFICIENCY','90 天近似波動拖累（原風險監控口徑）',b.volatility_drag_90d_approx,'%',0,Infinity,false,history);
    add('XRAY_USD','XRAY','美元曝險',x.usd_exposure_pct,'%');
    add('XRAY_PC1','XRAY','PCA 第一主成分解釋比例',x.pc1_explained,'%',0,100);
    const look=['available_official','available_mixed_sources','available_stale_or_unknown_freshness','partial_missing_funds'];
    flag('XRAY_STATUS','XRAY','ETF 穿透狀態',x.etf_lookthrough_status,look);
    const available=look.includes(x.etf_lookthrough_status);
    add('XRAY_SUPPORTED','XRAY','支援 ETF 占整體投組',x.etf_supported_sleeve_pct_of_portfolio,'%',0,100,false,available);
    add('XRAY_MAPPED','XRAY','已映射底層股票占整體投組',x.etf_mapped_underlying_pct_of_portfolio,'%',0,100,false,available);
    add('XRAY_COVERAGE','XRAY','支援 ETF 部位內股票覆蓋率',x.etf_supported_sleeve_equity_coverage_pct,'%',0,100,false,available);
    const top=Array.isArray(x.etf_top_underlying)?x.etf_top_underlying[0]:null;
    const pair=Array.isArray(x.etf_pairwise_constituent_overlap)?x.etf_pairwise_constituent_overlap[0]:null;
    add('XRAY_TOP','XRAY','首列已映射底層持股權重',top?.portfolioWeightPct,'%',0,100,false,available);
    add('XRAY_PAIR','XRAY','首列 ETF 成分股重疊',pair?.overlapPct,'%',0,100,false,available);
    for(const [id,label,rows] of [['XRAY_MISSING','未載入基金數',x.etf_missing_funds],['XRAY_STALE','待更新基金數',x.etf_stale_funds],['XRAY_NONOFF','非官方來源基金數',x.etf_nonofficial_source_funds]])
        add(id,'XRAY',label,Array.isArray(rows)?rows.length:null,'',0,1e7,true,available);
    add('REB_TRIM','REBALANCE','減碼候選數',b.overweight_trim_candidates,'',0,1e7,true);
    add('REB_ADD','REBALANCE','加碼候選數',b.underweight_add_candidates_actionable,'',0,1e7,true);
    add('REB_BLOCK','REBALANCE','受限制加碼候選數',b.underweight_add_candidates_blocked_by_buffer,'',0,1e7,true);
    add('REB_TOTAL_TRIM','REBALANCE','計畫減碼權重合計',b.planned_trim_total_pp,'pp',0);
    add('REB_TOTAL_ADD','REBALANCE','計畫加碼權重合計',b.planned_add_total_pp,'pp',0);
    add('REB_THRESHOLD','REBALANCE','畫面權重偏離門檻',b.rule_threshold_pp,'pp',0);
    add('REB_BUFFER','REBALANCE','流動性緩衝下限',b.buffer_floor_pct,'%',0,100);
    add('REB_CURRENT','REBALANCE','目前流動性緩衝',b.current_buffer_pct,'%',0,100);
    add('REB_CASH','REBALANCE','目標現金權重',b.target_cash_pct,'%',0,100);
    flag('REB_FLOOR','REBALANCE','緩衝限制狀態',b.buffer_floor_status,['DISABLED_ZERO_FLOOR','ACTIVE']);
    flag('REB_BLOCKING','REBALANCE','風險資產加碼限制',b.buffer_blocking_risk_buys,['YES','NO']);
    flag('REB_SELF','REBALANCE','自融資容差',b.self_financing_within_005pp,[true,false]);
    flag('REB_COMPLETE','REBALANCE','目標向量完整',b.target_vector_complete,[true,false]);
    const cn=add('CRISIS_N','CRISIS','危機樣本數',c.crisis_sample_count,'',0,1e7,true);
    const dn=add('DOWNSIDE_N','CRISIS','下檔樣本數',c.downside_sample_count,'',0,1e7,true);
    // Do not treat heuristic fallback values as measured correlations.
    add('CRISIS_CORR','CRISIS','危機相關性',c.crisis_correlation,'',-1,1,false,cn!==null&&cn>=2);
    add('DOWNSIDE_BETA','CRISIS','下檔 Beta',c.downside_beta,'',-Infinity,Infinity,false,dn!==null&&dn>=2);
    const ciLevel=croNumber(c.tail_ci_level_pct,'%',0,100);
    for(const [id,group,label,raw,min,max,ok] of [
        ['CRISIS','CRISIS','危機相關性',c.crisis_correlation_ci95_block_bootstrap,-1,1,cn!==null&&cn>=2],
        ['DOWNSIDE','CRISIS','下檔 Beta',c.downside_beta_ci95_block_bootstrap,-Infinity,Infinity,dn!==null&&dn>=2]]){
        add(id+'_LO',group,label+' CI 下限',raw?.[0],'',min,max,false,ok&&ciLevel===95);
        add(id+'_HI',group,label+' CI 上限',raw?.[1],'',min,max,false,ok&&ciLevel===95);
    }
    const jh=add('TAIL_JH','TAIL','跳躍壓力期間',t.horizon_weeks,'',1,520,true);
    const hh=add('TAIL_HH','TAIL','歷史代理期間',t.historical_horizon_weeks,'',1,520,true);
    const hn=add('TAIL_N','TAIL','歷史代理樣本數',t.historical_sample_count,'',0,1e7,true);
    add('TAIL_HVAR','TAIL','目前權重歷史代理 VaR95',t.historical_current_weight_var95,'%',-Infinity,Infinity,false,hh!==null&&hn!==null&&hn>0);
    add('TAIL_HES','TAIL','目前權重歷史代理 ES95',t.historical_current_weight_es95,'%',-Infinity,Infinity,false,hh!==null&&hn!==null&&hn>0);
    add('TAIL_JVAR','TAIL','假設跳躍壓力 VaR95',t.jump_stress_var95,'%',-Infinity,Infinity,false,jh!==null);
    add('TAIL_JES','TAIL','假設跳躍壓力 ES95',t.jump_stress_es95,'%',-Infinity,Infinity,false,jh!==null);
    add('TAIL_PROB','TAIL','模擬低於門檻的機率',t.jump_stress_probability_below_threshold,'%',0,100,false,jh!==null);
    add('TAIL_THRESH','TAIL','模擬門檻報酬',t.jump_stress_threshold,'%',-Infinity,Infinity,false,jh!==null);
    const en=add('EVT_N','EVT','日樣本數',v.daily_sample_count,'',0,1e7,true);
    const day=v.return_frequency==='daily'&&croNumber(v.horizon_days,'',1,1,true)===1&&en!==null&&en>0;
    add('EVT_XI','EVT','單日尾部形狀 xi',v.evt_shape_xi,'',-Infinity,Infinity,false,day);
    add('EVT_LO','EVT','xi 95% CI 下限',v.evt_shape_xi_ci95_block_bootstrap?.[0],'',-Infinity,Infinity,false,day);
    add('EVT_HI','EVT','xi 95% CI 上限',v.evt_shape_xi_ci95_block_bootstrap?.[1],'',-Infinity,Infinity,false,day);
    add('EVT_VAR','EVT','單日 EVT VaR95',v.evt_var95,'%',-Infinity,Infinity,false,day);
    add('EVT_ES','EVT','單日 EVT ES95',v.evt_es95,'%',-Infinity,Infinity,false,day);
    add('EVT_THRESHOLD','EVT','單日門檻報酬',v.evt_threshold,'%',-Infinity,Infinity,false,day);
    add('EVT_EXCEED','EVT','超越門檻樣本數',v.evt_exceedance_count,'',0,1e7,true,day);
    add('EVT_TESTS','EVT','有效門檻數',v.threshold_valid_count,'',0,1e7,true,day);
    flag('EVT_STABILITY','EVT','門檻符號穩定性',day?v.xi_sign_stability:null,['all_positive','all_negative','mixed','insufficient']);
    return Object.freeze(facts);
}
function croFocusCandidates(facts){
    // One or more valid, numeric, actionable-for-review facts; never raw provider notes.
    const common=facts.ALPHA_COMMON?.value==='ELIGIBLE';
    const alphaIds=common?['SPY_ADJ_ALPHA','TW50_ADJ_ALPHA']:['SPY_ALPHA','TWII_ALPHA','RET_SPREAD'].filter(id=>id==='RET_SPREAD'?['SPY','TWII'].every(k=>!facts[k+'_FREQ']?.value||facts[k+'_FREQ'].value==='CONTIGUOUS_WEEKLY'):!facts[id.replace('_ALPHA','_FREQ')]?.value||facts[id.replace('_ALPHA','_FREQ')].value==='CONTIGUOUS_WEEKLY');
    const ids=['RET_DIETZ','RET_MWR',...alphaIds,'EFF_PSR','EFF_VOL','EFF_SHARPE','XRAY_USD','XRAY_PC1','XRAY_MAPPED','XRAY_PAIR','REB_TRIM','REB_ADD','REB_BLOCK','REB_TOTAL_TRIM','CRISIS_CORR','DOWNSIDE_BETA','TAIL_HES','TAIL_JES','TAIL_PROB','EVT_XI','EVT_ES'];
    return ids.map(id=>facts[id]).filter(f=>f&&typeof f.value==='number'&&Number.isFinite(f.value));
}
function croSelectionSchema(candidates){
    const size=Math.min(3,new Set(candidates.map(f=>f.group)).size);
    if(size===0)throw new CroError('FACT_CONTRACT');
    return {type:'OBJECT',properties:{contract:{type:'STRING',enum:[CRO_CONTRACT]},focus_ids:{type:'ARRAY',items:{type:'STRING',enum:candidates.map(f=>f.id)},minItems:size,maxItems:size}},required:['contract','focus_ids']};
}
function croValidateSelection(text,candidates){
    let obj;
    try{obj=JSON.parse(text);}catch(_){throw new CroError('FACT_VALIDATION');}
    const schema=croSelectionSchema(candidates);
    if(!obj||Array.isArray(obj)||typeof obj!=='object'||Object.keys(obj).sort().join(',')!=='contract,focus_ids'||obj.contract!==CRO_CONTRACT||!Array.isArray(obj.focus_ids)||obj.focus_ids.length!==schema.properties.focus_ids.minItems)
        throw new CroError('FACT_VALIDATION');
    const byId=new Map(candidates.map(f=>[f.id,f]));
    const groups=new Set();
    for(const id of obj.focus_ids){
        if(typeof id!=='string'||!byId.has(id)||groups.has(byId.get(id).group))throw new CroError('FACT_VALIDATION');
        groups.add(byId.get(id).group);
    }
    return Object.freeze(obj.focus_ids.slice());
}

const CRO_V130='[AGENT 1.5.6｜證據式解讀｜僅供審查]';
function croRuleScores(f){
 const val=id=>f[id]?.value??null;
 const has=id=>typeof val(id)==='number'&&Number.isFinite(val(id));
 const negativeAlpha=k=>f[k+'_FREQ']?.value&&val(k+'_FREQ')!=='CONTIGUOUS_WEEKLY'?25:has(k+'_ALPHA')&&val(k+'_ALPHA')<0?(has(k+'_P')&&val(k+'_P')<.05&&has(k+'_HI')&&has(k+'_LO')&&val(k+'_LO')<=val(k+'_HI')&&val(k+'_HI')<0?94:70):25;
 const scores={SPY_ADJ_ALPHA:negativeAlpha('SPY_ADJ'),TW50_ADJ_ALPHA:negativeAlpha('TW50_ADJ'),RET_DIETZ:val('RET_DIETZ')<0?72:30,RET_MWR:32,SPY_ALPHA:negativeAlpha('SPY'),TWII_ALPHA:negativeAlpha('TWII'),RET_SPREAD:38,
 EFF_PSR:val('EFF_PSR')<50?82:val('EFF_PSR')<95?60:30,EFF_VOL:val('EFF_VOL')>=25?76:34,EFF_SHARPE:val('EFF_SHARPE')<0?78:28,
 XRAY_USD:Math.abs(val('XRAY_USD'))>=80?66:36,XRAY_PC1:44,XRAY_MAPPED:val('XRAY_MAPPED')<50?58:24,XRAY_PAIR:val('XRAY_PAIR')>=50?61:32,
 REB_BLOCK:val('REB_BLOCK')>0?100:15,REB_TRIM:val('REB_TRIM')>0?57:15,REB_ADD:val('REB_ADD')>0?56:15,REB_TOTAL_TRIM:val('REB_TOTAL_TRIM')>0?55:15,
 CRISIS_CORR:val('CRISIS_CORR')>=.8?74:42,DOWNSIDE_BETA:val('DOWNSIDE_BETA')>=1.2?73:40,
 TAIL_HES:val('TAIL_HES')<=-10?81:45,TAIL_JES:val('TAIL_JES')<=-20?90:val('TAIL_JES')<=-10?69:45,TAIL_PROB:val('TAIL_PROB')>=10?79:39,
 EVT_XI:has('EVT_LO')&&val('EVT_LO')>0&&val('EVT_STABILITY')==='all_positive'?84:48,EVT_ES:49};
 if(val('EFF_CONF')==='GAPPED_MODEL_CONDITIONAL')for(const id of ['EFF_PSR','EFF_SHARPE','EFF_VOL'])scores[id]-=12;
 if(has('CRISIS_LO')&&has('CRISIS_HI')&&val('CRISIS_LO')<=0&&val('CRISIS_HI')>=0)scores.CRISIS_CORR-=12;
 if(has('DOWNSIDE_LO')&&has('DOWNSIDE_HI')&&val('DOWNSIDE_LO')<=1&&val('DOWNSIDE_HI')>=1)scores.DOWNSIDE_BETA-=12;
 return scores;
}
function croRankRules(f){
 const scores=croRuleScores(f);
 const groups=new Set(),ids=[];
 for(const x of croFocusCandidates(f).slice().sort((a,b)=>(scores[b.id]??0)-(scores[a.id]??0)||(a.id<b.id?-1:a.id>b.id?1:0))){
  if(groups.has(x.group))continue;
  groups.add(x.group);ids.push(x.id);if(ids.length===3)break;
 }
 return ids;
}
function croCompareRanks(a,b,f){
 const groups=ids=>new Set(ids.map(id=>f[id]?.group).filter(Boolean));
 const gb=groups(b);
 return {id_overlap:a.filter(id=>b.includes(id)).length,group_overlap:[...groups(a)].filter(x=>gb.has(x)).length,size:a.length};
}

function croFrequencyAudit(history,frequency){
 const day=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(Date.parse(v)).toISOString().slice(0,10)===v?Date.parse(v)/86400000:null;
 const dates=history.map(r=>day(r.date));
 const sorted=dates.filter(v=>v!==null).sort((a,b)=>a-b);
 const gaps=sorted.slice(1).map((v,i)=>v-sorted[i]);
 const expected=frequency==='Weekly'?7:frequency==='Daily'?1:null;
 const bad=dates.some(v=>v===null)||gaps.some(v=>v<=0);
 const uniform=gaps.length>0&&gaps.every(v=>v===gaps[0]);
 const status=bad?'INVALID_DATES':gaps.length<2?'INSUFFICIENT_INTERVALS':!uniform?'IRREGULAR':expected!==null&&gaps[0]!==expected?'FREQUENCY_MISMATCH':'EQUAL_INTERVALS';
 return {status,intervals:gaps.length,min_days:gaps.length?Math.min(...gaps):null,max_days:gaps.length?Math.max(...gaps):null,expected_days:expected,nonmatching:expected===null?null:gaps.filter(v=>v!==expected).length};
}

function croFixedWeekly(history,calculate){
 const dates=new Map(),week=604800000;
 const empty=status=>({status,expected:0,eligible:0,missing:[],extra:0,returns:[]});
 for(const row of history){
  const d=row.date,t=Date.parse(d);
  if(typeof d!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(d)||!Number.isFinite(t)||new Date(t).toISOString().slice(0,10)!==d||dates.has(t))return empty('INVALID_DATES');
  dates.set(t,row);
 }
 const sat=[...dates.keys()].filter(t=>new Date(t).getUTCDay()===6).sort((a,b)=>a-b);
 if(sat.length<2)return empty('INSUFFICIENT_SATURDAYS');
 const first=sat[0],last=sat.at(-1),expected=(last-first)/week,returns=[],missing=[];
 if(expected>5200)return empty('EXCESSIVE_RANGE');
 for(let end=first+week;end<=last;end+=week){
  const a=dates.get(end-week),b=dates.get(end),d=new Date(end).toISOString().slice(0,10);
  const v=a&&b&&Number(a.assets)>0&&Number(b.assets)>0&&Number.isFinite(Number(a.assets))&&Number.isFinite(Number(b.assets))?calculate(a,b,end-week,end):null;
  if(Number.isFinite(v)&&v>-1)returns.push({end:d,value:v});else missing.push(d);
 }
 return {status:missing.length?'GAPPED_EXACT_WEEKS':'COMPLETE_EXACT_WEEKS',expected,eligible:returns.length,missing,extra:dates.size-sat.length,first:new Date(first).toISOString().slice(0,10),last:new Date(last).toISOString().slice(0,10),returns};
}
// BEGIN shared CRO Sharpe HAC v150
function weeklySharpeHac(rows, annualRf) {
 const base={version:'AGENT 1.5.0',research_only:true,execution_permission:false,method:'CALENDAR_WEEK_BARTLETT_HAC_DELTA_V1',status:'UNAVAILABLE'};
 const day=86400000,week=7*day,annualizer=Math.sqrt(52),lags=[0,1,2,4];
 const bad=reason=>({...base,reason});
 if(!Array.isArray(rows)||typeof annualRf!=='number'||!Number.isFinite(annualRf)||annualRf<=-1)return bad('INVALID_INPUT');
 const valid=[];
 for(const row of rows){
  const date=row?.end,t=Date.parse(date),v=row?.value;
  if(typeof date!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(date)||!Number.isFinite(t)||new Date(t).toISOString().slice(0,10)!==date||new Date(t).getUTCDay()!==6||typeof v!=='number'||!Number.isFinite(v)||v<=-1)return bad('INVALID_WEEK');
  valid.push({t,v});
 }
 valid.sort((a,b)=>a.t-b.t);
 if(new Set(valid.map(x=>x.t)).size!==valid.length)return bad('DUPLICATE_WEEK');
 const n=valid.length;
 if(n<2)return {...bad('INSUFFICIENT_OBSERVATIONS'),n};
 const expected=(valid.at(-1).t-valid[0].t)/week+1,coverage=n/expected;
 const meta={...base,n,expected,coverage,first:new Date(valid[0].t).toISOString().slice(0,10),last:new Date(valid.at(-1).t).toISOString().slice(0,10)};
 if(n<26||coverage<.8)return {...meta,reason:'MINIMUM_26_WEEKS_AND_80PCT_COVERAGE'};
 const rf=Math.expm1(Math.log1p(annualRf)/52),x=valid.map(r=>r.v-rf),mean=x.reduce((a,b)=>a+b,0)/n;
 const variance=x.reduce((a,b)=>a+(b-mean)**2,0)/n;
 if(!Number.isFinite(variance)||variance<=0)return {...meta,reason:'DEGENERATE_VARIANCE'};
 const sigma=Math.sqrt(variance),correction=Math.sqrt((n-1)/n),sr=mean/sigma*correction;
 if(!Number.isFinite(sr))return {...meta,reason:'NONFINITE_SHARPE'};
 // Influence function for mean / population SD, with sample SD scaling.
 const raw=x.map(v=>correction*((v-mean)/sigma-mean*((v-mean)**2-variance)/(2*sigma**3)));
 const center=raw.reduce((a,b)=>a+b,0)/n,g=raw.map(v=>v-center);
 if(g.some(v=>!Number.isFinite(v)))return {...meta,reason:'NONFINITE_INFLUENCE'};
 const dateIndex=new Map(valid.map((r,i)=>[r.t,i])),pairs=[];
 for(let lag=1;lag<=4;lag++){
  let count=0,sum=0;
  for(let i=0;i<n;i++){const j=dateIndex.get(valid[i].t-lag*week);if(j!==undefined){count++;sum+=g[i]*g[j];}}
  pairs.push({lag,count,sum});
 }
 const diagonal=g.reduce((a,b)=>a+b*b,0),normalCdf=z=>{
  const sign=z<0?-1:1,u=Math.abs(z)/Math.SQRT2,t=1/(1+.3275911*u);
  const erf=sign*(1-(((((1.061405429*t-1.453152027)*t)+1.421413741)*t-.284496736)*t+.254829592)*t*Math.exp(-u*u));
  return Math.min(1,Math.max(0,(1+erf)/2));
 };
 const annualSharpe=sr*annualizer;
 const sensitivity=lags.map(L=>{
  const used=pairs.slice(0,L);
  if(used.some(p=>p.count<12))return {lag:L,status:'INSUFFICIENT_CALENDAR_PAIRS',se:null,ci95:null,p_one_sided:null};
  const meat=diagonal+2*used.reduce((sum,p)=>sum+(1-p.lag/(L+1))*p.sum,0);
  const v=meat/(n*n)*n/(n-1);
  if(!Number.isFinite(v)||v<=0)return {lag:L,status:'NONPOSITIVE_HAC_VARIANCE',se:null,ci95:null,p_one_sided:null};
  const se=Math.sqrt(v)*annualizer;
  return {lag:L,status:'ASYMPTOTIC_RESEARCH_ONLY',se,ci95:[annualSharpe-1.95996398454*se,annualSharpe+1.95996398454*se],p_one_sided:normalCdf(-annualSharpe/se)};
 });
 const primary=sensitivity.find(z=>z.lag===4);
 return {...meta,status:primary.status==='ASYMPTOTIC_RESEARCH_ONLY'?'AVAILABLE_RESEARCH_ONLY':'PRIMARY_UNAVAILABLE',
  annualized_sharpe:annualSharpe,primary_lag:4,primary,sensitivity,calendar_pairs:pairs.map(({lag,count})=>({lag,count})),
  assumptions:['Weakly dependent stationary observed excess returns','Missingness must not select returns systematically; gaps remain unfilled','Normal asymptotic delta-method interval, not finite-sample exact','sqrt(52) Sharpe reporting convention; HAC adjusts inference, not annual horizon aggregation','One-sided p-value for Sharpe > 0, not PSR or Bayesian probability']};
}
// END shared CRO Sharpe HAC v150
function croWeeklyRisk(panel,rf,psrFn,minFn){
 const v=panel.returns.map(x=>x.value),n=v.length,coverage=panel.expected?n/panel.expected:0;
 const out={status:panel.status,expected:panel.expected,eligible:n,missing:panel.missing,extra:panel.extra,first:panel.first??null,last:panel.last??null,coverage,vol:null,sharpe:null,sortino:null,psr:null,psr_n:null,min:null,min_status:'UNKNOWN',inference:'INSUFFICIENT',end_dates:panel.returns.map(x=>x.end),hac:panel.expected&&coverage>=.8?weeklySharpeHac(panel.returns,rf):{status:'UNAVAILABLE',reason:'FULL_PANEL_COVERAGE_BELOW_GATE'}};
 if(n<2||!Number.isFinite(rf)||rf<=-1)return out;
 const weeklyRf=Math.expm1(Math.log1p(rf)/52),mean=v.reduce((a,b)=>a+b,0)/n,m2=v.reduce((a,b)=>a+(b-mean)**2,0)/n;
 const sd=Math.sqrt(m2*n/(n-1)),down=Math.sqrt(v.reduce((a,b)=>a+Math.min(0,b-weeklyRf)**2,0)/n);
 const sr=sd>0?(mean-weeklyRf)/sd:null;
 out.vol=sd*Math.sqrt(52)*100;out.sharpe=sr===null?null:sr*Math.sqrt(52);out.sortino=down>0?(mean-weeklyRf)/down*Math.sqrt(52):null;
 if(n<26||coverage<.8||sr===null)return out;
 const opts={sr,srBenchmark:0,skew:v.reduce((a,b)=>a+(b-mean)**3,0)/n/m2**1.5,exKurt:v.reduce((a,b)=>a+(b-mean)**4,0)/n/m2**2-3,nObs:n};
 const p=psrFn(opts),m=minFn(opts);
 if(Number.isFinite(p)){out.psr=p*100;out.psr_n=n;out.inference=panel.missing.length?'GAPPED_MODEL_CONDITIONAL':'MODEL_CONDITIONAL';}
 else out.inference='UNAVAILABLE';
 out.min=m?.finite&&Number.isFinite(m.observations)?m.observations:null;
 out.min_status=m?.finite===false?'NO_FINITE_SOLUTION':m?.finite?'FINITE':'UNKNOWN';
 return out;
}

function croPeriodSharpe(returns,annualRf,periodsPerYear,audit){
 if(audit.status!=='EQUAL_INTERVALS'||returns.length<2||!Number.isFinite(annualRf)||annualRf<=-1||!(periodsPerYear>0)||returns.some(x=>!Number.isFinite(x)||x<=-1))return null;
 const mean=returns.reduce((a,b)=>a+b,0)/returns.length;
 const sd=Math.sqrt(returns.reduce((a,b)=>a+(b-mean)**2,0)/(returns.length-1));
 const rf=Math.expm1(Math.log1p(annualRf)/periodsPerYear);
 return sd>0?(mean-rf)/sd:null;
}

function normCdf(x) {
    const t = 1 / (1 + 0.2316419 * Math.abs(x));
    const d = 0.3989423 * Math.exp(-x * x / 2);
    let prob = d * t * (
        0.3193815 +
        t * (-0.3565638 +
        t * (1.781478 +
        t * (-1.821256 +
        t * 1.330274)))
    );
    prob = 1 - prob;
    return x >= 0 ? prob : 1 - prob;
}

function sharpeMomentVarianceTerm(sr, skew, exKurt) {
    if (!Number.isFinite(sr)) return null;
    const safeSkew = Number.isFinite(skew) ? skew : 0;
    const kurt = (Number.isFinite(exKurt) ? exKurt : 0) + 3; // 轉成常規 kurtosis
    const term = 1 - safeSkew * sr + ((kurt - 1) / 4) * sr * sr;
    return Number.isFinite(term) ? Math.max(1e-12, term) : null;
}

function sharpeStdErrApprox(sr, skew, exKurt, nObs) {
    if (!Number.isFinite(nObs) || nObs <= 1) return null;
    const varianceTerm = sharpeMomentVarianceTerm(sr, skew, exKurt);
    if (!Number.isFinite(varianceTerm)) return null;
    return Math.sqrt(varianceTerm / Math.max(1, nObs - 1));
}

function computeMinTrackRecordLength95({ sr, srBenchmark = 0, skew = 0, exKurt = 0 }) {
    if (!Number.isFinite(sr) || !Number.isFinite(srBenchmark)) return null;
    const varianceTerm = sharpeMomentVarianceTerm(sr, skew, exKurt);
    if (!Number.isFinite(varianceTerm)) return null;

    const sharpeGap = sr - srBenchmark;
    if (sharpeGap <= 0) {
        return { observations: Infinity, rawObservations: Infinity, finite: false };
    }

    // One-sided 95% normal quantile. Same moment adjustment and benchmark as PSR.
    const z95 = 1.6448536269514722;
    const rawObservations = 1 + varianceTerm * Math.pow(z95 / sharpeGap, 2);
    if (!Number.isFinite(rawObservations)) return null;

    return {
        observations: Math.max(2, Math.ceil(rawObservations)),
        rawObservations,
        finite: true
    };
}

function computePSR({ sr, srBenchmark = 0, skew = 0, exKurt = 0, nObs = 0 }) {
    const se = sharpeStdErrApprox(sr, skew, exKurt, nObs);
    if (!Number.isFinite(se) || se <= 0) return null;
    const z = (sr - srBenchmark) / se;
    return normCdf(z);
}

        function validatedXirr(history, ledger) {
            const unavailable = status => ({status, rate:null, residual:null});
            if (history.length < 2) return unavailable('INSUFFICIENT_HISTORY');
            const parseDate = d => {
                const key = String(d || '').slice(0,10);
                const ms = Date.parse(key+'T00:00:00Z');
                return /^\d{4}-\d{2}-\d{2}$/.test(key) && Number.isFinite(ms) && new Date(ms).toISOString().slice(0,10)===key ? ms : NaN;
            };
            const a=parseDate(history[0].date), b=parseDate(history[history.length-1].date);
            const start=Number(history[0].assets), end=Number(history[history.length-1].assets);
            if (!(b>a) || !Number.isFinite(start) || !Number.isFinite(end) || start<=0 || end<=0) return unavailable('INVALID_NAV');
            const cf=new Map([[a,-start],[b,end]]);
            for(const x of ledger){
                const kind=String(x.type || '').trim().toLowerCase();
                if(!['deposit','withdraw'].includes(kind))continue;
                const d=parseDate(x.date), v=Number(x.totalCashFlow);
                if(!Number.isFinite(d)||x.totalCashFlow==null||x.totalCashFlow===''||!Number.isFinite(v))return unavailable('INVALID_FLOW');
                if(d>a&&d<=b){
                    if((kind==='deposit'&&v<0)||(kind==='withdraw'&&v>0))return unavailable('INVALID_FLOW');
                    cf.set(d,(cf.get(d)||0)-v);
                }
            }
            const rows=[...cf.entries()].filter(([,v])=>v!==0).sort((x,y)=>x[0]-y[0]);
            const changes=rows.slice(1).reduce((n,x,i)=>n+Number(Math.sign(x[1])!==Math.sign(rows[i][1])),0);
            if(changes!==1)return unavailable(changes===0?'NO_SIGN_CHANGE':'AMBIGUOUS_SIGN_PATTERN');
            const times=rows.map(([d])=>(d-a)/86400000/365);
            const vals=rows.map(([,v])=>v), scale=Math.max(...vals.map(Math.abs));
            const stable=r=>{
                const z=times.map(t=>-t*r), max=Math.max(...z);
                return vals.reduce((sum,v,i)=>sum+(v/scale)*Math.exp(z[i]-max),0);
            };
            let lo=-Math.log(1e6), hi=Math.log(1e6), fl=stable(lo), fh=stable(hi);
            if(fl===0)hi=lo; else if(fh===0)lo=hi;
            else if(!Number.isFinite(fl)||!Number.isFinite(fh)||Math.sign(fl)===Math.sign(fh))return unavailable('NO_ROOT_IN_SEARCH_RANGE');
            for(let i=0;i<160 && hi-lo>1e-13;i++){
                const mid=(lo+hi)/2, fm=stable(mid);
                if(fm===0){lo=hi=mid;break;}
                if(Math.sign(fl)===Math.sign(fm)){lo=mid;fl=fm;}else hi=mid;
            }
            const r=(lo+hi)/2, residual=vals.reduce((sum,v,i)=>sum+v*Math.exp(-times[i]*r),0);
            if(!Number.isFinite(residual)||Math.abs(residual)>0.02)return unavailable('XNPV_RESIDUAL_TOO_LARGE');
            return {status:'UNIQUE_ROOT_ON_RECORDED_CASHFLOWS',rate:Math.expm1(r),residual};
        }

function currentReturnInputs(history,ledger) {
    const numeric = v => v===null || v===undefined || (typeof v==='string'&&!v.trim()) || !Number.isFinite(Number(v)) ? null : Number(v);
    return {version:1,history:(history||[]).map(r=>[String(r.date||''),numeric(r.assets)]),
        ledger:(ledger||[]).map(r=>[String(r.date||''),String(r.type||'').trim().toLowerCase(),numeric(r.totalCashFlow)])};
}
function compatibleAlphaCache(raw,history,ledger) {
    const source=raw?.source_inputs, current=currentReturnInputs(history,ledger);
    return raw?.schema_version===3 && source?.version===1 &&
        JSON.stringify(source.history)===JSON.stringify(current.history) &&
        JSON.stringify(source.ledger)===JSON.stringify(current.ledger) &&
        raw.status!=='stale_cache';
}

function croCompact(candidates){return {contract:CRO_CONTRACT,columns:['id','group','label','value','unit'],rows:candidates.map(f=>[f.id,f.group,f.label,f.value,f.unit])};}

function makeDietz(ledger){const transactions={value:ledger};
        function modifiedDietzPeriod(startValue, endValue, startTs, endTs) {
            const start = Number(startValue);
            const end = Number(endValue);
            const startMs = Number(startTs);
            const endMs = Number(endTs);
            const periodMs = endMs - startMs;

            if (!Number.isFinite(start) || start <= 0 || !Number.isFinite(end) ||
                !Number.isFinite(startMs) || !Number.isFinite(endMs) || periodMs <= 0) {
                return null;
            }

            let totalFlow = 0;
            let weightedFlow = 0;
            let flowCount = 0;

            (transactions.value || []).forEach((tx) => {
                if (!['deposit','withdraw'].includes(String(tx?.type || '').trim().toLowerCase())) return;
                const txMs = new Date(tx?.date).getTime();
                const amount = Number(tx?.totalCashFlow || 0);
                if (!Number.isFinite(txMs) || !Number.isFinite(amount)) return;
                if (txMs <= startMs || txMs > endMs) return;

                const weight = Math.max(0, Math.min(1, (endMs - txMs) / periodMs));
                totalFlow += amount;
                weightedFlow += amount * weight;
                flowCount += 1;
            });

            const denominator = start + weightedFlow;
            if (!Number.isFinite(denominator) || denominator <= 0) return null;

            const periodReturn = (end - start - totalFlow) / denominator;
            if (!Number.isFinite(periodReturn) || periodReturn <= -1) return null;

            return { periodReturn, totalFlow, weightedFlow, denominator, flowCount };
        }
return modifiedDietzPeriod;
}
        function buildSelfFinancingRebalancePlan(inputRows, basePct, addDisabled, desiredAssetSumPct) {
            const eps = 1e-7;
            const base = Math.max(0, Number(basePct || 0));
            const rows = (inputRows || []).map(row => {
                const currentWeightPct = Number(row.currentWeightPct || 0);
                const hasTargetWeight = row.hasTargetWeight !== false
                    && row.targetWeightPct !== null
                    && row.targetWeightPct !== undefined
                    && Number.isFinite(Number(row.targetWeightPct));
                if (!hasTargetWeight) {
                    return {
                        ...row,
                        hasTargetWeight: false,
                        currentWeightPct,
                        targetWeightPct: null,
                        lowerBoundPct: null,
                        upperBoundPct: null,
                        boundaryBreachHigh: false,
                        boundaryBreachLow: false,
                        boundaryBreach: false,
                        postTradeWeightPct: currentWeightPct,
                        plannedTradeReason: 'MISSING_TARGET'
                    };
                }
                const targetWeightPct = Math.max(0, Number(row.targetWeightPct));
                const lowerBoundPct = Math.max(0, targetWeightPct - base);
                const upperBoundPct = targetWeightPct + base;
                const boundaryBreachHigh = currentWeightPct > upperBoundPct + eps;
                const boundaryBreachLow = currentWeightPct < lowerBoundPct - eps;
                return {
                    ...row,
                    hasTargetWeight: true,
                    currentWeightPct,
                    targetWeightPct,
                    lowerBoundPct,
                    upperBoundPct,
                    boundaryBreachHigh,
                    boundaryBreachLow,
                    boundaryBreach: boundaryBreachHigh || boundaryBreachLow,
                    postTradeWeightPct: currentWeightPct,
                    plannedTradeReason: 'NO_TRADE_ZONE'
                };
            });

            const targetSum = rows.reduce((sum, row) => sum + (row.hasTargetWeight ? Number(row.targetWeightPct || 0) : 0), 0);
            const desiredAssetSum = Number.isFinite(Number(desiredAssetSumPct))
                ? Number(desiredAssetSumPct)
                : targetSum;
            const triggered = rows.some(row => row.boundaryBreach);

            if (!triggered) {
                return {
                    rows,
                    triggered: false,
                    desiredAssetSumPct: desiredAssetSum,
                    unresolvedAssetSumGapPct: desiredAssetSum - rows.reduce((sum, row) => sum + row.currentWeightPct, 0)
                };
            }

            // 1) Minimal trades: project breached holdings back to the no-trade band.
            rows.forEach(row => {
                if (!row.hasTargetWeight) return;
                if (row.boundaryBreachHigh) {
                    row.postTradeWeightPct = row.upperBoundPct;
                    row.plannedTradeReason = 'BAND_TRIM';
                } else if (row.boundaryBreachLow && !addDisabled) {
                    row.postTradeWeightPct = row.lowerBoundPct;
                    row.plannedTradeReason = 'BAND_ADD';
                } else if (row.boundaryBreachLow && addDisabled) {
                    row.plannedTradeReason = 'BLOCKED_ADD';
                }
            });

            // 2) Capital conservation: use released cash on the largest remaining target gaps first.
            // This minimizes extra ticket count and never crosses the model target.
            let balance = desiredAssetSum - rows.reduce((sum, row) => sum + row.postTradeWeightPct, 0);
            if (balance > eps && !addDisabled) {
                const receivers = rows
                    .filter(row => row.hasTargetWeight && row.postTradeWeightPct < row.targetWeightPct - eps)
                    .sort((a, b) => (b.targetWeightPct - b.postTradeWeightPct) - (a.targetWeightPct - a.postTradeWeightPct));
                for (const row of receivers) {
                    if (balance <= eps) break;
                    const room = Math.max(0, row.targetWeightPct - row.postTradeWeightPct);
                    const add = Math.min(room, balance);
                    if (add <= eps) continue;
                    row.postTradeWeightPct += add;
                    balance -= add;
                    row.plannedTradeReason = row.plannedTradeReason === 'BAND_ADD'
                        ? 'BAND_ADD_PLUS_REALLOCATION'
                        : 'REALLOCATION_ADD';
                }
            }

            if (balance < -eps) {
                const funders = rows
                    .filter(row => row.hasTargetWeight && row.postTradeWeightPct > row.targetWeightPct + eps)
                    .sort((a, b) => (b.postTradeWeightPct - b.targetWeightPct) - (a.postTradeWeightPct - a.targetWeightPct));
                for (const row of funders) {
                    if (balance >= -eps) break;
                    const room = Math.max(0, row.postTradeWeightPct - row.targetWeightPct);
                    const trim = Math.min(room, -balance);
                    if (trim <= eps) continue;
                    row.postTradeWeightPct -= trim;
                    balance += trim;
                    row.plannedTradeReason = row.plannedTradeReason === 'BAND_TRIM'
                        ? 'BAND_TRIM_PLUS_REALLOCATION'
                        : 'REALLOCATION_TRIM';
                }
            }

            return {
                rows,
                triggered: true,
                desiredAssetSumPct: desiredAssetSum,
                unresolvedAssetSumGapPct: balance
            };
        }

function getJumpParamsForAsset(asset) {
    const t = String(asset?.ticker || '').trim().toUpperCase();
    const category = String(asset?.category || '');

    const isCrypto = t.endsWith('-USD') || category.includes('加密') || t.includes('BTC') || t.includes('ETH');
    const isLeveraged = ['SSO', '00631L', '00675L'].includes(t);
    const isDefensive = ['USMV'].includes(t);
    const isHardBuffer = ['SHY', 'BOXX'].includes(t);

    if (isHardBuffer) {
        return { lambda: 0.4, mean: -0.03, std: 0.02 };
    }
    if (isDefensive) {
        return { lambda: 0.7, mean: -0.05, std: 0.03 };
    }
    if (isCrypto || isLeveraged) {
        return { lambda: 2.0, mean: -0.18, std: 0.08 };
    }
    return { lambda: 1.2, mean: -0.10, std: 0.05 };
}

function getEffectiveJumpParams(assets, weights) {
    let effLambda = 0;
    let effMean = 0;
    let effStd = 0;

    weights.forEach((w, i) => {
        const jp = getJumpParamsForAsset(assets[i]);
        effLambda += w * jp.lambda;
        effMean += w * jp.mean;
        effStd += w * jp.std;
    });

    return {
        lambda: effLambda,
        mean: effMean,
        std: effStd
    };
}

function simulateJumpDiffusionMoments({
    muWeekly,
    sigmaWeekly,
    jumpLambdaAnnual,
    jumpMean,
    jumpStd,
    horizonWeeks = 13,
    nSims = 400,
    seed = 42
}) {
    const rng = (() => {
        let s = seed;
        return () => {
            s = (s * 1664525 + 1013904223) % 4294967296;
            return s / 4294967296;
        };
    })();

    function randn() {
        let u = 0, v = 0;
        while (u === 0) u = rng();
        while (v === 0) v = rng();
        return Math.sqrt(-2.0 * Math.log(u)) * Math.cos(2.0 * Math.PI * v);
    }

    function poisson(lambda) {
        const L = Math.exp(-lambda);
        let k = 0;
        let p = 1;
        do {
            k++;
            p *= rng();
        } while (p > L);
        return k - 1;
    }

    const lambdaWeekly = Math.max(0, jumpLambdaAnnual / 52);
    const simReturns = [];

    for (let s = 0; s < nSims; s++) {
        let wealth = 1.0;

        for (let w = 0; w < horizonWeeks; w++) {
            const z = randn();
            const jumpCount = poisson(lambdaWeekly);

            let jumpComponent = 0;
            if (jumpCount > 0) {
                jumpComponent =
                    jumpCount * jumpMean +
                    Math.sqrt(jumpCount) * jumpStd * randn();
            }

            let stepRet = muWeekly + sigmaWeekly * z + jumpComponent;
            stepRet = Math.max(-0.95, Math.min(3.0, stepRet));
            wealth *= (1 + stepRet);
        }

        simReturns.push(wealth - 1);
    }

    const n = simReturns.length;
    const mean = simReturns.reduce((a, b) => a + b, 0) / n;
    const variance = simReturns.reduce((a, b) => a + Math.pow(b - mean, 2), 0) / Math.max(1, n - 1);
    const std = Math.sqrt(variance);

    const m3 = simReturns.reduce((a, b) => a + Math.pow(b - mean, 3), 0) / n;
    const m4 = simReturns.reduce((a, b) => a + Math.pow(b - mean, 4), 0) / n;

    const skew = std > 0 ? m3 / Math.pow(std, 3) : 0;
    const kurtEx = std > 0 ? (m4 / Math.pow(std, 4)) - 3 : 0;

    const sorted = [...simReturns].sort((a, b) => a - b);
    const idx05 = Math.max(0, Math.floor(sorted.length * 0.05));
    const q05 = sorted[idx05] ?? mean;

    const tail = sorted.slice(0, idx05 + 1);
    const es05 = tail.length > 0
        ? tail.reduce((a, b) => a + b, 0) / tail.length
        : q05;

    return {
        mean,
        std,
        skew,
        kurtEx,
        q05,
        es05
    };
}
export {croRegistry,croFocusCandidates,croRankRules,croCompareRanks,croCompact,croValidateSelection,croFixedWeekly,croWeeklyRisk,computePSR,computeMinTrackRecordLength95,validatedXirr,compatibleAlphaCache,croCommonEligible,makeDietz,buildSelfFinancingRebalancePlan,getEffectiveJumpParams,simulateJumpDiffusionMoments};
