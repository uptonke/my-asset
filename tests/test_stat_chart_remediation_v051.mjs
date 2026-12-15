import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const source = readFileSync(new URL('../assets/js/src/app.bundle.source.js', import.meta.url), 'utf8');
const runtime = readFileSync(new URL('../assets/js/app.bundle.js', import.meta.url), 'utf8');
assert.equal(runtime, source, 'canonical/runtime parity');

const weeklyDate=(i,days=7)=>new Date(Date.UTC(2026,0,3+i*days)).toISOString().slice(0,10);
function exercise(source, overrides={}) {
    const start = source.includes('function statChartNumber(')
        ? source.indexOf('function statChartNumber(') : source.indexOf('function updateCharts() {');
    const end = source.indexOf('const humanApprovalLayer = ref(null);', start);
    assert.ok(start >= 0 && end > start, 'chart function boundaries');
    const chart = () => ({data:{labels:[],datasets:[]},options:{scales:{x:{},y:{}}},update(){}});
    const charts = {hist:chart(),fire:chart(),sml:chart(),cml:chart(),rolling:chart()};
    const items = [
        {ticker:'HIGH',beta:-1,stdDev:70,annualizedReturnRate:80,chartBetaAvailable:true,chartStdAvailable:true},
        {ticker:'ZERO',beta:0,stdDev:0,annualizedReturnRate:0,chartBetaAvailable:true,chartStdAvailable:true},
        {ticker:'MISSING',beta:null,stdDev:'',annualizedReturnRate:null},
        {ticker:'FALLBACK',beta:1,stdDev:20,annualizedReturnRate:5,chartBetaAvailable:false,chartStdAvailable:false}
    ];
    const history = [
        {date:'2028-12-31',assets:100,cost:null},
        {date:'2029-12-31',assets:null,cost:''},
        {date:'2030-12-31',assets:'0',cost:0}
    ];
    const returns = Array.from({length:14},(_,i)=>({date:weeklyDate(i),assets:100,dailyReturn:i===0?null:0})).reverse();
    const input = {items,history,returns,rf:2,rm:8,sm:30,sampleN:13,...overrides};
    const prefix = `
        let chartUpdateFrame=0,chartResizeTimer1=0,chartResizeTimer2=0;
        const chartAlloc=null, chartDetrend=null, chartExcess=null;
        const chartHist=charts.hist, chartFire=charts.fire, chartSML=charts.sml, chartCML=charts.cml, chartRolling=charts.rolling;
        const displayHistory={value:input.history}, navOverlayMode={value:'both'};
        const fireTargets={value:[{year:2030,amount:200}]};
        const groupedHoldings={value:{test:{items:input.items}}};
        const portfolioStats={value:{beta:-0.5}}, stats={value:{annRet:80,annVol:70,psrSampleN:input.sampleN}};
        const totalStockValueTwd={value:100};
        const chartMarketInputs={value:{rf:input.rf,rm:input.rm,sm:input.sm}};
        const riskParams={value:{rf:input.rf,rm:input.rm,sm:input.sm}};
        const enrichedHistory={value:input.returns};
        const navTrendParseDate=d=>Date.parse(d), navTrendTwrIndexPoints=()=>[];
        const initCharts=()=>{},drawCorrelationMatrix=()=>{},resizeAllCharts=()=>{};
        const requestAnimationFrame=f=>(f(),1),cancelAnimationFrame=()=>{},clearTimeout=()=>{},setTimeout=()=>0;
    `;
    class FixedDate extends Date { constructor(...args){super(...(args.length?args:['2031-01-01T00:00:00Z']))} }
    new Function('charts','input','Date',prefix+source.slice(start,end)+'\nupdateCharts();')(charts,input,FixedDate);
    return charts;
}

// Evaluate the actual existing financial producer on raw synthetic marks before
// rendering, not a reimplementation of the Dietz equation.
function producerReturns(source,history,flows){
    const a=source.indexOf('function modifiedDietzPeriod(');
    const b=source.indexOf('        });',source.indexOf('            }).reverse();',a));
    assert.ok(a>=0&&b>a,'producer boundaries');
    return new Function('history','flows',`
        const transactions={value:flows},filteredHistory={value:history};
        const computed=f=>({value:f()});
        `+source.slice(a,b+'        });'.length)+'\\nreturn enrichedHistory.value;')(history,flows);
}

const cases = [
    ['V093 M02 raw NAV missing even with finite producer return',()=>{
        const marks=[{date:weeklyDate(0),assets:100}];
        for(let i=1;i<14;i++)marks.push({date:weeklyDate(i),assets:marks.at(-1).assets*(1+(i%2?.015:.005))});
        const flow=[{date:weeklyDate(13),type:'withdraw',totalCashFlow:-marks[12].assets}];
        const draw=(last,flows,missingKey=false)=>{
            const h=marks.map(x=>({...x}));
            h[13].assets=last;
            if(missingKey)delete h[13].assets;
            const returns=producerReturns(source,h,flows);
            return {returns,c:exercise(source,{returns})};
        };
        // Number(null/blank) is zero in the existing producer. This must not
        // become a valid chart mark, even when the cash flow yields 0 return.
        for(const value of [null,'','  ']){
            const {returns,c}=draw(value,flow);
            assert.equal(returns[0].dailyReturn,0);
            assert.equal(c.rolling.data.datasets[0].data.at(-1),null);
            assert.equal(c.rolling.data.datasets[1].data.at(-1),null);
            assert.equal(c.rolling.data.datasets[0].sampleCounts.at(-1),12);
        }
        for(const value of [null,'',undefined,NaN,Infinity]){
            const {c}=draw(value,[],value===undefined);
            assert.equal(c.rolling.data.datasets[1].data.at(-1),null);
        }
        // A true terminal zero after a documented full outflow is a real mark,
        // not missing. Zero starting capital cannot support the next return.
        for(const zero of [0,'0']){
            const {returns,c}=draw(zero,flow);
            assert.equal(returns[0].dailyReturn,0);
            assert.ok(Number.isFinite(c.rolling.data.datasets[1].data.at(-1)));
            assert.equal(c.rolling.data.datasets[0].sampleCounts.at(-1),13);
        }
        assert.equal(draw(0,[]).c.rolling.data.datasets[1].data.at(-1),null);
        const h=marks.map(x=>({...x})); h[5].assets=null;
        const returns=producerReturns(source,h,[]);
        // A forged finite return cannot defeat raw endpoint validation.
        returns.find(x=>x.date===weeklyDate(5)).dailyReturn=.01;
        returns.find(x=>x.date===weeklyDate(6)).dailyReturn=.01;
        const c=exercise(source,{returns});
        assert.equal(c.rolling.data.datasets[1].data.at(-1),null);
        assert.equal(c.rolling.data.datasets[0].sampleCounts.at(-1),11);
    }],
    ['V093 M06 snapshot, manual clear, reload and distinct input bindings',()=>{
        const a=source.indexOf('function statChartNumber(');
        const b=source.indexOf('function statChartDate(',a);
        const make=new Function(source.slice(a,b)+'\\nreturn {snapshot:statChartMarketSnapshot,edit:statChartEditMarket};')();
        const base=make.snapshot({market_rf:0,market_rm:0,market_sm:0});
        assert.deepEqual([base.rf,base.rm,base.sm],[0,0,0]);
        assert.deepEqual(base.sources,{rf:'macro snapshot',rm:'macro snapshot',sm:'macro snapshot'});
        const missing=make.snapshot({market_rf:null,market_rm:'',market_sm:15});
        assert.deepEqual([missing.rf,missing.rm,missing.sm],[null,null,15]);
        const edited=make.edit(base,'rf','2.5');
        assert.equal(edited.rf,2.5);assert.equal(edited.sources.rf,'manual');
        assert.equal(base.rf,0);
        const cleared=make.edit(edited,'rf','');
        assert.equal(cleared.rf,null);assert.equal(cleared.sources.rf,'unavailable');
        assert.deepEqual(make.snapshot(null),{rf:null,rm:null,sm:null,sources:{rf:'unavailable',rm:'unavailable',sm:'unavailable'}});
        assert.deepEqual(make.snapshot({market_rf:0,market_rm:0,market_sm:0}),base);
        const chart=exercise(source,{rf:base.rf,rm:base.rm,sm:base.sm});
        assert.ok(chart.sml.data.datasets[2].data.every(p=>p.y===0));
        assert.deepEqual(chart.cml.data.datasets[2].data,[]);
        const html=readFileSync(new URL('../index.html',import.meta.url),'utf8');
        for(const k of ['rf','rm','sm']){
            assert.ok(html.includes(':value="chartMarketInputs.'+k+' ?? \'\'"'));
            assert.ok(html.includes('v-model.number="riskParams.'+k+'"'));
            assert.ok(!html.includes('v-model.number="riskParams.'+k+'" @input="statChartManualInput'));
        }
        assert.ok(source.includes('riskParams, chartMarketInputs, statChartManualInput'));
        assert.ok(source.includes('chartMarketInputs.value=statChartMarketSnapshot(null);'));
        assert.ok(source.includes('chartMarketInputs.value=statChartMarketSnapshot(macroData);'));
    }],
    ['V093 R01 FIRE tooltip preserves TWD and date, distinguishes zero from missing',()=>{
        const c=exercise(source,{history:[{date:'2028-12-31',assets:1234567},{date:'2029-12-31',assets:null},{date:'2030-12-31',assets:0}]});
        const label=c.fire.options.plugins.tooltip.callbacks.label;
        const [target,actual]=c.fire.data.datasets;
        assert.ok(label({dataset:actual,raw:1234567,dataIndex:0}).includes('NT$ 1,234,567'));
        assert.ok(label({dataset:actual,raw:1234567,dataIndex:0}).includes('2028-12-31'));
        assert.ok(label({dataset:actual,raw:0,dataIndex:2}).includes('NT$ 0'));
        assert.ok(!label({dataset:actual,raw:null,dataIndex:1}).includes('NT$ 0'));
        assert.ok(label({dataset:target,raw:2000000,dataIndex:0}).includes('NT$ 2,000,000'));
    }],
    ['NAV and cost missing are not zero',()=>{
        const c=exercise(source);
        assert.deepEqual(c.hist.data.datasets[0].data,[100,null,0]);
        assert.deepEqual(c.hist.data.datasets[1].data,[null,null,0]);
        assert.equal(c.hist.data.datasets[0].spanGaps,false);
        assert.equal(c.hist.data.datasets[1].spanGaps,false);
    }],
    ['FIRE actual gaps not connected, target unchanged',()=>{
        const c=exercise(source);
        assert.equal(c.fire.data.datasets[0].spanGaps,true);
        assert.equal(c.fire.data.datasets[1].spanGaps,false);
        assert.deepEqual(c.fire.data.datasets[1].data,[100,null,0]);
    }],
    ['SML keeps negative beta and 80 percent, omits invalid and fallback',()=>{
        const c=exercise(source);
        assert.deepEqual(c.sml.data.datasets[0].data.map(p=>[p.x,p.y]),[[-1,80],[0,0]]);
        assert.deepEqual(c.sml.data.datasets[1].data,[]); // mixed verified/fallback beta cannot attest portfolio beta
        const allKnown=exercise(source,{items:[{ticker:'HIGH',beta:-1,stdDev:70,annualizedReturnRate:80,chartBetaAvailable:true,chartStdAvailable:true}]});
        assert.deepEqual(allKnown.sml.data.datasets[1].data.map(p=>[p.x,p.y]),[[-0.5,80]]);
        assert.equal(c.sml.data.datasets[2].data[0].x,-1);
    }],
    ['CML keeps 70 percent vol and 80 percent return',()=>{
        const c=exercise(source);
        assert.deepEqual(c.cml.data.datasets[0].data.map(p=>[p.x,p.y]),[[70,80],[0,0]]);
        assert.deepEqual(c.cml.data.datasets[1].data.map(p=>[p.x,p.y]),[[70,80]]);
    }],
    ['CML reference has correct slope, invalid sm disables reference',()=>{
        const c=exercise(source);
        const p=c.cml.data.datasets[2].data.at(-1);
        assert.ok(p.x>=60);
        assert.ok(Math.abs((p.y-2)/p.x-0.2)<1e-12);
        assert.deepEqual(exercise(source,{sm:0}).cml.data.datasets[2].data,[]);
        assert.deepEqual(exercise(source,{rm:null}).sml.data.datasets[2].data,[]);
    }],
    ['rolling zero volatility is undefined Sharpe, coverage retained',()=>{
        const c=exercise(source);
        assert.deepEqual(c.rolling.data.datasets[0].data,[null,null]);
        assert.deepEqual(c.rolling.data.datasets[1].data,[null,0]);
        assert.deepEqual(c.rolling.data.datasets[0].sampleCounts,[12,13]);
    }],
    ['H07 constant and roundoff-scale returns never generate extreme Sharpe',()=>{
        for(const values of [Array(13).fill(.01),Array.from({length:13},(_,i)=>100*1.01**(i+1)/(100*1.01**i)-1)]){
            const returns=[null,...values].map((dailyReturn,i)=>({date:weeklyDate(i),assets:100*1.01**i,dailyReturn})).reverse();
            const c=exercise(source,{returns});
            assert.deepEqual(c.rolling.data.datasets[0].data,[null,null]);
            assert.deepEqual(c.rolling.data.datasets[1].data,[null,0]);
        }
        const returns=Array.from({length:14},(_,i)=>({date:weeklyDate(i),assets:100*1.01**i,dailyReturn:i===0?null:.01+(i%2)*1e-8})).reverse();
        const c=exercise(source,{returns});
        assert.ok(Number.isFinite(c.rolling.data.datasets[0].data.at(-1)));
        assert.ok(c.rolling.data.datasets[1].data.at(-1)>0);
    }],
    ['rolling insufficient rows retain date with gap',()=>{
        const returns=Array.from({length:13},(_,i)=>({date:weeklyDate(i),assets:100,dailyReturn:i===0?0:null})).reverse();
        const c=exercise(source,{returns});
        assert.deepEqual(c.rolling.data.labels,[weeklyDate(12)]);
        assert.deepEqual(c.rolling.data.datasets[0].data,[null]);
        assert.deepEqual(c.rolling.data.datasets[1].data,[null]);
        assert.deepEqual(c.rolling.data.datasets[0].sampleCounts,[0]); // first row has no previous NAV
    }],
    ['M01 annual latest valid date and duplicate dates',()=>{
        const history=[{date:'2028-12-31',assets:120},{date:'2028-01-01',assets:100},{date:'2028-02-30',assets:110},
            {date:'2029-12-31',assets:50},{date:'2029-12-31',assets:60}];
        const c=exercise(source,{history});
        assert.deepEqual(c.hist.data.labels,['2028-01-01','2028-12-31']);
        assert.equal(c.fire.data.datasets[1].data[0],120);
        assert.equal(c.fire.data.datasets[1].data[1],null);
    }],
    ['M02 no annualization on nonweekly windows or missing return',()=>{
        for(const days of [1,7,14]){
            const returns=Array.from({length:14},(_,i)=>({date:weeklyDate(i,days),assets:100+i,dailyReturn:i===0?null:.01+(i%2)*.005})).reverse();
            const c=exercise(source,{returns});
            assert.equal(c.rolling.data.datasets[1].data.at(-1)!==null,days===7);
            if(days===7) assert.ok(c.rolling.options.plugins.tooltip.callbacks.label({dataset:c.rolling.data.datasets[1],raw:2,dataIndex:1}).includes('%'));
        }
    }],
    ['M06 missing portfolio sample and raw macro zeros',()=>{
        const c=exercise(source,{sampleN:0,rf:0,rm:0,sm:0});
        assert.deepEqual(c.sml.data.datasets[1].data,[]);
        assert.deepEqual(c.cml.data.datasets[1].data,[]);
        assert.ok(c.sml.data.datasets[2].data.every(p=>p.y===0));
        assert.deepEqual(c.cml.data.datasets[2].data,[]);
    }],
    ['axes not hard clipped',()=>{
        const s=source.slice(source.indexOf('chartSML = new Chart('),source.indexOf('const rollingCtx ='));
        assert.ok(s.includes("text: 'Beta (β)'"));
        assert.ok(!/\b(?:min|max):\s*(?:-20|0|2|40|60)\b/.test(s));
    }]
];
let failures=0;
for(const [name,test] of cases){
    try{test();console.log('PASS',name);}catch(e){failures++;console.error('FAIL',name,e.message);}
}
assert.equal(failures,0,'chart integrity regression failures');
