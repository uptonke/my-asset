"""Offline binary-outcome composition diagnostic; no authority or inference."""
from collections import Counter
from datetime import datetime, timezone
from fractions import Fraction
from hashlib import sha256
import json
import re

VERSION = 'STAT_V020'
MAX_SLOTS = 10000
MAX_GROUPS = 32
# Explicit versioned synthetic metric registry; no real financial metric is admitted.
METRICS = {'synthetic_success_v1': ('higher', {'BLOCK','FAILED_AS_ZERO'}),
           'synthetic_adverse_v1': ('lower', {'BLOCK'})}
PLAN_KEYS = 'version metric kind unit direction currency benchmark cost_basis horizon source cohort grouping frozen_at start end as_of failure_policy excluded weights slots'
OBS_KEYS = 'id source status value outcome_at available_at plan_sha256'


class Invalid(ValueError):
    pass


def need(ok, code):
    if not ok:
        raise Invalid(code)


def exact(x, keys):
    return type(x) is dict and set(x) == set(keys.split())


def token(x):
    return type(x) is str and re.fullmatch(r'[A-Za-z0-9_.:-]{1,96}', x) is not None


def uint(x, limit=MAX_SLOTS):
    return type(x) is int and 0 <= x <= limit


def timestamp(x):
    need(type(x) is str and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', x), 'TIME_FORMAT')
    try:
        return datetime.strptime(x, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except ValueError:
        raise Invalid('TIME_FORMAT') from None


def fraction(x):
    return f'{x.numerator}/{x.denominator}'


def sign(x):
    return (x > 0) - (x < 0)


def preferred(delta, direction):
    d = sign(delta) * (1 if direction == 'higher' else -1)
    return 'B' if d > 0 else 'A' if d < 0 else 'TIE'


def evaluate(plan, frozen_plan_sha256, observations, *, expected_as_of):
    """Compare complete declared binary cohorts; caller must authenticate freeze/source.

    Returns JSON-safe exact rational strings (fractions, not percentages).
    Input attestations are not independent evidence. Not a matched-pair test.
    """
    base = dict(version=VERSION, research_only=True, execution_permission=False,
                promotion_authorized=False, statistical_inference=False,
                causal_attribution=False, source_authenticated=False)

    def result(status, reason, **extra):
        return {**base, 'status': status, 'reason': reason, **extra}

    try:
        need(exact(plan, PLAN_KEYS) and plan['version'] == VERSION, 'PLAN_SCHEMA')
        need(all(token(plan[k]) for k in ('metric','kind','unit','direction','currency','benchmark','cost_basis','horizon','source','cohort','grouping','failure_policy')), 'PLAN_METADATA')
        need(type(frozen_plan_sha256) is str and re.fullmatch(r'[a-f0-9]{64}', frozen_plan_sha256), 'PLAN_DIGEST')
        frozen, start, end, asof = (timestamp(plan[k]) for k in ('frozen_at','start','end','as_of'))
        need(frozen < start <= end <= asof and asof == timestamp(expected_as_of), 'PLAN_TIME')
        need(plan['direction'] in ('higher','lower') and plan['failure_policy'] in ('BLOCK','FAILED_AS_ZERO'), 'PLAN_POLICY')
        need(exact(plan['excluded'], 'A B') and all(uint(v) for v in plan['excluded'].values()), 'EXCLUSIONS')
        weights = plan['weights']
        need(type(weights) is dict and 2 <= len(weights) <= MAX_GROUPS and all(token(g) for g in weights), 'GROUPS')
        w = {}
        for g, pair in weights.items():
            need(type(pair) is list and len(pair) == 2 and all(uint(v, 1000000) for v in pair) and 0 < pair[1] and pair[0] <= pair[1], 'WEIGHTS')
            w[g] = Fraction(*pair)
        need(sum(w.values()) == 1, 'WEIGHT_SUM')
        slots = plan['slots']
        need(type(slots) is list and 1 <= len(slots) <= MAX_SLOTS, 'SLOTS')
        ids = {}
        for s in slots:
            need(exact(s, 'id arm group') and token(s['id']) and s['arm'] in ('A','B') and token(s['group']) and s['group'] in w, 'SLOT')
            need(s['id'] not in ids, 'DUPLICATE_SLOT')
            ids[s['id']] = (s['arm'], s['group'])
        actual = sha256(json.dumps(plan, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode()).hexdigest()
        need(actual == frozen_plan_sha256, 'PLAN_DIGEST_MISMATCH')
        if plan['kind'] != 'binary_count':
            return result('NOT_APPLICABLE', 'UNSUPPORTED_METRIC_KIND')
        if plan['metric'] not in METRICS:
            return result('NOT_APPLICABLE', 'UNREGISTERED_METRIC')
        direction, policies = METRICS[plan['metric']]
        need(plan['unit'] == 'fraction', 'UNIT')
        need(plan['direction']==direction and plan['failure_policy'] in policies, 'METRIC_POLICY')
        need(all(plan[k]=='NONE' for k in ('currency','benchmark','cost_basis')), 'METRIC_BASIS')
        need(type(observations) is list and len(observations) <= MAX_SLOTS, 'OBSERVATIONS')
        counts = {(a,g): [0,0] for a in ('A','B') for g in w}
        coverage = Counter(observed=0, failed=0, held=0, abstained=0, missing=0)
        seen = set()
        observed_arms = Counter()
        for row in observations:
            need(exact(row, OBS_KEYS) and token(row['id']) and row['id'] in ids and row['id'] not in seen, 'OBSERVATION_ID')
            need(row['source'] == plan['source'] and row['plan_sha256'] == actual, 'OBSERVATION_BINDING')
            outcome, available = timestamp(row['outcome_at']), timestamp(row['available_at'])
            need(start <= outcome <= end and outcome <= available <= asof, 'OBSERVATION_TIME')
            status, value = row['status'], row['value']
            need(type(status) is str and status in ('OBSERVED','FAILED','HELD','ABSTAINED'), 'OBSERVATION_STATUS')
            need((type(value) is int and value in (0,1)) if status == 'OBSERVED' else value is None, 'OBSERVATION_VALUE')
            seen.add(row['id']); coverage[status.lower()] += 1
            if status=='OBSERVED': observed_arms[ids[row['id']][0]]+=1
            if status == 'OBSERVED' or (status == 'FAILED' and plan['failure_policy'] == 'FAILED_AS_ZERO'):
                c = counts[ids[row['id']]]
                c[0] += value if status == 'OBSERVED' else 0
                c[1] += 1
        coverage['missing'] = len(ids) - len(seen)
        cov = dict(coverage, planned=len(ids), excluded=dict(plan['excluded']), scored=sum(c[1] for c in counts.values()))
        if cov['scored'] != len(ids) or any(plan['excluded'].values()):
            return result('INSUFFICIENT_EVIDENCE', 'INCOMPLETE_COHORT', coverage=cov)
        if not all(observed_arms[a]>0 for a in ('A','B')):
            return result('INSUFFICIENT_EVIDENCE', 'NO_OBSERVED_ARM_SUPPORT', coverage=cov)
        if any(c[1] == 0 for c in counts.values()):
            return result('INSUFFICIENT_EVIDENCE', 'NO_COMMON_GROUP_SUPPORT', coverage=cov)
        groups, pooled, standard = {}, {}, {}
        rates = {k: Fraction(*v) for k,v in counts.items()}
        for a in ('A','B'):
            s = sum(counts[a,g][0] for g in w); n = sum(counts[a,g][1] for g in w)
            pooled[a] = dict(successes=s, trials=n, rate=fraction(Fraction(s,n)))
            standard[a] = sum(w[g]*rates[a,g] for g in w)
        raw_delta = Fraction(pooled['B']['rate']) - Fraction(pooled['A']['rate'])
        std_delta = standard['B'] - standard['A']
        deltas = []
        for g in sorted(w):
            d = rates['B',g] - rates['A',g]; deltas.append(d)
            groups[g] = {a: dict(successes=counts[a,g][0], trials=counts[a,g][1], rate=fraction(rates[a,g])) for a in ('A','B')}
            groups[g].update(weight=fraction(w[g]), delta_b_minus_a=fraction(d))
        signs = set(map(sign, deltas))
        reversal = signs in ({1},{-1}) and sign(raw_delta) == -sign(deltas[0])
        reason = 'STRICT_REVERSAL' if reversal else ('MIXED_GROUP_DIRECTIONS' if {-1,1} <= signs else 'GROUP_TIE' if 0 in signs else 'NO_STRICT_REVERSAL')
        return result('DESCRIPTIVE_REVERSAL' if reversal else 'DESCRIPTIVE_NO_REVERSAL', reason,
                      coverage=cov, plan_sha256=actual, groups=groups, pooled=pooled,
                      standardized={a:fraction(v) for a,v in standard.items()},
                      raw_delta_b_minus_a=fraction(raw_delta), standardized_delta_b_minus_a=fraction(std_delta),
                      preferred_raw_arm=preferred(raw_delta,plan['direction']), preferred_standardized_arm=preferred(std_delta,plan['direction']))
    except Invalid as e:
        return result('INCOMPATIBLE', str(e))
