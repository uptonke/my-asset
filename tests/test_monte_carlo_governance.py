import sys
import unittest
from datetime import date,timedelta
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import monte_carlo_backtest as bt
import monte_carlo_model_risk as mr
import monte_carlo_prospective as pro


class GovernanceTests(unittest.TestCase):
    def test_origin_budget_can_reach_500_and_preserves_phase(self):
        self.assertEqual(len(bt.origin_indices(604,104,1,500)),500)
        self.assertEqual(len(bt.origin_indices(604,104,1)),104)
        origins=bt.origin_indices(2000,104,13,100)
        self.assertEqual(len(origins),100)
        self.assertTrue(all(b-a==13 for a,b in zip(origins,origins[1:])))

    def test_mcs_shortfalls_not_bound_by_default_compute_budget(self):
        for level,minimum in ((.95,100),(.975,200),(.99,500)):
            r=mr.mcs_window({"folds":[]},("A","B"),level,"FZ0")
            self.assertEqual(r["minimum_n"],minimum)
            self.assertEqual(r["missing_n"],minimum)

    def test_specification_groups_do_not_select_by_loss(self):
        def record(q):
            return {"status":"RESEARCH_ONLY","tail":{str(l):{"var_loss":q,"es_loss":q+.01}
                    for l in mr.mc.LEVELS}}
        x=mr.split_dispersion({"BASE":{"NORMAL_SHRINK":record(.20),"STUDENT_T_SHRINK":record(.01),
                                        "JUMP_STRESS":record(.09)},
                               "CONDITIONAL":{"EWMA_SHRINK_0":record(.08),"EWMA_SHRINK_0.25":record(.10)}})
        self.assertEqual(len(x["all"]["models"]),5)
        self.assertEqual(len(x["primary"]["models"]),3)
        self.assertEqual(len(x["sensitivity"]["models"]),2)
        self.assertIn("BASE:NORMAL_SHRINK",x["primary"]["models"])
        self.assertAlmostEqual(x["primary"]["levels"]["0.95"]["var_loss"]["range"],.19)

    def records(self,n=15):
        start=date.fromisoformat(pro.START)
        forecast={str(level):{"var":.04,"es":.06} for level in mr.mc.LEVELS}
        return [{"origin":str(start+timedelta(weeks=i)),"weights":{"A":.5},
                 "returns":{"A":.02},"forecasts":{str(h):{m:forecast for m in pro.MODELS}
                 for h in pro.HORIZONS}} for i in range(n)]

    def test_prospective_maturity_and_nonoverlap(self):
        records=self.records()
        one,long=pro.score_records(records)
        self.assertEqual(one["matched"],14)
        self.assertEqual(long["matched"],1)
        # First archived weight is frozen for its own target; future weights don't replace it.
        records[1]["weights"]={"B":.9}
        long2=pro.score_records(records)[1]
        self.assertEqual(long["metrics"],long2["metrics"])

    def test_missing_week_is_not_reconstructed(self):
        records=self.records()
        del records[3]
        one,long=pro.score_records(records)
        self.assertEqual(one["matched"],12)
        self.assertEqual(one["missing_matured_since_protocol_start"],2)
        self.assertEqual(long["matched"],0)
        self.assertEqual(long["missing_matured_since_protocol_start"],1)

    def test_archive_disabled_never_touches_database(self):
        client=Mock()
        out=pro.capture_status({}, {}, client,enabled=False)
        self.assertEqual(out["status"],"NOT_ENABLED")
        client.table.assert_not_called()

    def test_archive_read_paginates_beyond_default_budget(self):
        # Synthetic records with independent exact payload hashes and fresh capture timestamps.
        from econometrics_panel import decision
        from datetime import timedelta
        rows=[]
        for v in self.records(205):
            origin=v["origin"];obs=decision(origin)+timedelta(hours=1)
            v.update(protocol=pro.PROTOCOL,research_only=True,execution_permission=False,
                     observed_at=obs.isoformat())
            payload=pro.encode(v)
            rows.append({"origin":origin,"observed_at":obs.isoformat(),
                         "recorded_at":(obs+timedelta(minutes=1)).isoformat(),
                         "payload_sha256":pro.digest(payload),"payload":payload})
        client=Mock();query=client.table.return_value.select.return_value.order.return_value
        query.gt.return_value=query
        query.limit.return_value.execute.side_effect=[Mock(data=rows[:200]),Mock(data=rows[200:]),Mock(data=[])]
        self.assertEqual(len(pro.read_records(client)),205)


if __name__=="__main__":
    unittest.main()
