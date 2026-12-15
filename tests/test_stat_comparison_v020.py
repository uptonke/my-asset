import copy
import hashlib
import json
import unittest

from scripts.stat_comparison_v020 import evaluate

START = '2027-01-01T00:00:00Z'
END = '2027-01-31T00:00:00Z'
ASOF = '2027-02-01T00:00:00Z'


def digest(plan):
    return hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode()).hexdigest()


def fixture(counts=((90, 100), (2, 20), (19, 20), (20, 100))):
    p = dict(version='STAT_V020', metric='synthetic_success_v1', kind='binary_count', unit='fraction', direction='higher', currency='NONE', benchmark='NONE', cost_basis='NONE', horizon='1d', source='synthetic_v1', cohort='eligible_v1', grouping='fixed_v1', frozen_at='2026-12-31T00:00:00Z', start=START, end=END, as_of=ASOF, failure_policy='BLOCK', excluded={'A': 0, 'B': 0}, weights={'up': [1, 2], 'down': [1, 2]}, slots=[])
    obs = []
    for (arm, group), (success, total) in zip((('A','up'),('A','down'),('B','up'),('B','down')), counts):
        for i in range(total):
            id_ = f'{arm}:{group}:{i}'
            p['slots'].append(dict(id=id_, arm=arm, group=group))
            obs.append(dict(id=id_, source=p['source'], status='OBSERVED', value=int(i < success), outcome_at=START, available_at=END))
    return bind(p, obs)


def bind(p, obs):
    for r in obs:
        r['plan_sha256'] = digest(p)
    return p, obs


def run(p, obs):
    return evaluate(p, digest(p), obs, expected_as_of=ASOF)


class StatComparisonTests(unittest.TestCase):
    def test_exact_reversal(self):
        p, o = fixture()
        x = run(p, o)
        self.assertEqual(x['status'], 'DESCRIPTIVE_REVERSAL')
        self.assertEqual(x['pooled']['A']['rate'], '23/30')
        self.assertEqual(x['pooled']['B']['rate'], '13/40')
        self.assertEqual(x['raw_delta_b_minus_a'], '-53/120')
        self.assertEqual(x['standardized'], {'A':'1/2','B':'23/40'})
        self.assertEqual(x['standardized_delta_b_minus_a'], '3/40')
        self.assertEqual(x['groups']['up']['delta_b_minus_a'], '1/20')
        self.assertEqual(x['groups']['down']['delta_b_minus_a'], '1/10')
        self.assertEqual(x['coverage']['observed'], 240)
        self.assertFalse(x['statistical_inference'])
        self.assertFalse(x['execution_permission'])
        self.assertFalse(x['promotion_authorized'])

    def test_swap_and_order(self):
        p, o = fixture()
        p['slots'].reverse(); o.reverse()
        for s in p['slots']:
            s['arm'] = {'A':'B','B':'A'}[s['arm']]
        x = run(*bind(p, o))
        self.assertEqual(x['status'], 'DESCRIPTIVE_REVERSAL')
        self.assertEqual(x['raw_delta_b_minus_a'], '53/120')
        self.assertEqual(x['standardized_delta_b_minus_a'], '-3/40')

    def test_mixed_tie_equal_composition(self):
        for counts, reason in [(((1,2),(2,2),(2,2),(1,2)), 'MIXED_GROUP_DIRECTIONS'), (((1,2),(1,2),(1,2),(2,2)), 'GROUP_TIE'), (((1,2),(0,2),(2,2),(1,2)), 'NO_STRICT_REVERSAL')]:
            with self.subTest(reason=reason):
                x = run(*fixture(counts))
                self.assertEqual(x['status'], 'DESCRIPTIVE_NO_REVERSAL')
                self.assertEqual(x['reason'], reason)

    def test_missing_no_support_and_exclusions(self):
        p, o = fixture()
        x = run(p, o[:-1]); self.assertEqual(x['status'], 'INSUFFICIENT_EVIDENCE')
        self.assertEqual(x['coverage']['missing'], 1); self.assertNotIn('pooled', x)
        self.assertEqual(run(*fixture(((1,2),(0,0),(2,2),(1,2))))['status'], 'INSUFFICIENT_EVIDENCE')
        p['excluded']['A'] = 1
        self.assertEqual(run(*bind(p,o))['status'], 'INSUFFICIENT_EVIDENCE')

    def test_failure_policy_and_zero(self):
        p, o = fixture(((0,2),(0,2),(1,2),(1,2)))
        o[0].update(status='FAILED', value=None)
        self.assertEqual(run(p,o)['status'], 'INSUFFICIENT_EVIDENCE')
        p['failure_policy'] = 'FAILED_AS_ZERO'
        x = run(*bind(p,o)); self.assertEqual(x['pooled']['A']['rate'], '0/1'); self.assertEqual(x['coverage']['failed'], 1)
        for status in ('HELD','ABSTAINED'):
            o[0]['status'] = status
            self.assertEqual(run(p,o)['status'], 'INSUFFICIENT_EVIDENCE')

    def test_malformed_and_incompatible(self):
        for field, val in [('value',True),('value',2),('value',None),('value',float('nan')),('source','different'),('plan_sha256','0'*64),('available_at','2027-02-02T00:00:00Z'),('available_at','2026-12-01T00:00:00Z'),('outcome_at','2027-02-01T00:00:00Z'),('status',[])]:
            p,o=fixture(((1,2),)*4); o[0][field]=val
            with self.subTest(field=field,val=val): self.assertEqual(run(p,o)['status'],'INCOMPATIBLE')
        p,o=fixture(((1,2),)*4)
        self.assertEqual(run(p,o+[copy.deepcopy(o[0])])['status'],'INCOMPATIBLE')
        o[0]['id']='unknown'; self.assertEqual(run(p,o)['status'],'INCOMPATIBLE')

    def test_plan_guards(self):
        for field,val in [('weights',{'up':[1,2],'down':[1,3]}),('weights',{'up':[1,0],'down':[1,2]}),('weights',{'up':[-1,2],'down':[3,2]}),('frozen_at',START),('unit','percent'),('direction',[]),('as_of','2027-02-02T00:00:00Z'),('excluded',{'A':False,'B':0})]:
            p,o=fixture(((1,2),)*4); p[field]=val
            with self.subTest(field=field): self.assertEqual(run(*bind(p,o))['status'],'INCOMPATIBLE')
        p,o=fixture(((1,2),)*4); p['slots'].append(copy.deepcopy(p['slots'][0])); self.assertEqual(run(*bind(p,o))['status'],'INCOMPATIBLE')
        p,o=fixture(((1,2),)*4); self.assertEqual(evaluate(p,'0'*64,o,expected_as_of=ASOF)['status'],'INCOMPATIBLE')
        p['kind']='sharpe'; self.assertEqual(run(*bind(p,o))['status'],'NOT_APPLICABLE')

    def test_lower_direction_and_zero_weight(self):
        p,o=fixture(((1,2),(0,2),(2,2),(1,2)))
        p['metric']='synthetic_adverse_v1'; p['direction']='lower'; p['weights']={'up':[0,1],'down':[1,1]}
        x=run(*bind(p,o)); self.assertEqual(x['preferred_raw_arm'],'A'); self.assertEqual(x['preferred_standardized_arm'],'A')


if __name__ == '__main__':
    unittest.main()
