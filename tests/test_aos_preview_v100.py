"""V100 acceptance: actual V050 fixed worker + static report, no live services."""
from copy import deepcopy
from html.parser import HTMLParser
import unittest

from aos.preview_v100 import CASES, run_demo, _render, _table
from aos.provider_contract import ContractError
from aos.safe_function_calling import digest
from aos.single_research_agent import build_planner_request
from test_aos_safe_planning import fixture, NAV


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags=[]
        self.attrs=[]
    def handle_starttag(self,tag,attrs):
        self.tags.append(tag)
        self.attrs.extend(attrs)


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reports={case:run_demo(case) for case in CASES}

    def test_actual_success_zero_and_known_unknown_accounting(self):
        r=self.reports["complete"]
        self.assertEqual(r["status"],"COMPLETE_SYNTHETIC_RESEARCH")
        self.assertEqual([(e["row"]["id"],e["row"]["value"],e["row"]["unit"])
                          for e in r["evidence"]],
                         [("PORT_NAV",110,"TWD"),("PORT_CASH",0,"TWD")])
        self.assertEqual(r["actual_provider_calls"],0)
        self.assertEqual(r["actual_provider_spend_usd_micros"],0)
        self.assertIsNone(r["replay_cost_usd_micros"])
        self.assertEqual(r["replay_usage_totals"]["total_tokens"],30)
        self.assertEqual(r["resources_reserved"]["calls"],1)
        self.assertFalse(r["source_verified"])

    def test_negative_cases_no_numeric_evidence(self):
        for case in CASES[1:]:
            with self.subTest(case=case):
                r=self.reports[case]
                self.assertEqual(r["status"],"ABSTAIN")
                self.assertEqual(r["evidence"],[])
                self.assertFalse(r["execution_permission"])
        for case in ("missing","conflict","late"):
            self.assertEqual(self.reports[case]["reason"],"EVIDENCE_INCOMPLETE")
            self.assertEqual(self.reports[case]["resources_reserved"]["calls"],1)
        self.assertEqual(self.reports["refusal"]["reason"],"PLANNER_REFUSAL")
        self.assertEqual(self.reports["budget"]["reason"],"PLANNER_REJECTED")
        self.assertIsNone(self.reports["budget"]["resources_reserved"])

    def test_static_html_and_visible_status(self):
        for case,r in self.reports.items():
            h=_render(case,r)
            parser=Tags()
            parser.feed(h)
            self.assertNotIn("script",parser.tags)
            self.assertNotIn("iframe",parser.tags)
            self.assertNotIn("form",parser.tags)
            self.assertFalse(any(k in ("src","href","action") or k.startswith("on")
                                 for k,v in parser.attrs))
            self.assertIn("default-src 'none'",h)
            self.assertIn("SYNTHETIC ONLY",h)
            self.assertIn(r["status"],h)
            self.assertIn(r["report_sha256"],h)
            self.assertIn("UNKNOWN",h)
            if case=="complete":
                self.assertIn("<td>PORT_CASH</td><td>0</td><td>TWD</td>",h)
            else:
                self.assertIn("no numerical conclusion emitted",h)
                self.assertNotIn("<td>PORT_NAV</td>",h)

    def test_escape_and_report_checksum(self):
        h=_table(("Field",),[("<script>alert(1)</script>",)])
        self.assertIn("&lt;script&gt;",h)
        self.assertNotIn("<script>",h)
        r=deepcopy(self.reports["complete"])
        r["evidence"][0]["row"]["value"]=999
        with self.assertRaisesRegex(ContractError,"PREVIEW_REPORT_SCOPE"):
            _render("complete",r)
        r=deepcopy(self.reports["complete"])
        r["provider_permission"]=True
        r.pop("report_sha256")
        r["report_sha256"]=digest(r)
        with self.assertRaisesRegex(ContractError,"PREVIEW_REPORT_SCOPE"):
            _render("complete",r)

    def test_abstention_with_evidence_is_rejected(self):
        r=deepcopy(self.reports["complete"])
        r["status"]="ABSTAIN"
        r.pop("report_sha256")
        r["report_sha256"]=digest(r)
        with self.assertRaisesRegex(ContractError,"PREVIEW_REPORT_STATUS"):
            _render("missing",r)

    def test_mission_id_matches_v030_plan_id_limit(self):
        c,p=fixture()
        for n in (24,25):
            kw=dict(context=c,policy=p,required_evidence=((NAV,"PORT_NAV"),),
                    provider="openai")
            if n==24:
                build_planner_request("fixture-"+"a"*n,**kw)
            else:
                with self.assertRaisesRegex(ContractError,"AGENT_MISSION"):
                    build_planner_request("fixture-"+"a"*n,**kw)

    def test_unknown_case_denied(self):
        with self.assertRaisesRegex(ContractError,"PREVIEW_CASE"):
            run_demo("real-portfolio")


if __name__=="__main__":
    unittest.main()
