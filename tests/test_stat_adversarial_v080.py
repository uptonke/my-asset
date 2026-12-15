"""Deterministic adversarial STAT regressions (no private data or transport)."""
import copy
import random
import unittest
from fractions import Fraction

from scripts.stat_financial_adapters_v060 import adapt, digest
from scripts.stat_comparison_v020 import evaluate as aggregate
from scripts.stat_sensitivity_v040 import evaluate as sensitivity
from test_stat_financial_adapters_v060 import mc, opt, perf, run, econ
from test_stat_comparison_v020 import fixture as binary, bind as bind_binary, ASOF as B_ASOF
from test_stat_sensitivity_v040 import fixture as paired, bind as bind_paired, ASOF as P_ASOF

class AdversarialTests(unittest.TestCase):
    def test_mc_impossible_tail_losses(self):
        for metric in ("var_loss","es_loss"):
            c=mc()
            c["payload"]["models"]["NORMAL_SAMPLE"]["tail"]["0.95"][metric]=1.01
            with self.subTest(metric=metric):
                self.assertEqual(run(c,expected_family=["NORMAL_SAMPLE"])["status"],"INCOMPATIBLE")
        c=mc()
        for v in c["payload"]["models"]["NORMAL_SAMPLE"]["tail"].values():
            v.update(var_loss=-.03,es_loss=-.02)
        self.assertEqual(run(c,expected_family=["NORMAL_SAMPLE"])["status"],"DESCRIPTIVE_CONTEXT")

    def test_perf_opt_impossible_net_return(self):
        c=perf()
        c["payload"]["comparison"]["a"]["buy_hold"]["net_return_pct"]=-101
        self.assertEqual(run(c,expected_family=["a","b"])["status"],"INCOMPATIBLE")
        c=opt()
        c["payload"]["rows"][0]["metrics"]["net_cumulative"]=-1.01
        self.assertEqual(run(c)["status"],"INCOMPATIBLE")

    def test_econ_registration_payload_tampering(self):
        c=econ()
        reg=c["payload"]["forward"]["registration"]
        expected=reg["protocol_sha256"]
        reg["spec"]["min_assets"]=1
        self.assertEqual(run(c,expected_protocol_sha256=expected)["status"],"INCOMPATIBLE")

    def test_econ_backdated_or_late_archive(self):
        for stamp in ("2026-12-13T12:00:00Z","2026-12-20T16:00:00Z"):
            c=econ()
            f=c["payload"]["forward"]
            # Only first archive changes; corresponding outcomes must retain all failures.
            f["weeks"][0].update(status="ARCHIVED",recorded_at=stamp,source_payload_sha256="b"*64)
            for h in f["horizons"]:
                h["origins"][0]["status"]="MISSING_OUTCOME_FINAL"
                h["counts"]={"MISSING_SIGNAL_FINAL":1,"MISSING_OUTCOME_FINAL":1,"PENDING":46}
            with self.subTest(stamp=stamp):
                self.assertEqual(run(c,expected_protocol_sha256=f["registration"]["protocol_sha256"])["status"],"INCOMPATIBLE")

    def test_reversal_balanced_composition_property(self):
        rng=random.Random(810)
        for _ in range(40):
            n=rng.randint(2,30); m=rng.randint(2,30)
            a=rng.randrange(n); b=rng.randrange(m)
            p,o=binary(((a,n),(b,m),(a+1,n),(b+1,m)))
            x=aggregate(p,digest(p),o,expected_as_of=B_ASOF)
            self.assertEqual(x["status"],"DESCRIPTIVE_NO_REVERSAL")
            self.assertEqual(Fraction(x["raw_delta_b_minus_a"]),Fraction(2,n+m))
            self.assertEqual(Fraction(x["standardized_delta_b_minus_a"]),Fraction(1,2*n)+Fraction(1,2*m))
            rng.shuffle(o)
            self.assertEqual(aggregate(p,digest(p),o,expected_as_of=B_ASOF),x)

    def test_selective_deletion_and_post_hoc_weights(self):
        p,o=binary()
        frozen=digest(p)
        # Delete only unsuccessful B observations, preserving the original frozen cohort.
        fewer=[r for r in o if not (r["id"].startswith("B:") and r["value"]==0)]
        x=aggregate(p,frozen,fewer,expected_as_of=B_ASOF)
        self.assertEqual(x["status"],"INSUFFICIENT_EVIDENCE")
        self.assertNotIn("pooled",x)
        p["weights"]={"up":[9,10],"down":[1,10]}
        p,o=bind_binary(p,o)
        self.assertEqual(aggregate(p,frozen,o,expected_as_of=B_ASOF)["status"],"INCOMPATIBLE")

    def test_missingness_bounds_cover_every_admissible_value(self):
        p,o=paired()
        missing=o.pop()
        self.assertEqual(missing["arm"],"B")
        report=sensitivity(p,digest(p),o,expected_as_of=P_ASOF)
        bounds=report["windows"]["FULL"]["delta_bounds"]
        lo,hi=map(Fraction,(bounds["lower"],bounds["upper"]))
        self.assertEqual((lo,hi),(Fraction(-1),Fraction(4)))
        for v in range(-10,11):
            full=o+[dict(missing,value=v)]
            point=Fraction(sensitivity(p,digest(p),full,expected_as_of=P_ASOF)["windows"]["FULL"]["delta_distribution"]["mean"])
            self.assertTrue(lo<=point<=hi)
        self.assertNotIn("delta_distribution",report["windows"]["FULL"])

    def test_future_and_duplicate_observations(self):
        p,o=paired()
        for change in ("future","duplicate","foreign"):
            rows=copy.deepcopy(o)
            if change=="future": rows[0]["available_at"]="2027-02-01T00:00:00Z"
            if change=="duplicate": rows.append(copy.deepcopy(rows[0]))
            if change=="foreign": rows[0]["source"]="unrelated"
            self.assertEqual(sensitivity(p,digest(p),rows,expected_as_of=P_ASOF)["status"],"INCOMPATIBLE")

    def test_no_authority_and_hash_binding(self):
        c=mc()
        h=digest(c)
        c["payload"]["models"]["NORMAL_SAMPLE"]["loss_probability"]=0
        x=run(c,expected_family=["NORMAL_SAMPLE"],expected_sha256=h)
        self.assertEqual(x["status"],"INCOMPATIBLE")
        y=run(c,expected_family=["NORMAL_SAMPLE"])
        self.assertEqual(y["status"],"DESCRIPTIVE_CONTEXT")
        for k in ("source_authenticated","inference_permission","pooling_permission","causal_attribution","promotion_authorized","execution_permission"):
            self.assertIs(y[k],False)

if __name__=="__main__":
    unittest.main()
