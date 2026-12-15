"""Offline paired-window descriptive diagnostics. No inference or authority."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json

from .stat_comparison_v020 import Invalid, exact, need, token, timestamp, uint, fraction, sign, preferred

VERSION = 'STAT_V040'
MAX_PAIRS = 5000
MAX_WINDOWS = 32
MAX_ABS = 10**12
METRICS = {'synthetic_score': 'higher', 'synthetic_loss_v1': 'lower'}
PLAN_KEYS = 'version metric kind unit direction currency benchmark cost_basis horizon source cohort frozen_at start end as_of lower upper min_pairs windows pairs'
ROW_KEYS = 'pair_id arm source status value outcome_at available_at plan_sha256'
STATUSES = ('OBSERVED','FAILED','HELD','ABSTAINED','EXCLUDED')
BASE = dict(version=VERSION, research_only=True, source_authenticated=False,
            statistical_inference=False, causal_attribution=False,
            promotion_authorized=False, execution_permission=False)


def digest(plan):
    return sha256(json.dumps(plan, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode()).hexdigest()


def distribution(values):
    """Nonempty complete sample; nearest-rank quartiles, conventional median."""
    v = sorted(values)
    n = len(v)
    return dict(n=n, mean=fraction(Fraction(sum(v), n)),
                median=fraction(Fraction(v[(n-1)//2]+v[n//2], 2)),
                q1=fraction(Fraction(v[(n+3)//4-1])),
                q3=fraction(Fraction(v[(3*n+3)//4-1])),
                min=fraction(Fraction(v[0])), max=fraction(Fraction(v[-1])))


def summarize(ids, observed, lower, upper, min_pairs, direction):
    cov = {a: Counter(observed=0, failed=0, held=0, abstained=0, excluded=0, missing=0) for a in ('A','B')}
    vals = {a: [] for a in ('A','B')}
    deltas = []
    low, high = 0, 0
    for i in ids:
        pair = {}
        for a in ('A','B'):
            status, val = observed.get((i,a), ('MISSING',None))
            cov[a][status.lower()] += 1
            pair[a] = val if status == 'OBSERVED' else None
            if pair[a] is not None:
                vals[a].append(pair[a])
        a,b = pair['A'],pair['B']
        low += (lower if b is None else b) - (upper if a is None else a)
        high += (upper if b is None else b) - (lower if a is None else a)
        if a is not None and b is not None:
            deltas.append(b-a)
    n = len(ids)
    result = dict(status='INSUFFICIENT_EVIDENCE', coverage=dict(A=dict(cov['A']), B=dict(cov['B']),
                  planned_pairs=n, complete_pairs=len(deltas)))
    if n:
        result['delta_bounds'] = dict(lower=fraction(Fraction(low,n)), upper=fraction(Fraction(high,n)))
    if n < min_pairs or len(deltas) != n:
        result['reason'] = 'BELOW_MIN_PAIRS' if n < min_pairs else 'INCOMPLETE_COHORT'
        return result
    d = distribution(deltas)
    m, med = Fraction(d['mean']), Fraction(d['median'])
    return dict(result, status='DESCRIPTIVE_COMPLETE', reason='COMPLETE_DECLARED_COHORT',
                arm_distributions={a:distribution(v) for a,v in vals.items()}, delta_distribution=d,
                mean_median_direction_conflict=sign(m)*sign(med)==-1,
                preferred_mean_arm=preferred(m,direction))


def evaluate(plan, frozen_plan_sha256, observations, *, expected_as_of):
    """Expected digest/as-of supplied by trusted caller; metadata are attestations."""
    def result(status, reason, **extra):
        return dict(BASE, status=status, reason=reason, **extra)
    try:
        need(exact(plan, PLAN_KEYS) and plan['version']==VERSION, 'PLAN_SCHEMA')
        need(all(token(plan[k]) for k in ('metric','kind','unit','direction','currency','benchmark','cost_basis','horizon','source','cohort')), 'METADATA')
        frozen,start,end,asof = (timestamp(plan[k]) for k in ('frozen_at','start','end','as_of'))
        need(frozen < start <= end <= asof and asof==timestamp(expected_as_of), 'PLAN_TIME')
        need(plan['direction'] in ('higher','lower'), 'DIRECTION')
        lo,hi = plan['lower'],plan['upper']
        need(type(lo) is int and type(hi) is int and -MAX_ABS <= lo < hi <= MAX_ABS, 'BOUNDS')
        need(uint(plan['min_pairs'],MAX_PAIRS) and plan['min_pairs']>=2, 'MIN_PAIRS')
        pairs = plan['pairs']
        need(type(pairs) is list and 1<=len(pairs)<=MAX_PAIRS, 'PAIRS')
        dates = {}
        for p in pairs:
            need(exact(p,'id outcome_at') and token(p['id']) and p['id'] not in dates, 'PAIR')
            d = timestamp(p['outcome_at'])
            need(start<=d<=end, 'PAIR_TIME')
            dates[p['id']] = d
        windows = plan['windows']
        need(type(windows) is list and 1<=len(windows)<=MAX_WINDOWS, 'WINDOWS')
        spans = {'FULL':(start,end)}
        for w in windows:
            need(exact(w,'id start end') and token(w['id']) and w['id'] not in spans, 'WINDOW')
            a,b = timestamp(w['start']),timestamp(w['end'])
            need(start<=a<=b<=end and (a,b) not in spans.values(), 'WINDOW_TIME')
            spans[w['id']] = (a,b)
        actual = digest(plan)
        need(type(frozen_plan_sha256) is str and actual==frozen_plan_sha256, 'PLAN_DIGEST')
        if plan['kind']!='bounded_arithmetic':
            return result('NOT_APPLICABLE','UNSUPPORTED_METRIC_KIND')
        if plan['metric'] not in METRICS:
            return result('NOT_APPLICABLE','UNREGISTERED_METRIC')
        need(plan['unit']=='score_ticks' and plan['direction']==METRICS[plan['metric']], 'METRIC_SEMANTICS')
        need(all(plan[k]=='NONE' for k in ('currency','benchmark','cost_basis')), 'METRIC_BASIS')
        need(type(observations) is list and len(observations)<=2*MAX_PAIRS, 'OBSERVATIONS')
        observed = {}
        for r in observations:
            need(exact(r,ROW_KEYS) and token(r['pair_id']) and r['pair_id'] in dates and r['arm'] in ('A','B'), 'ROW')
            k = (r['pair_id'],r['arm'])
            need(k not in observed and r['source']==plan['source'] and r['plan_sha256']==actual, 'ROW_BINDING')
            d,available = timestamp(r['outcome_at']),timestamp(r['available_at'])
            need(d==dates[r['pair_id']] and d<=available<=asof, 'ROW_TIME')
            status,val = r['status'],r['value']
            need(type(status) is str and status in STATUSES, 'ROW_STATUS')
            need((type(val) is int and lo<=val<=hi) if status=='OBSERVED' else val is None, 'ROW_VALUE')
            observed[k] = (status,val)
        reports = {}
        for name,(a,b) in spans.items():
            ids = [i for i,d in dates.items() if a<=d<=b]
            reports[name] = summarize(ids,observed,lo,hi,plan['min_pairs'],plan['direction'])
        complete = all(v['status']=='DESCRIPTIVE_COMPLETE' for v in reports.values())
        sensitivity = 'INSUFFICIENT_EVIDENCE'
        if complete:
            signs = {sign(Fraction(v['delta_distribution']['mean'])) for v in reports.values()}
            sensitivity = 'DIRECTION_CHANGES' if {-1,1}<=signs else 'TIE_PRESENT' if 0 in signs and len(signs)>1 else 'NO_DIRECTION_CHANGE'
        return result('DESCRIPTIVE_COMPLETE' if complete else 'INSUFFICIENT_EVIDENCE',
                      'ALL_WINDOWS_COMPLETE' if complete else 'INCOMPLETE_WINDOW_FAMILY',
                      plan_sha256=actual, unit=plan['unit'], window_sensitivity=sensitivity,
                      bounds_assumption='DECLARED_FINITE_RANGE_NOT_CONFIDENCE_INTERVAL', windows=reports)
    except Invalid as e:
        return result('INCOMPATIBLE',str(e))


def assess_claim(plan, frozen_plan_sha256, observations, *, expected_as_of, claim, window=None):
    """Allow only enumerated descriptive claims; never a free-text truth classifier."""
    out = evaluate(plan,frozen_plan_sha256,observations,expected_as_of=expected_as_of)
    allowed = False
    if type(claim) is str:
        if claim=='WINDOW_SENSITIVITY':
            allowed = window is None and out['status']=='DESCRIPTIVE_COMPLETE'
        elif claim in ('DISTRIBUTION','MISSINGNESS_BOUNDS') and type(window) is str:
            w = out.get('windows',{}).get(window,{})
            allowed = w.get('status')=='DESCRIPTIVE_COMPLETE' if claim=='DISTRIBUTION' else 'delta_bounds' in w
    return dict(BASE, status='DESCRIPTIVE_ONLY' if allowed else 'BLOCKED',
                reason='ENUMERATED_DIAGNOSTIC' if allowed else 'UNSUPPORTED_OR_INCOMPLETE_CLAIM')
