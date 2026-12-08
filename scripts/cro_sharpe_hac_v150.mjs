// AGENT 1.5.0: standalone research-only module. Never used to authorize trades.
export function weeklySharpeHac(rows, annualRf) {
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
