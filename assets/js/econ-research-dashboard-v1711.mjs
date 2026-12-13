// Owner-only, verified aggregate research snapshot. No browser statistical refit.
const object=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const count=x=>Number.isSafeInteger(x)&&x>=0;
const nullableCount=x=>x===null||count(x);
const probability=x=>x===null||(typeof x==='number'&&Number.isFinite(x)&&x>=0&&x<=1);
const finiteOrNull=x=>x===null||(typeof x==='number'&&Number.isFinite(x));
const token=x=>typeof x==='string'&&x.length>0&&x.length<=150;
const digestPattern=/^[a-f0-9]{64}$/;
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const date=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x));
const time=x=>typeof x==='string'&&Number.isFinite(Date.parse(x));
const array=(x,n)=>Array.isArray(x)&&x.length<=n;
const counters=x=>object(x)&&Object.keys(x).length<=32&&Object.entries(x).every(([k,v])=>token(k)&&count(v));
const flags=['execution_permission','ranking_permission','model_promotion_permission','pit_permission','inference_permission'];
const horizons=[1,4,12], costs=[.5,1,2], trials=[1,2,5,10,20,50,100];
function require(x){if(!x)throw Error('INVALID_RESEARCH_SNAPSHOT');}
function validateSummary(s){
    require(object(s)&&s.version==='ECON_DASHBOARD_V1711'&&s.status==='RESEARCH_ONLY'&&s.research_only===true&&
        flags.every(k=>s[k]===false)&&s.historical_search_complete===false&&s.holdout_status==='CONTAMINATED_HOLDOUT'&&
        uuid.test(s.report_id)&&/^[a-f0-9]{40}$/.test(s.commit)&&digestPattern.test(s.source_sections_sha256));
    require(object(s.formal)&&s.formal.dsr==='BLOCKED_INCOMPLETE_TRIAL_REGISTRY'&&
        ['pbo','rc','spa'].every(k=>s.formal[k]==='BLOCKED_NO_ADMITTED_TRIAL_FAMILY'));
    const r=s.registry;require(object(r)&&token(r.status)&&nullableCount(r.count)&&r.independent_trial_count===null&&array(r.families,4));
    for(const f of r.families){require(object(f)&&['legacy','optimizer','panel','placebo'].includes(f.lane)&&token(f.status)&&count(f.count)&&
        (f.status_counts===null?f.count===0:counters(f.status_counts)&&Object.values(f.status_counts).reduce((a,b)=>a+b,0)===f.count));}
    require(new Set(r.families.map(f=>f.lane)).size===r.families.length&&(r.count===null?r.families.length===0:r.families.reduce((a,b)=>a+b.count,0)===r.count));
    const f=s.forward;require(object(f)&&['REGISTERED','NOT_AVAILABLE'].includes(f.status));
    if(f.status==='REGISTERED'){
        require(f.protocol==='ECON_PANEL_FORWARD_48_V1'&&digestPattern.test(f.protocol_sha256)&&time(f.registered_at)&&time(f.as_of)&&date(f.start)&&date(f.last_signal)&&date(f.end)&&
            f.scheduled_archive_weeks===60&&f.trial_definitions===15&&count(f.pre_registration_archive_count)&&counters(f.week_counts)&&
            Object.values(f.week_counts).reduce((a,b)=>a+b,0)===60&&array(f.horizons,3)&&f.horizons.length===3&&
            ['COLLECTING','BLOCKED_MISSING_MATURE_EVIDENCE','DATA_COMPLETE_RESEARCH_ONLY'].includes(f.admission)&&
            f.inference_permission===false&&f.untouched_holdout_certified===false&&typeof f.complete_loss_family==='boolean'&&
            array(f.missing_dates,60)&&f.missing_dates.every(date)&&(f.next_pending===null||date(f.next_pending)));
        require(f.horizons.every((h,i)=>object(h)&&h.horizon===horizons[i]&&h.scheduled===48&&counters(h.counts)&&Object.values(h.counts).reduce((a,b)=>a+b,0)===48));
    }
    const rc=s.robustness;require(object(rc)&&token(rc.status)&&array(rc.tests,6)&&array(rc.origins,3));
    require(rc.tests.every(t=>object(t)&&horizons.includes(t.horizon)&&['RC','SPA'].includes(t.test)&&probability(t.raw_p)&&probability(t.holm_p)));
    require(rc.origins.every(o=>object(o)&&horizons.includes(o.horizon)&&nullableCount(o.common_origins)&&nullableCount(o.scheduled_origins)&&token(o.status)));
    const pl=s.placebo;require(object(pl)&&token(pl.status)&&array(pl.horizons,3));
    for(const h of pl.horizons){require(object(h)&&horizons.includes(h.horizon)&&token(h.status)&&nullableCount(h.common_origins)&&
        finiteOrNull(h.real_r2)&&probability(h.real_holm_p)&&probability(h.joint_rc_holm_p)&&array(h.groups,3));
        require(h.groups.every(g=>object(g)&&token(g.method)&&count(g.variants)&&count(g.at_least_real)&&g.at_least_real<=g.variants&&count(g.beat_train_mean)&&g.beat_train_mean<=g.variants));}
    const c=s.calendar;require(object(c)&&token(c.status)&&array(c.formal_blockers,12)&&c.formal_blockers.every(token)&&array(c.scenarios,3));
    for(const q of c.scenarios){require(object(q)&&costs.includes(q.cost_multiplier)&&token(q.conditional_status)&&probability(q.conditional_pbo)&&
        ['scheduled_weeks','valid_net_weeks','valid_excess_weeks','longest_net_weeks','longest_excess_weeks'].every(k=>count(q[k]))&&
        q.valid_net_weeks<=q.scheduled_weeks&&q.valid_excess_weeks<=q.valid_net_weeks&&q.longest_net_weeks<=q.valid_net_weeks&&q.longest_excess_weeks<=q.valid_excess_weeks&&
        array(q.partitions,4)&&array(q.dsr,5));
        require(q.partitions.every(p=>object(p)&&[6,8,10,12].includes(p.blocks)&&nullableCount(p.used_weeks)&&nullableCount(p.valid_splits)&&probability(p.conditional_pbo)&&token(p.status)));
        require(q.dsr.every(g=>object(g)&&token(g.method)&&array(g.grid,7)&&g.grid.every(t=>object(t)&&trials.includes(t.assumed_independent_trials)&&t.dispersion_scale===1&&probability(t.conditional_dsr))));
    }
    require(new Set(c.scenarios.map(q=>q.cost_multiplier)).size===c.scenarios.length);
}
export async function verifyResearchDashboard(envelope){
    require(object(envelope)&&uuid.test(envelope.report_id)&&time(envelope.recorded_at)&&digestPattern.test(envelope.summary_sha256)&&typeof envelope.summary_text==='string'&&
        ['ARCHIVED','ARCHIVE_BLOCKED','ARCHIVE_UNCONFIRMED','NOT_ENABLED','NOT_ARCHIVED'].includes(envelope.archive_status));
    const raw=new TextEncoder().encode(envelope.summary_text);
    require(raw.length>0&&raw.length<=32768&&globalThis.crypto?.subtle);
    const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw)),x=>x.toString(16).padStart(2,'0')).join('');
    require(hash===envelope.summary_sha256);
    const summary=JSON.parse(envelope.summary_text);validateSummary(summary);
    require(summary.report_id===envelope.report_id);
    const c=envelope.capacity;
    require(object(c)&&c.full_limit_bytes===64000000&&c.monitor_limit_bytes===8000000&&
        ['full_used_bytes','block_bytes','receipt_bytes','legacy_bytes','unique_blocks','full_receipts','index_encoded_saved_bytes','monitor_used_before_bytes','monitor_receipts_before'].every(k=>count(c[k]))&&
        c.full_used_bytes===c.block_bytes+c.receipt_bytes+c.legacy_bytes&&
        nullableCount(c.latest_full_new_bytes)&&count(envelope.receipt_bytes)&&envelope.receipt_bytes>=raw.length&&
        c.monitor_used_before_bytes+envelope.receipt_bytes<=c.monitor_limit_bytes);
    require(envelope.archive_status==='ARCHIVED'?c.latest_full_new_bytes!==null&&c.latest_full_new_bytes<=c.full_used_bytes:c.latest_full_new_bytes===null);
    return {report_id:envelope.report_id,recorded_at:envelope.recorded_at,summary_sha256:hash,archive_status:envelope.archive_status,
        summary,capacity:{...c,monitor_used_bytes:c.monitor_used_before_bytes+envelope.receipt_bytes}};
}
