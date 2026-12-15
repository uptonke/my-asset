import copy
import unittest
from scripts.stat_sensitivity_v040 import evaluate, digest, assess_claim

START = '2027-01-01T00:00:00Z'
END = '2027-01-04T00:00:00Z'
ASOF = '2027-01-05T00:00:00Z'
DATES = [f'2027-01-0{i}T00:00:00Z' for i in range(1,5)]


def fixture():
    p = dict(version='STAT_V040', metric='synthetic_score', kind='bounded_arithmetic',
             unit='score_ticks', direction='higher', currency='NONE', benchmark='NONE',
             cost_basis='NONE', horizon='1d', source='synthetic', cohort='fixed',
             frozen_at='2026-12-31T00:00:00Z', start=START, end=END, as_of=ASOF,
             lower=-10, upper=10, min_pairs=2,
             windows=[dict(id='early', start=DATES[0], end=DATES[1]),
                      dict(id='late', start=DATES[2], end=DATES[3])],
             pairs=[dict(id=str(i), outcome_at=d) for i,d in enumerate(DATES)])
    rows = []
    for i, b in enumerate([2,2,2,-9]):
        for a, v in [('A',0),('B',b)]:
            rows.append(dict(pair_id=str(i), arm=a, source=p['source'], status='OBSERVED',
                             value=v, outcome_at=DATES[i], available_at=DATES[i]))
    return bind(p, rows)


def bind(p, rows):
    for r in rows:
        r['plan_sha256'] = digest(p)
    return p, rows


def run(p, rows):
    return evaluate(p, digest(p), rows, expected_as_of=ASOF)


class StatSensitivityTests(unittest.TestCase):
    def test_windows_and_distribution(self):
        p, rows = fixture()
        out = run(p, rows)
        self.assertEqual(out['status'], 'DESCRIPTIVE_COMPLETE')
        self.assertEqual(out['window_sensitivity'], 'DIRECTION_CHANGES')
        full = out['windows']['FULL']
        self.assertEqual(full['delta_distribution']['mean'], '-3/4')
        self.assertEqual(full['delta_distribution']['median'], '2/1')
        self.assertEqual(full['delta_distribution']['q1'], '-9/1')
        self.assertEqual(full['delta_distribution']['q3'], '2/1')
        self.assertEqual(full['delta_distribution']['min'], '-9/1')
        self.assertEqual(full['delta_distribution']['max'], '2/1')
        self.assertTrue(full['mean_median_direction_conflict'])
        self.assertEqual(out['windows']['early']['delta_distribution']['mean'], '2/1')
        self.assertEqual(out['windows']['late']['delta_distribution']['mean'], '-7/2')
        self.assertFalse(out['statistical_inference'])
        self.assertFalse(out['execution_permission'])

    def test_missing_bounds(self):
        p, rows = fixture()
        rows.pop()
        out = run(p, rows)
        self.assertEqual(out['status'], 'INSUFFICIENT_EVIDENCE')
        full = out['windows']['FULL']
        self.assertEqual(full['coverage']['B']['missing'], 1)
        self.assertEqual(full['coverage']['complete_pairs'], 3)
        self.assertEqual(full['delta_bounds'], {'lower':'-1/1','upper':'4/1'})
        self.assertNotIn('delta_distribution', full)
        self.assertEqual(out['window_sensitivity'], 'INSUFFICIENT_EVIDENCE')
        self.assertIn('early', out['windows'])
        self.assertEqual(out['windows']['early']['status'], 'DESCRIPTIVE_COMPLETE')

    def test_statuses_are_not_zero(self):
        for status in ['FAILED','HELD','ABSTAINED','EXCLUDED']:
            p, rows = fixture()
            rows[-1].update(status=status, value=None)
            out = run(p, rows)
            self.assertEqual(out['windows']['FULL']['coverage']['B'][status.lower()], 1)
            self.assertEqual(out['windows']['FULL']['delta_bounds'], {'lower':'-1/1','upper':'4/1'})
            self.assertNotIn('delta_distribution', out['windows']['FULL'])

    def test_no_cherry_picking(self):
        p, rows = fixture()
        p['windows'].append(dict(id='tiny', start=DATES[0], end=DATES[0]))
        out = run(*bind(p, rows))
        self.assertEqual(out['windows']['tiny']['status'], 'INSUFFICIENT_EVIDENCE')
        self.assertEqual(out['window_sensitivity'], 'INSUFFICIENT_EVIDENCE')
        self.assertEqual(out['status'], 'INSUFFICIENT_EVIDENCE')

    def test_invalid_rows(self):
        for field, val in [('value',True),('value',11),('value',1.0),('value',None),
                           ('source','other'),('arm','C'),('pair_id','unknown'),
                           ('outcome_at',DATES[1]),('available_at','2027-01-06T00:00:00Z'),
                           ('available_at','2026-12-01T00:00:00Z'),('status',[]),
                           ('plan_sha256','0'*64)]:
            p,rows=fixture(); rows[0][field]=val
            with self.subTest(field=field): self.assertEqual(run(p,rows)['status'],'INCOMPATIBLE')
        p,rows=fixture()
        self.assertEqual(run(p,rows+[copy.deepcopy(rows[0])])['status'],'INCOMPATIBLE')

    def test_invalid_plan(self):
        for field,val in [('frozen_at',START),('min_pairs',True),('lower',10),
                          ('upper',10.0),('as_of','2027-01-06T00:00:00Z'),
                          ('windows',[]),('direction',[])]:
            p,rows=fixture(); p[field]=val
            with self.subTest(field=field): self.assertEqual(run(*bind(p,rows))['status'],'INCOMPATIBLE')
        p,rows=fixture(); p['pairs'].append(copy.deepcopy(p['pairs'][0]))
        self.assertEqual(run(*bind(p,rows))['status'],'INCOMPATIBLE')
        p,rows=fixture(); p['windows'].append(dict(p['windows'][0],id='duplicate'))
        self.assertEqual(run(*bind(p,rows))['status'],'INCOMPATIBLE')
        p,rows=fixture()
        self.assertEqual(evaluate(p,'0'*64,rows,expected_as_of=ASOF)['status'],'INCOMPATIBLE')
        p['kind']='sharpe'
        self.assertEqual(run(*bind(p,rows))['status'],'NOT_APPLICABLE')

    def test_order_and_arm_symmetry(self):
        p,rows=fixture(); rows.reverse(); p['pairs'].reverse()
        for r in rows: r['arm']={'A':'B','B':'A'}[r['arm']]
        out=run(*bind(p,rows))
        self.assertEqual(out['windows']['FULL']['delta_distribution']['mean'],'3/4')
        self.assertEqual(out['windows']['FULL']['delta_distribution']['median'],'-2/1')
        self.assertEqual(out['window_sensitivity'],'DIRECTION_CHANGES')

    def test_claim_guard(self):
        p,rows=fixture()
        for claim in ['CAUSAL','SIGNIFICANT','MODEL_SUPERIOR','TRADE','unknown',[]]:
            self.assertEqual(assess_claim(p,digest(p),rows,expected_as_of=ASOF,claim=claim)['status'],'BLOCKED')
        self.assertEqual(assess_claim(p,digest(p),rows,expected_as_of=ASOF,claim='WINDOW_SENSITIVITY')['status'],'DESCRIPTIVE_ONLY')
        rows.pop()
        self.assertEqual(assess_claim(p,digest(p),rows,expected_as_of=ASOF,claim='WINDOW_SENSITIVITY')['status'],'BLOCKED')
        self.assertEqual(assess_claim(p,digest(p),rows,expected_as_of=ASOF,claim='MISSINGNESS_BOUNDS',window='FULL')['status'],'DESCRIPTIVE_ONLY')
        self.assertEqual(assess_claim(p,digest(p),rows,expected_as_of=ASOF,claim='DISTRIBUTION',window='FULL')['status'],'BLOCKED')

    def test_zero_and_lower_direction(self):
        p,rows=fixture()
        for r in rows: r['value']=0
        p['metric']='synthetic_loss_v1'; p['direction']='lower'
        out=run(*bind(p,rows))
        self.assertEqual(out['window_sensitivity'],'NO_DIRECTION_CHANGE')
        self.assertEqual(out['windows']['FULL']['preferred_mean_arm'],'TIE')


if __name__ == '__main__':
    unittest.main()
