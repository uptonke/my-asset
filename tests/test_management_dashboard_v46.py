"""Presentation-only regression checks for v4.6. No private data or network."""
from pathlib import Path
import unittest
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]

class ManagementDashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "index.html").read_text(encoding="utf-8")
        cls.dom = BeautifulSoup(cls.html, "html.parser")

    def test_navigation_targets_are_unique_and_inside_summary(self):
        overview = self.dom.find(id="portfolio-overview")
        self.assertIsNotNone(overview)
        summary = overview.find_parent("section", attrs={"v-show": "currentTab === 'summary'"})
        self.assertIsNotNone(summary)
        nav = overview.select_one("nav.management-nav")
        targets = [a["href"] for a in nav.find_all("a")]
        self.assertEqual(targets, ["#portfolio-overview", "#research-performance",
                         "#research-risk", "#research-allocation", "#research-decision",
                         "#research-quality"])
        for target in targets + ["#research-strategy"]:
            nodes = self.dom.find_all(id=target[1:])
            self.assertEqual(len(nodes), 1, target)
            self.assertIn(nodes[0], summary.descendants)

    def test_all_existing_research_modules_are_retained_and_partitioned(self):
        expected = {"research-performance": 8, "research-risk": 4,
                    "research-allocation": 14, "research-decision": 4,
                    "research-quality": 4}
        titles = []
        for group_id, count in expected.items():
            group = self.dom.find(id=group_id)
            modules = group.find_all("details", class_="research-module", recursive=False)
            self.assertEqual(len(modules), count, group_id)
            self.assertEqual(group.select_one(".management-back")["href"], "#portfolio-overview")
            for module in modules:
                self.assertFalse(module.has_attr("open"))
                self.assertIsNotNone(module.select_one(".research-module-body"))
                title = module.select_one(".research-module-name")
                self.assertIsNotNone(title)
                titles.append(title.get_text(strip=True))
        self.assertEqual(len(titles), 34)
        self.assertEqual(len(set(titles)), 34)
        for version in ("v4.0", "v4.1.1", "v4.2", "v4.3", "v4.4", "v4.5.1", "v4.5.2", "v4.5.3"):
            self.assertTrue(any(version in t for t in titles), version)

    def test_overview_does_not_mix_policy_lanes_or_report_dates(self):
        overview = str(self.dom.find(id="portfolio-overview"))
        for field in (
            "performanceAttribution?.nav_as_of",
            "performanceAttribution.generated_at",
            "performancePnlWindow?.start", "performancePnlWindow?.end",
            "performanceAttribution?.active_risk_attribution?.illustrative?.full?.status",
            "performanceAttribution?.active_risk_attribution?.approved?.full?.status",
            "performanceAttribution?.decision_attribution?.nav_bridge?.status",
            "performanceAttribution?.decision_attribution?.cash_flow?.status",
            "performanceAttribution?.decision_attribution?.trading?.status",
            "performanceAttribution?.benchmark_governance?.active_policy?.version_id",
            "performanceAttribution?.portfolio_policy_monitoring?.active_policy?.version_id",
            'v-model="performanceAttributionPeriod"',
        ):
            self.assertIn(field, overview)
        self.assertIn("尚無有效私人報告", overview)
        self.assertIn("研究基準結果不代表正式超額報酬", overview)
        self.assertIn("非精確 TWR", overview)

    def test_existing_application_tabs_and_responsive_styles_remain(self):
        for tab in ("summary", "holdings", "advanced", "analytics", "ledger"):
            self.assertIsNotNone(self.dom.find("section", attrs={"v-show": f"currentTab === '{tab}'"}))
        self.assertIsNotNone(self.dom.find("link", href="assets/css/95-research-workspace.css?v=management-v46"))
        css = (ROOT / "assets/css/95-research-workspace.css").read_text(encoding="utf-8")
        self.assertIn(".management-nav", css)
        self.assertIn(".portfolio-management-header {position:static!important}", css)
        self.assertIn(":focus-visible", css)
        self.assertNotIn("user-scalable=no", self.dom.find("meta", attrs={"name":"viewport"})["content"])

if __name__ == "__main__":
    unittest.main()
