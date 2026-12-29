"""Presentation-only regression checks for v4.6.8. No private data or network."""
from pathlib import Path
import unittest
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
VIEWS = {
    "research-performance": "performance",
    "research-risk": "risk-attribution",
    "research-econometrics": "econometrics",
    "research-allocation": "allocation-policy",
    "research-decision": "decision-attribution",
    "research-quality": "governance",
}
OPTIONS = ["summary","holdings","monitor","ledger","performance","decision-attribution","risk-attribution","analytics:risk","advanced","econometrics","analytics:optimizer","agent","allocation-policy","governance"]
GROUPS = ["投資組合","績效與風險","研究與策略","政策與治理"]

class ManagementDashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "index.html").read_text(encoding="utf-8")
        cls.dom = BeautifulSoup(cls.html, "html.parser")
        cls.css = (ROOT / "assets/css/96-terminal-redesign.css").read_text(encoding="utf-8")

    def test_navigation_has_independent_views(self):
        shell = self.dom.find(id="app")
        self.assertIn("terminal-shell-v467", shell["class"])
        for child in ("header", "aside", "main"):
            self.assertIsNotNone(shell.find(child, recursive=False), child)
        content = shell.select_one("main > .terminal-content")
        sections = content.find_all("section", recursive=False)
        tabs = {s.get("v-show") for s in sections}
        expected = {f"currentTab === '{tab}'" for tab in ("summary", *VIEWS.values(), "monitor", "holdings", "advanced", "analytics", "ledger", "agent")}
        self.assertEqual(tabs, expected)
        self.assertEqual(len(sections), len(expected))
        nav = shell.select_one("aside nav.terminal-navigation")
        buttons = nav.select("button.terminal-nav-button")
        self.assertEqual(len(buttons), len(OPTIONS))
        self.assertEqual([n.get_text(strip=True) for n in nav.find_all("div", class_="terminal-nav-label")], GROUPS)
        for button, option in zip(buttons, OPTIONS):
            tab, _, mode = option.partition(":")
            self.assertIn(f"goToTab('{tab}')", button["@click"])
            self.assertIn(f"currentTab==='{tab}'", button[":aria-current"])
            if mode:
                self.assertIn(f"analyticsViewMode='{mode}'", button["@click"])
        mobile = shell.select_one("select#terminal-mobile-view")
        self.assertEqual([o["value"] for o in mobile.find_all("option", value=True)], OPTIONS)
        self.assertIn("econPage", mobile[":value"])
        self.assertEqual(mobile.find("option", attrs={"v-for":"(label, key) in econPages"})[":value"], "key")
        self.assertEqual(nav.select_one("button.econ-direct")["@click"], "goToTab(key)")
        self.assertIn("goToTab(", mobile["@change"])
        self.assertEqual([g["label"] for g in mobile.find_all("optgroup")], GROUPS)
        for group_id, tab in VIEWS.items():
            nodes = self.dom.find_all(id=group_id)
            self.assertEqual(len(nodes), 1)
            self.assertEqual(nodes[0]["v-show"], f"currentTab === '{tab}'")
            self.assertIs(nodes[0].parent, content)
        self.assertEqual(len(self.dom.find_all(id="research-strategy")), 1)

    def test_all_existing_research_modules_are_retained_and_partitioned(self):
        expected = {"research-performance": 8, "research-risk": 4,
                    "research-allocation": 14, "research-decision": 4,
                    "research-quality": 4}
        titles = []
        for group_id, count in expected.items():
            group = self.dom.find(id=group_id)
            modules = group.find_all("details", class_="research-module", recursive=False)
            self.assertEqual(len(modules), count, group_id)
            self.assertEqual(group.select_one(".management-back")["@click"], "goToTab('summary')")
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
        summary = self.dom.select_one(".terminal-overview-page")
        self.assertFalse(summary.select(".research-module"))

    def test_overview_does_not_mix_policy_lanes_or_report_dates(self):
        overview_node = self.dom.find(id="portfolio-overview")
        overview = str(overview_node)
        for field in (
            "performanceAttribution?.nav_as_of",
            "performanceAttribution.generated_at",
            "performancePnlWindow?.start", "performancePnlWindow?.end",
            "performanceAttribution?.active_risk_attribution?.illustrative?.full?.status",
            "performanceAttribution?.active_risk_attribution?.approved?.full?.status",
            "performanceAttribution?.decision_attribution?.nav_bridge?.status",
            "performanceAttribution?.decision_attribution?.cash_flow?.status",
            "performanceAttribution?.decision_attribution?.trading?.status",
            "policyDisplayStatus(performanceAttribution?.benchmark_governance)",
            "policyDisplayStatus(performanceAttribution?.portfolio_policy_monitoring)",
            'v-model="performanceAttributionPeriod"',
        ):
            self.assertIn(field, overview)
        self.assertIsNotNone(overview_node.find("div", attrs={"v-if": "performanceAttribution.benchmark_governance && !performanceAttribution.benchmark_governance.active_policy"}))
        self.assertIsNotNone(overview_node.find("div", attrs={"v-if": "performanceAttribution.portfolio_policy_monitoring && !performanceAttribution.portfolio_policy_monitoring.active_policy"}))
        self.assertIn("尚無有效私人報告", overview)
        self.assertIn("研究基準結果不代表正式超額報酬", overview)
        self.assertIn("非精確 TWR", overview)
        for link in overview_node.select("a[href^='#research-']"):
            self.assertEqual(link["@click.prevent"], f"goToTab('{VIEWS[link['href'][1:]]}')")
        hero = self.dom.select_one(".terminal-hero")
        self.assertIn("totalPortfolioNav", str(hero))
        self.assertIn("非歷史 NAV 快照", hero.get_text())
        self.assertIsNone(hero.select_one("#portfolio-overview"))

    def test_perf_workspace_v466(self):
        node = self.dom.find(id="research-performance")
        overview = node.find("div", class_="perf-overview")
        self.assertIsNotNone(overview)
        self.assertEqual(overview.find("span", class_="ws-version").string, "UI v4.6.6")
        self.assertEqual(len(overview.find("div", class_="perf-kpis").find_all("div", class_="ws-card")), 4)
        self.assertEqual(overview.find("select", id="perf-pnl-period")["v-model"], "performanceAttributionPeriod")
        self.assertEqual(overview.find("select", id="perf-factor-period")["v-model"], "performanceFactorPeriod")
        self.assertIsNotNone(overview.find("tr", attrs={"v-for": "(seg,i) in r.segments"}))
        self.assertIsNotNone(overview.find("tr", attrs={"v-for": "(r,i) in perfVisibleRows"}))
        self.assertIsNotNone(node.find(id="perf-brinson"))
        self.assertIsNotNone(node.find(id="perf-captured"))
        self.assertIsNotNone(self.dom.find("link", href="assets/css/99-perf-workspace.css?v=perf-v466-ui467-active1"))
        import shutil
        import subprocess
        nodejs = shutil.which("node")
        if not nodejs:
            self.skipTest("Node required for PERF helper tests")
        bundle = (ROOT / "assets/js/app.bundle.js").read_text(encoding="utf-8")
        helper = bundle[bundle.index("function perfScale("):bundle.index("const perfTickerFilter=ref(")]
        helper += bundle[bundle.index("function terminalAxis("):bundle.index("function performanceAmount(")]
        script = helper + r"""
const a=require('node:assert/strict');
a.equal(perfScale([null,-3,2]),3);
a.equal(perfScale([]),.001);
const domains=perfComparisonScale([{portfolio_return_pct:-2,benchmark_return_pct:1,active_return_pp:-3}]);
a.equal(domains.returns,2);
a.equal(domains.active,3);
a.deepEqual(domains.ticks.map(t=>t.position),[0,50,100]);
a.equal(perfComparisonScale([{active_return_pp:null}]).active,null);
a.equal(perfComparisonScale([{active_return_pp:0}]).active,.001);
a.deepEqual(perfBar(-3,3),{left:'0%',width:'50%'});
a.deepEqual(perfBar(0,3),{left:'50%',width:'0%'});
a.equal(perfBar(null,3),null);
a.equal(perfFixed(-.00001,2,'%'),'0.00%');
a.equal(perfFixed(null,3),'—');
const rows=[{ticker:'B',pnl_twd:null},{ticker:'A',pnl_twd:2},{ticker:'C',pnl_twd:-10}];
a.equal(perfFilterRows(rows,'','pnl')[0].ticker,'C');
a.equal(perfFilterRows(rows,'a','ticker').length,1);
a.equal(rows[0].ticker,'B');
a.deepEqual(perfFilterRows(null,'','pnl'),[]);
"""
        subprocess.run([nodejs,"-e",script],check=True,capture_output=True,text=True)

    def test_terminal_ui_consistency_v467(self):
        self.assertIsNotNone(self.dom.find("link", href="assets/css/94-ui-consistency.css?v=ui469"))
        self.assertEqual(self.dom.find("span", class_="terminal-ui-version").string, "UI 5.0.0")
        for name in ("perf", "aloc", "attr", "audt"):
            local_css = (ROOT / f"assets/css/99-{name}-workspace.css").read_text(encoding="utf-8")
            self.assertNotIn(".ws-overview {display:grid;gap:10px", local_css)
        css = (ROOT / "assets/css/94-ui-consistency.css").read_text(encoding="utf-8")
        self.assertIn(".ws-overview {display:grid;gap:10px", css)
        self.assertIn(".ws-snapshot.audt-legacy summary", css)
        for ident in ("research-performance", "research-allocation", "research-decision", "research-quality"):
            node = self.dom.find(id=ident)
            self.assertIsNotNone(node.find("div", class_="ui-axis"))
            self.assertIsNotNone(node.find("time"))
        attr = self.dom.find(id="research-decision")
        self.assertIsNotNone(attr.find(id="attr-period").find_parent("div", class_="attr-period-top"))
        audit = self.dom.find(id="research-quality")
        self.assertIsNotNone(audit.find("span", class_="audt-threshold"))
        import shutil
        import subprocess
        nodejs = shutil.which("node")
        if not nodejs:
            self.skipTest("Node required for display helpers")
        bundle = (ROOT / "assets/js/app.bundle.js").read_text(encoding="utf-8")
        helper = bundle[bundle.index("function terminalStatusLabel("):bundle.index("function riskTaipeiTime(")]
        script = helper + r"""
const a=require('node:assert/strict');
a.equal(terminalStatusLabel('UNKNOWN'),'UNKNOWN');
a.ok(terminalStatusLabel('RESEARCH_ONLY').includes('RESEARCH_ONLY'));
a.equal(performancePct(-0.0001),'0.00%');
a.equal(performancePct(null),'—');
a.equal(riskUnsignedPct(-.88),'-0.88%');
a.equal(riskUnsignedPct(-0.0001),'0.00%');
a.equal(performanceAmount(-.001),'0');
a.equal(performanceAmount(null),'—');
const ticks=terminalAxis(-10,10,' pp');
a.equal(ticks[0].position,0);
a.equal(ticks.at(-1).position,100);
a.ok(ticks.some(t=>t.position===50&&t.label==='0 pp'));
a.deepEqual(terminalAxis(1,1),[]);
a.deepEqual(terminalAxis(null,1),[]);
"""
        subprocess.run([nodejs,"-e",script],check=True,capture_output=True,text=True)

    def test_chart_and_tool_access_preserved(self):
        chart_views = {
            "historyChart": "performance", "rollingExcessChart": "performance",
            "twrDetrendChart": "performance", "allocationChart": "monitor",
            "fireChart": "monitor", "corrChart": "monitor", "smlChart": "advanced",
            "cmlChart": "advanced", "rollingChart": "analytics",
        }
        self.assertEqual({c["id"] for c in self.dom.select("canvas[id]")}, set(chart_views) | {"mcChart"})
        for cid, tab in chart_views.items():
            nodes = self.dom.find_all(id=cid)
            self.assertEqual(len(nodes), 1)
            self.assertIsNotNone(nodes[0].find_parent("section", attrs={"v-show": f"currentTab === '{tab}'"}), cid)
        mc = self.dom.find_all(id="mcChart")
        self.assertEqual(len(mc), 1)
        self.assertIsNotNone(mc[0].find_parent("div", attrs={"v-if": "showMCModal"}))
        header = self.dom.find("header")
        for action in ("fetchPrices", "handleLogout"):
            self.assertIsNotNone(header.find("button", attrs={"@click": action}))
        self.assertIsNotNone(header.find("input", attrs={"@change": "importData"}))
        settings = header.select_one("section.terminal-settings-strip")
        self.assertIsNotNone(settings)
        self.assertIsNone(settings.find_parent("details"))
        self.assertFalse(settings.has_attr("hidden"))
        for field_id, key, value_expr, input_type in (
            ("terminal-fx", "exchangeRate", "effectiveExchangeRate", "number"),
            ("terminal-buffer", "liquidityBufferRatio", "liquidityBufferRatio", "number"),
            ("terminal-sheet", "sheetUrl", "sheetUrl", "url"),
        ):
            inputs = header.find_all("input", id=field_id)
            self.assertEqual(len(inputs), 1, field_id)
            field = settings.find("input", id=field_id)
            self.assertIsNotNone(field, field_id)
            self.assertEqual(field[":value"], value_expr)
            self.assertEqual(field["@change"], f"commitTerminalSetting('{key}', $event.target)")
            self.assertEqual(field["type"], input_type)
            self.assertIsNotNone(settings.find("label", attrs={"for": field_id}))
            self.assertFalse(field.has_attr("disabled"))
        self.assertEqual(settings.find("input", id="terminal-buffer")["min"], "0")
        self.assertEqual(settings.find("input", id="terminal-buffer")["max"], "80")
        self.assertEqual(settings.find("input", id="terminal-buffer")["step"], "1")
        for action in ("exportAiPortfolioJson", "exportPortfolioPdf", "exportHoldingsCsv", "exportAll", "exportAuditGovernanceJson"):
            self.assertTrue(any(action in b.get("@click", "") for b in header.find_all("button")))

    def test_audit_export_keeps_evidence_and_omits_unrelated_data(self):
        import shutil
        import subprocess

        node = shutil.which("node")
        if not node:
            self.skipTest("Node required for audit export")
        menu = self.dom.select_one(".portfolio-export-menu")
        item = next(button for button in menu.find_all("button")
                    if button.get("@click", "").startswith("exportAuditGovernanceJson()"))
        self.assertEqual(item.strong.get_text(strip=True), "稽核與治理 JSON")
        bundle = (ROOT / "assets/js/app.bundle.js").read_text(encoding="utf-8")
        export = bundle[bundle.index("function exportAuditGovernanceJson("):bundle.index("function portfolioExportRows(")]
        subprocess.run([node, "-e", export + """
            const assert = require('node:assert/strict');
            const performanceAttribution = { value: null };
            let warning = '';
            let download;
            const alert = text => { warning = text; };
            const portfolioExportDownload = (name, data) => { download = {name, data: JSON.parse(data)}; };
            exportAuditGovernanceJson();
            assert.match(warning, /目前沒有可匯出/);
            assert.equal(download, undefined);

            const cases = [{priority: 'P0', evidence: {residual_twd: 0, rows: ['first', 'last']}}];
            const verified_checks = [{scope: 'CAPTURE_PAIR', evidence: {status: 'OK'}}];
            performanceAttribution.value = {
                nav_as_of: '2026-12-05', generated_at: '2026-12-08T12:00:00Z',
                actual_portfolio_audit: {remediation: {cases, verified_checks}},
                ledger_data: ['raw ledger'], settings: {sheetUrl: 'private settings'},
                historical_brinson: {coverage_pct: 0, periods: ['extra rows']},
                production_diagnostics: {quality_regression: {common_intervals: 0}, monte_carlo: ['extra detail']},
            };
            exportAuditGovernanceJson();
            assert.equal(download.name, 'portfolio-audt-2026-12-05.json');
            assert.equal(download.data.generated_at, performanceAttribution.value.generated_at);
            assert.deepEqual(download.data.actual_portfolio_audit.remediation, {cases, verified_checks});
            assert.equal(download.data.historical_brinson.coverage_pct, 0);
            assert.equal(download.data.production_diagnostics.quality_regression.common_intervals, 0);
            assert.equal(download.data.point_in_time, null);
            assert.doesNotMatch(JSON.stringify(download.data), /raw ledger|private settings|extra rows|extra detail/);
        """], check=True, capture_output=True, text=True)

    def test_nav_change_polish_v479(self):
        summary = self.dom.select_one(".terminal-overview-page")
        hero = summary.select_one(".terminal-hero")
        nav = summary.select_one(".nav-change-overview")
        # UI 1.1.0 deliberately prioritizes historical results before NAV change.
        shortcuts = summary.select_one(".terminal-shortcuts")
        history = summary.find(id="portfolio-overview")
        self.assertIsNotNone(shortcuts)
        self.assertIsNotNone(history)
        self.assertEqual(nav.get("id"), "port-nav-change")
        self.assertIs(hero.find_next_sibling(), shortcuts)
        self.assertIs(shortcuts.find_next_sibling(), history)
        self.assertIs(history.find_next_sibling(), nav)
        for element in (hero, shortcuts, history, nav):
            self.assertIs(element.parent, summary)
        self.assertIn(".terminal-overview-page>.terminal-hero {order:1}", self.css)
        self.assertIn(".terminal-overview-page>.terminal-shortcuts {order:2}", self.css)
        self.assertIn(".terminal-overview-page>.management-overview {order:3}", self.css)
        self.assertIn(".terminal-overview-page>.nav-change-overview {order:4}", self.css)
        for target in (history, nav):
            self.assertEqual(target.get("tabindex"), "-1")
            self.assertEqual(len(self.dom.find_all(id=target["id"])), 1)
            button = next(
                (b for b in summary.select(".terminal-page-heading button") if "getElementById('" + target["id"] + "')" in b.get("@click", "")), None)
            self.assertIsNotNone(button)
            self.assertIn(".focus({preventScroll:true})", button["@click"])
            self.assertIn(".scrollIntoView({block:'start'})", button["@click"])
        self.assertIn(".nav-change-overview-grid>.ws-card {box-sizing:border-box", self.css)
        self.assertIn("navResidualMoney(navLiveWindow.components_twd?.unexplained_twd)", str(nav))
        self.assertEqual(len(nav.select(".nav-change-overview-grid article")), 2)
        panel = self.dom.find(id="perf-nav-change")
        # Vue template contents are source markup, not the rendered DOM.
        # Inspect the source fragment directly; browser acceptance checks actual layout.
        fragment = self.html.split('<section id="perf-nav-change"', 1)[1].split('<div class="ws-overview perf-overview"', 1)[0]
        nav_dom = BeautifulSoup(fragment[fragment.index(">")+1:], "html.parser")
        grid = nav_dom.find("div", class_="nav-change-kpis")
        self.assertIsNotNone(grid)
        self.assertEqual(len(grid.find_all("div", class_="ws-card", recursive=False)), 4)
        self.assertIsNotNone(nav_dom.find("div", class_="nav-change-mobile"))
        self.assertIsNotNone(nav_dom.find("div", class_="nav-change-desktop"))
        self.assertIsNotNone(nav_dom.find(id="nav-change-security"))
        legacy = self.dom.find(id="perf-security-summary")
        self.assertEqual(legacy.name, "details")
        self.assertFalse(legacy.has_attr("open"))
        self.assertIn("期間無帳載現金流", fragment)
        self.assertIn("navOrderedComponents", fragment)
        self.assertIn(".nav-change-up {color:#f87171!important}", self.css)
        self.assertIn(".nav-change-down {color:#4ade80!important}", self.css)
        self.assertIn("@container (max-width:720px)", self.css)

    def test_responsive_styles_and_accessibility(self):
        # Cache-busting version tracks the current dashboard release.
        links = self.dom.find_all("link", href=lambda h: bool(h and h.split("?", 1)[0] == "assets/css/96-terminal-redesign.css"))
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["href"], "assets/css/96-terminal-redesign.css?v=ui-responsive-v120-ci1-weights1")
        self.assertIn("stylesheet", links[0].get("rel", []))
        for token in (".terminal-sidebar", ".terminal-mobile-nav", ".terminal-hero",
                      "grid-template-columns:var(--workbench-sidebar) minmax(0,1fr)",
                      "@media(max-width:1023px)", ":focus-visible"):
            self.assertIn(token, self.css)
        self.assertNotIn("user-scalable=no", self.dom.find("meta", attrs={"name":"viewport"})["content"])
        self.assertIsNotNone(self.dom.find("label", attrs={"for":"terminal-mobile-view"}))

    def test_visual_system_v130(self):
        links = self.dom.find_all("link", rel="stylesheet")
        self.assertEqual(links[-3]["href"], "assets/css/100-ui-visual-system.css?v=ui-v130")
        style = (ROOT / "assets/css/100-ui-visual-system.css").read_text(encoding="utf-8")
        for token in ("--visual-muted:#b9c8da", "--visual-border:#334155",
                      ".terminal-nav-button.is-current", ".port-chart-gridline",
                      "prefers-reduced-motion:reduce", "font-variant-numeric:tabular-nums"):
            self.assertIn(token, style)
        self.assertNotIn("display:none", style)
        self.assertNotIn("overflow:hidden", style)
        bundle = (ROOT / "assets/js/app.bundle.js").read_text(encoding="utf-8")
        self.assertIn("Chart.defaults.color = '#b9c8da'", bundle)
        self.assertIn("Chart.defaults.font.size = 12", bundle)
        self.assertIn("perf-control-v100-ci1-ui-v130", self.html)

    def test_workspace_refinement_v140(self):
        links = self.dom.find_all("link", rel="stylesheet")
        self.assertEqual(links[-2]["href"], "assets/css/101-ui-workspace-refinement.css?v=ui-v140")
        style = (ROOT / "assets/css/101-ui-workspace-refinement.css").read_text(encoding="utf-8")
        for token in (".port-chart h4", ".nav-change-gridline", ".nav-change-mobile-axis",
                      ".risk-chart-note", ".mc-chart-axis", ".aloc-code", ".attr-code",
                      ".audt-closeout-note", ".agent-kpi>span", ".ui-axis span"):
            self.assertIn(token, style)
        for forbidden in ("display:none", "overflow:hidden", "stroke-width:", "grid-template-columns:",
                          ".nav-change-fill-", ".risk-chart-negative", ".port-chart-line",
                          ".mc-var-swatch", ".mc-es-swatch", ".aloc-outside", ".agent-delta-up"):
            self.assertNotIn(forbidden, style)

    def test_research_os_shell_v482_stylesheet_order(self):
        links = [link["href"] for link in self.dom.find_all("link", rel="stylesheet")]
        expected = [
            "assets/css/100-ui-visual-system.css?v=ui-v130",
            "assets/css/101-ui-workspace-refinement.css?v=ui-v140",
            "assets/css/102-research-os-shell.css?v=ui-v500",
        ]
        self.assertEqual(links[-3:], expected)
        for href in expected:
            self.assertEqual(links.count(href), 1)
        style = (ROOT / "assets/css/102-research-os-shell.css").read_text(encoding="utf-8")
        self.assertIn(".terminal-main.ros-active", style)
        self.assertIn(".terminal-sidebar.ros-active", style)
        self.assertNotIn(".ros-mode-toggle", style)
        self.assertNotIn("Chart.defaults", style)
        # Existing UI versions and financial/authorization controls remain covered
        # by the original tests; only the intentional style-layer order changed.

    def test_responsive_keyboard_and_holdings_v120(self):
        main = self.dom.find(id="terminal-main")
        self.assertEqual(main["tabindex"], "-1")
        skip = self.dom.find(id="terminal-skip-main")
        self.assertEqual(skip["href"], "#terminal-main")
        self.assertIn(".focus({preventScroll:true})", skip["@click.prevent"])
        body = self.dom.find(id="holdingsBodyScroll")
        head = self.dom.find(id="holdingsHeaderScroll")
        self.assertEqual(body["tabindex"], "0")
        self.assertEqual(body["role"], "region")
        self.assertEqual(body["@scroll"], "syncHoldingsHeaderScroll")
        self.assertEqual([x["style"] for x in body.find_all("col")], [x["style"] for x in head.find_all("col")])
        self.assertEqual(len(head.find_all("th", scope="col")), 23)
        empty = body.find(id="holdings-empty-desktop")
        self.assertEqual(empty["v-if"], "holdingsVisibleStats.visible===0")
        self.assertEqual(empty.find("td")["colspan"], "23")
        self.assertIn("!cloudHydrated", str(empty))
        self.assertEqual(self.dom.find(id="holdings-empty-mobile")["v-if"], "holdingsVisibleStats.visible===0")
        self.assertEqual(self.dom.find(id="ledger-table-scroll")["tabindex"], "0")
        grid = self.dom.select_one(".ledger-responsive-grid")
        self.assertEqual([x.get("id") for x in grid.find_all("div", recursive=False)], ["ledger-wizard", "ledger-sop", "ledger-records"])
        for token in ("table-layout:fixed;width:2954px", ".holdings-fake-header-anchor {position:sticky", "@media(min-width:1600px)", "@media(min-width:1800px)", ".terminal-skip-link:focus"):
            self.assertIn(token, self.css)

    def test_bloomberg_terminal_theme(self):
        shell = self.dom.find(id="app")
        self.assertIn("terminal-bbg", shell["class"])
        codes = [n.get_text(strip=True) for n in shell.select(".terminal-function-code")]
        self.assertEqual(codes, ["PORT", "HOLD", "MON", "LEDG", "PERF", "ATTR",
                                 "RISK", "RCTL", "MKT", "ECON", "OPT", "AGENT", "ALOC", "AUDT"])
        self.assertIn("--workbench-accent:#d9ad57", self.css)
        self.assertIn("--terminal-bg-0:#070b13", self.css)
        self.assertIn("--terminal-bg-1:#0f1829", self.css)
        self.assertIn("--terminal-border:#293548", self.css)
        self.assertIn("color:#39b6e4!important", self.css)
        self.assertIn(".terminal-hero-stat>strong.text-red-400", self.css)
        self.assertIn(".terminal-hero-stat>strong.text-green-400", self.css)
        # Verify the final dashboard layer, not the superseded compact rules.
        readable = self.css.split("/* Readable institutional dashboard:", 1)[1]
        for token in (
            "--dashboard-gap:14px", "--dashboard-radius:12px",
            "--dashboard-kpi-size:24px", "font-size:32px!important",
            "gap:var(--dashboard-gap)", "max-width:none",
            "border-radius:var(--dashboard-radius)!important",
            "min-height:40px", "flex:0 1 360px",
            "@media(max-width:640px)", "@media(max-width:380px)",
        ):
            self.assertIn(token, readable)
        self.assertIn(".terminal-hero-primary strong", readable)
        self.assertIn(".management-metrics .research-metric>strong", readable)
        self.assertIn(".terminal-settings-strip input", readable)
        self.assertIn("assets/js/app.bundle.js?v=terminal-econometrics-v123", self.html)
        source = (ROOT / "assets/js/src/app.bundle.source.js").read_text(encoding="utf-8")
        bundle = (ROOT / "assets/js/app.bundle.js").read_text(encoding="utf-8")
        self.assertEqual(source, bundle)
        self.assertIn("get_econometrics_detail_v132", bundle)
        self.assertIn("epoch !== econRequestEpoch", bundle)
        self.assertIn("performanceAttribution.value?.financial_econometrics?.report_id !== reportId", bundle)
        self.assertIn('@toggle="loadEconometricsDetail($event)"', self.html)
        self.assertIn('v-if="econDisplayReport?.panel"', self.html)
        self.assertIn('v-model.number="econDiagnosticLag"', self.html)
        self.assertIn('econForecastChart(r,m)', self.html)
        self.assertIn("Chart.defaults.borderColor = '#334155'", bundle)
        self.assertIn("borderColor: '#ffab40'", bundle)

    def test_dashboard_width_containment_without_clipping(self):
        containment = self.css.split("/* Dashboard width containment:", 1)[1]
        self.assertIn("box-sizing:border-box;min-width:0;max-width:100%", containment)
        self.assertIn("#app.terminal-bbg>.terminal-main {width:auto;justify-self:stretch}", containment)
        self.assertIn("#app.terminal-bbg .terminal-content {width:100%;max-width:100%}", containment)
        self.assertIn("grid-template-columns:minmax(0,1fr)", containment)
        self.assertIn("overflow-wrap:anywhere", containment)
        self.assertNotIn("overflow-x:hidden", containment)
        self.assertNotIn("overflow-x:clip", containment)

    def test_ui_polish_v469(self):
        # Locate the same Vue-rendered row as the existing ALOC test.
        overview = self.dom.find(id="research-allocation").find("div", class_="ws-overview")
        row = overview.find("tr", attrs={"v-for": "r in (p.rows || [])"})
        self.assertIsNotNone(row, "allocation comparison row")
        alloc = row.find_parent("table")
        self.assertIsNotNone(alloc, "allocation comparison table")
        headers = alloc.find("thead").find_all("th")
        for index, scale in ((1, "d.lo,d.hi"), (2, "d.lo,d.hi"), (3, "d.riskLo,d.riskHi"), (5, "d.lo,d.hi")):
            axis = headers[index].find("div", class_="ui-axis")
            self.assertIsNotNone(axis)
            self.assertIn("terminalAxis(" + scale, axis.find("span")["v-for"])
        self.assertIn("d.riskHi-d.riskLo", row.find("i", class_="ws-green")[":style"])
        self.assertIn("d.hi-d.lo", row.find("i", class_="aloc-actual")[":style"])
        for ident in ("research-quality", "research-allocation"):
            self.assertIsNotNone(self.dom.find(id=ident).find("small", class_="ui-status-code"))
        css = (ROOT / "assets/css/94-ui-consistency.css").read_text(encoding="utf-8")
        self.assertIn(".attr-bridge-lanes .attr-lane-empty {display:flex;flex-direction:row", css)
        self.assertIn(".audt-month {display:grid;grid-template-columns:104px minmax(0,1fr)", css)

    def test_aloc_workspace_v463(self):
        node = self.dom.find(id="research-allocation")
        overview = node.find("div", class_="ws-overview")
        self.assertIsNotNone(overview)
        self.assertEqual(overview.find("span", class_="ws-version").string, "UI v4.6.3a")
        self.assertEqual(len(overview.find_all("div", class_="ws-card")), 4)
        row = overview.find("tr", attrs={"v-for": "r in (p.rows || [])"})
        self.assertIsNotNone(row)
        self.assertIn("p.active_policy ? riskUnsignedPct(r.target_pct)", str(row))
        self.assertIn("riskUnsignedPct(r.risk_share_pct)", str(row))
        bullet = row.find("div", class_="aloc-bullet")
        self.assertIsNotNone(bullet)
        self.assertIn("r.min_pct<=r.target_pct", bullet["v-if"])
        self.assertEqual(bullet.find_parent("template")["v-if"], "p.active_policy")
        self.assertIsNotNone(bullet.find("i", class_="aloc-target"))
        self.assertIsNotNone(bullet.find("i", class_="aloc-actual"))
        self.assertIn("r.risk_minus_capital_pp", str(overview))
        self.assertIsNotNone(node.find(id="aloc-policy-monitor"))
        self.assertIsNotNone(node.find(id="aloc-oos"))
        self.assertIsNotNone(self.dom.find("link", href="assets/css/99-aloc-workspace.css?v=aloc-v463a-ui467"))
        self.assertIsNotNone(node.find("p", class_="ws-editor-guide"))

    def test_policy_console_is_independent_of_report(self):
        console = self.dom.find(id="policy-console-v47")
        self.assertIsNotNone(console)
        self.assertEqual(console.find_parent("section")["id"], "research-allocation")
        self.assertIsNone(console.get("v-if"))
        for click in ("policyLoad", "policyNewDraft('benchmark')", "policyNewDraft('allocation')", "policyPrepare", "policyApprove"):
            self.assertIsNotNone(console.find("button", attrs={"@click":click}))
        self.assertIsNotNone(console.find("input", attrs={"v-model":"policyConfirmed"}))
        self.assertIn("!policyConfirmed", console.find("button", attrs={"@click":"policyApprove"})[":disabled"])
        self.assertIn(".policy-edit-row", self.css)

    def test_attr_workspace_v464(self):
        node = self.dom.find(id="research-decision")
        overview = node.find("div", class_="ws-overview")
        self.assertIsNotNone(overview)
        self.assertEqual(overview.find("span", class_="ws-version").string, "UI v4.6.4a")
        self.assertEqual(overview.find("select", id="attr-period")[":value"], "attrEffectivePeriod")
        self.assertIsNotNone(overview.find("div", attrs={"aria-label": "外部資金流比較圖"}))
        self.assertEqual(len(overview.find("div", class_="attr-kpis").find_all("div", class_="ws-card")), 4)
        flow = overview.find("div", attrs={"aria-label": "外部資金流比較圖"})
        self.assertIn("-Math.abs(attrCash.gross_withdrawals_twd)", flow.find("tr", attrs={"v-for": True})["v-for"])
        self.assertIsNotNone(overview.find("small", class_="attr-outcome-pct"))
        distribution = overview.find("div", class_="ws-outcome-bar")
        self.assertIsNotNone(distribution)
        self.assertIn("r.all.positive+r.all.negative+r.all.flat===r.all.valid", distribution["v-if"])
        self.assertEqual(distribution.find("i")[":style"], "{width:(100*r.all[m.k]/r.all.valid)+'%'}")
        self.assertEqual(overview.find("input", id="attr-ticker")["v-model"], "attrTickerFilter")
        self.assertEqual(overview.find("select", id="attr-sort")["v-model"], "attrSort")
        self.assertIsNotNone(overview.find("tr", attrs={"v-for": "(r,i) in attrVisibleEvents"}))
        self.assertIsNotNone(node.find(id="attr-nav-bridge"))
        self.assertIsNotNone(node.find(id="attr-trading"))
        self.assertIsNotNone(self.dom.find("link", href="assets/css/99-attr-workspace.css?v=attr-v464a-ui467"))
        import shutil
        import subprocess
        nodejs = shutil.which("node")
        if not nodejs:
            self.skipTest("Node required for filter test")
        bundle = (ROOT / "assets/js/app.bundle.js").read_text(encoding="utf-8")
        helper = bundle[bundle.index("function attrFilterEvents("):bundle.index("const attrPeriodOptions=computed(")]
        script = helper + r"""
const a=require('node:assert/strict');
const events=[{ticker:'AAA',side:'BUY',status:'OK',date:'2026-01-02',execution_vs_close_twd:-20},{ticker:'BBB',side:'SELL',status:'REVIEW',date:'2026-01-03',execution_vs_close_twd:5},{ticker:'AAA',side:'SELL',status:'OK',date:'2026-01-04',execution_vs_close_twd:null}];
a.equal(attrFilterEvents(events,'aaa','ALL','ALL','date')[0].date,'2026-01-04');
a.equal(attrFilterEvents(events,'','BUY','OK','execution').length,1);
a.equal(attrFilterEvents(events,'','ALL','ALL','execution')[0].execution_vs_close_twd,-20);
a.equal(attrFilterEvents(events,'','ALL','ALL','execution')[2].execution_vs_close_twd,null);
a.equal(events[0].date,'2026-01-02');
a.deepEqual(attrFilterEvents(null,'','ALL','ALL','date'),[]);
"""
        subprocess.run([nodejs,"-e",script],check=True,capture_output=True,text=True)

    def test_production_diagnostics_and_date_guard(self):
        for key,section in (("nav-gap-v48","research-decision"),("fund-execution-v48","research-decision"),("fund-execution-gate-v485","research-decision"),("relative-trading-v48","research-decision"),("trade-outcomes-v487","research-decision"),("nav-cohorts-v488","research-quality"),("financial-econometrics-v11","research-econometrics"),("quality-regression-v48","research-quality")):
            self.assertEqual(self.dom.find(id=key).find_parent("section")["id"],section)
        self.assertEqual(self.dom.find("input",attrs={"v-model":"policyDraft.effective"})[":min"],"policyMinDate")
        self.assertIn("policyDisplayStatus", str(self.dom.find(id="portfolio-overview")))

    def test_audt_workspace_v465(self):
        node = self.dom.find(id="research-quality")
        overview = node.find("div", class_="ws-overview")
        self.assertIsNotNone(overview)
        self.assertEqual(overview.find("span", class_="ws-version").string, "UI v4.9.18b")
        for key in ("audt-closeout", "audt-aligned", "audt-strict", "audt-cash", "audt-fingerprint"):
            self.assertIsNotNone(overview.find(id=key))
        # Inspect the unrendered Vue template using the same tag traversal as
        # the surrounding static assertions; CSS selection is browser-tested.
        closeout = overview.find(id="audt-closeout")
        compact = closeout.find("div", class_="audt-compact-kpis")
        self.assertIsNotNone(compact, "Six-KPI container missing from AUDT closeout template")
        self.assertEqual(len(compact.find_all("div", class_="ws-card", recursive=False)), 6)
        self.assertTrue(overview.find(id="audt-aligned").has_attr("open"))
        for key in ("audt-strict", "audt-cash", "audt-fingerprint"):
            self.assertFalse(overview.find(id=key).has_attr("open"))
        self.assertIsNotNone(overview.find(id="audt-legacy-detail"))
        self.assertIsNotNone(overview.find("div", class_="ws-snapshot-grid"))
        self.assertIsNotNone(overview.find("progress", attrs={":value": "m.n", ":max": "m.d"}))
        self.assertIsNotNone(overview.find("tr", attrs={"v-for": "g in audtFindingGroups"}))
        self.assertEqual(overview.find("select", id="audt-snapshot-filter")["v-model"], "audtSnapshotFilter")
        self.assertEqual(overview.find("select", id="audt-priority-filter")["v-model"], "audtPriorityFilter")
        self.assertIsNotNone(overview.find("div", class_="audt-severity"))
        self.assertIn("audtCountDelta(", str(overview))
        import shutil
        import subprocess
        nodejs = shutil.which("node")
        if not nodejs:
            self.skipTest("Node required for audit grouping")
        bundle = (ROOT / "assets/js/app.bundle.js").read_text(encoding="utf-8")
        helper = bundle[bundle.index("function audtGroupSnapshots("):bundle.index("const audtSnapshotFilter=ref(")]
        script = helper + r"""
const a=require('node:assert/strict');
const rows=[{date:'2026-12-05',status:'CAPTURED'},{date:'2026-11-26',status:'INVALID'},{date:'2026-11-21',status:'LEGACY'}];
a.deepEqual(audtGroupSnapshots(rows).map(g=>[g.month,g.items.length]),[['2026-12',1],['2026-11',2]]);
a.equal(audtGroupSnapshots(rows,'INVALID')[0].items[0].row.date,'2026-11-26');
a.equal(rows[0].date,'2026-12-05');
a.deepEqual(audtGroupSnapshots(null),[]);
const findings=[{priority:'P0',code:'X',next_version:'v1',evidence:{id:1}},{priority:'P1',code:'X',next_version:'v1'},{priority:'P0',code:'X',next_version:'v1',evidence:{id:2}}];
const groups=audtGroupFindings(findings);
a.equal(groups.length,2);a.equal(groups[0].items.length,2);a.equal(groups[0].items[1].row.evidence.id,2);
a.equal(audtStatusTone('CAPTURED'),'audt-captured');a.equal(audtStatusTone('INVALID'),'audt-invalid');
a.equal(audtReasonLabel('UNKNOWN_CODE'),'UNKNOWN_CODE');
const reg={status:'MATCHED_INPUT_SCOPE_COMPARISON',previous:{n:2},current:{n:3}};
a.equal(audtCountDelta(reg,'n'),'+1');
a.equal(audtCountDelta({...reg,status:'DIFFERENT_SCOPE'},'n'),'—');
a.equal(audtCountDelta({...reg,current:{n:null}},'n'),'—');
"""
        subprocess.run([nodejs,"-e",script],check=True,capture_output=True,text=True)
        self.assertIsNotNone(node.find(id="audt-gate"))
        self.assertIsNotNone(node.find(id="audt-snapshots"))
        self.assertIsNotNone(self.dom.find("link", href="assets/css/99-audt-workspace.css?v=audt-ui4918-compact"))

    def test_risk_workspace_summary_and_research_navigation(self):
        risk = self.dom.find(id="research-risk")
        ids = [n.get("id") for n in risk.find_all("details", recursive=False)]
        self.assertEqual(ids, ["risk-contribution", "risk-active", "risk-stress", "risk-fx"])
        overview = risk.select_one(".risk-overview")
        self.assertIsNotNone(overview)
        self.assertEqual(len(overview.find_all("div", class_="risk-kpi")), 4)
        self.assertIn("risk_windows?.['52']", str(overview))
        self.assertIn("['approved','illustrative']", str(overview))
        self.assertIn("active_risk_attribution?.[name]?.full", str(overview))
        self.assertIn("不自動替換窗口", overview.get_text())
        for link in overview.select(".risk-shortcuts a"):
            target = link["href"][1:]
            if target == "research-econometrics":
                self.assertEqual(link["@click.prevent"], "goToTab('econometrics')")
            else:
                self.assertEqual(len(risk.find_all(id=target)), 1)
                self.assertIn("open=true", link["@click.prevent"])
        self.assertIsNone(risk.find(id="financial-econometrics-v11"))
        econ_section = self.dom.find(id="research-econometrics")
        econ = econ_section.find(id="financial-econometrics-v11")
        self.assertEqual(len(self.dom.find_all(id="financial-econometrics-v11")), 1)
        self.assertEqual(econ_section.find("button", class_="management-back")["@click"], "goToTab('summary')")
        self.assertIn("RESEARCH_ONLY", str(econ_section))
        self.assertFalse(econ.has_attr("open"))
        self.assertEqual(econ["@toggle"], "loadEconometricsDetail($event)")
        groups = econ.find_all("details", class_="risk-research-group")
        self.assertEqual([g["id"] for g in groups], [
            "risk-econ-forward", "risk-econ-data", "risk-econ-diagnostics",
            "risk-econ-volatility", "risk-econ-panel", "risk-econ-oos", "risk-econ-governance"])
        self.assertTrue(all(not g.has_attr("open") for g in groups))
        for module, parent in {
            "econ-prospective":"risk-econ-forward","econ-prospective-economic":"risk-econ-forward",
            "econ-lifecycle":"risk-econ-forward","econ-extended-history":"risk-econ-data",
            "econ-daily-nav":"risk-econ-data","econ-calendar-validation":"risk-econ-data",
            "econ-time-series-models":"risk-econ-diagnostics","econ-model-validation-dashboard":"risk-econ-diagnostics",
            "econ-rolling-cov":"risk-econ-volatility","econ-covariance-failures":"risk-econ-volatility",
            "econ-hybrid-cov":"risk-econ-volatility","econ-fama-macbeth":"risk-econ-panel",
            "econ-overlap-regression":"risk-econ-panel","econ-beta-revalidation":"risk-econ-oos",
            "econ-cost-sort":"risk-econ-oos",
        }.items():
            node = econ.find(id=module)
            self.assertIsNotNone(node, module)
            self.assertEqual(node.find_parent("details", class_="risk-research-group")["id"], parent)
        self.assertIn('v-model="econSelectedAsset"', str(econ))
        self.assertIn('v-model.number="econDiagnosticLag"', str(econ))
        self.assertIn("參考樣本晚於研究週", str(econ))
        self.assertIsNotNone(econ.find(id="econ-lifecycle").find("table", class_="risk-data-table"))
        self.assertIsNotNone(self.dom.find("link", href="assets/css/97-risk-workspace.css?v=risk-econ-workspace-4610-lab1-focus1-nav2-weekly1-mobile1-series1-academic1"))
        css = (ROOT / "assets/css/97-risk-workspace.css").read_text(encoding="utf-8")
        self.assertIn("@media(max-width:600px)", css)
        self.assertNotIn("overflow-x:hidden", css)

    def test_econ_version_record(self):
        record = self.dom.select_one("main footer details.ui-version-details")
        self.assertIsNotNone(record)
        self.assertFalse(record.has_attr("open"))
        self.assertEqual(record.summary.get_text(strip=True), "版本紀錄")
        for selector in (".terminal-version", ".terminal-ui-version"):
            self.assertIs(self.dom.select_one(selector), record.select_one(selector))
        self.assertNotIn("5.0.0", self.dom.select_one(".ros-workspace-name").get_text())
        econ = self.dom.find(id="research-econometrics")
        self.assertIn("nav_as_of", str(econ.select_one(".terminal-report-source")))
        for heading in econ.select("h3,h4,h5,summary"):
            self.assertNotRegex(heading.get_text(strip=True), r"(?:^|[ ·｜])(?:MC |ECON )?[12]\.\d+")
            self.assertNotRegex(heading.get_text(), r"{{ [\w.]+\.version }}")

    def test_estimator_workspace(self):
        lab = self.dom.find(id="financial-econometrics-v11").find("section", class_="econ-lab")
        self.assertIsNotNone(lab)
        self.assertEqual(lab.find("template")["v-if"], "labData && labView")
        self.assertEqual([node["v-model"] for node in lab.find_all("select")],
                         ["labIntercept", "labAsset", "labSquared", "labShock"])
        toggle = lab.find("button", class_="lab-options-toggle")
        self.assertEqual(toggle[":aria-expanded"], "labOptionsOpen")
        options = lab.find(id=toggle["aria-controls"])
        self.assertEqual(options.find_all("select"), lab.find_all("select"))
        self.assertIn("labOptionsOpen=false", lab.find("button", attrs={":aria-pressed":"labTab===i"})["@click"])
        finding = self.dom.find(class_="econ-finding")
        for text in ("labView.decision", "labData.var.stable", "Hansen J"):
            self.assertIn(text, str(finding))
        self.assertIn("本期尚無可用", str(lab))
        self.assertIn("Hansen J", str(lab))
        self.assertIn("Johansen", str(lab))

    def test_risk_polish_scope_and_chart(self):
        risk = self.dom.find(id="research-risk")
        overview = risk.find("div", class_="risk-overview")
        self.assertEqual(self.dom.find("span", class_="terminal-version").get_text(strip=True),
                         "Econometrics 1.6.10")
        for field in ("r?.annualized_vol_pct", "r?.tail?.var95_loss_pct",
                      "r?.tail?.es95_loss_pct", "r?.tracking_error_annual_pct"):
            self.assertIn("riskUnsignedPct("+field+")", str(overview))
        source = risk.select_one(".terminal-report-source")
        stamp = "performanceAttribution?.ops_metadata?.base_generated_at || performanceAttribution?.generated_at"
        self.assertIn("基礎資料生成", source.get_text())
        self.assertEqual(source.select_one("time")[":datetime"], stamp + " || null")
        self.assertIn("riskTaipeiTime("+stamp+")", str(source))
        chart = risk.find("div", class_="risk-contribution-chart")
        self.assertIsNotNone(chart)
        self.assertEqual(chart["v-for"], "chart in [riskContributionChart(r.rows)]")
        self.assertIn("performancePct(item.share)", str(chart))
        # Check the parsed Vue binding, not HTML serialization (which escapes "<").
        share_bar = chart.select_one(".risk-chart-fill.risk-share-color")
        self.assertIsNotNone(share_bar)
        self.assertEqual(share_bar[":class"], "{'risk-chart-negative':item.share<0}")
        self.assertEqual(share_bar[":style"], "item.shareBar")
        self.assertEqual(len(chart.find_all("span", class_="risk-chart-zero")), 2)
        self.assertIn("完整資產見下表", str(chart))
        css = (ROOT / "assets/css/97-risk-workspace.css").read_text(encoding="utf-8")
        self.assertIn(".risk-baselines {grid-template-columns:repeat(2,minmax(0,1fr))", css)
        self.assertIn("@media(max-width:760px)", css)
        self.assertIn(".risk-chart-negative", css)
        bundle = (ROOT / "assets/js/app.bundle.js").read_text(encoding="utf-8")
        self.assertIn("riskUnsignedPct, riskTaipeiTime, riskContributionChart,", bundle)
        self.assertIn("timeZone:'Asia/Taipei'", bundle)
        self.assertIn("Math.min(0,...vals)", bundle)
        self.assertIn("Math.max(0,...vals)", bundle)
        self.assertIn("function performancePct(x)", bundle)

    def test_port_executive_overview_v461(self):
        node = self.dom.find(id="portfolio-overview")
        self.assertIn("port-executive", node["class"])
        self.assertIn("PORT UI v4.6.2.1a", node.get_text())
        self.assertIsNotNone(node.select_one(".port-version-detail"))
        stamp = "performanceAttribution.ops_metadata?.base_generated_at || performanceAttribution.generated_at"
        self.assertEqual(node.select_one("time")[":datetime"], stamp)
        self.assertIn("riskTaipeiTime("+stamp+")", str(node))
        provenance = node.find(id="ops-report-provenance")
        self.assertIsNotNone(provenance)
        self.assertEqual(provenance["v-if"], "performanceAttribution?.ops_metadata")
        self.assertIn("riskTaipeiTime(performanceAttribution.ops_metadata.base_generated_at)", str(provenance))
        self.assertIn("riskTaipeiTime(performanceAttribution.ops_metadata.published_at)", str(provenance))
        self.assertIn("riskTaipeiTime(entry.generated_at)", str(provenance))
        self.assertIn("STALE_NOT_ACTIVE", str(provenance))
        self.assertEqual(len(node.select(".port-performance-kpis .port-metric")), 2)
        self.assertEqual(len(node.select(".port-risk-kpis .port-metric")), 3)
        self.assertEqual(len(node.select(".port-baselines .port-baseline")), 2)
        self.assertEqual(len(node.select(".port-governance a")), 4)
        # Inspect SVG tags directly inside the Vue template; CSS namespace
        # matching differs across SoupSieve versions.
        grid = node.find("div", class_="port-chart-grid")
        self.assertIsNotNone(grid)
        article = grid.find("article", recursive=False)
        self.assertIsNotNone(article)
        self.assertEqual(article["v-for"], "c in portOverviewHistory.charts")
        template = article.find("template", attrs={"v-if": "c.count"})
        self.assertIsNotNone(template)
        svg = template.find("svg", attrs={"role": "img"})
        self.assertIsNotNone(svg)
        self.assertEqual(svg.get("viewbox", svg.get("viewBox")), "0 0 360 150")
        line = svg.find("polyline", class_="port-chart-line")
        self.assertIsNotNone(line)
        self.assertEqual(line[":points"], "c.line")
        self.assertEqual(line["fill"], "none")
        self.assertEqual(svg.find("circle")["v-for"], "p in c.points")
        y_group = svg.find("g", attrs={"v-for": "(tick,i) in c.yTicks"})
        self.assertIsNotNone(y_group)
        self.assertEqual(y_group.find("line")[":y1"], "tick.y")
        self.assertEqual(y_group.find("line")[":class"],
                         "tick.zero && c.zeroY!==null ? 'port-chart-zero' : 'port-chart-gridline'")
        area = svg.find("path", class_="port-dd-area")
        self.assertEqual(area["v-if"], "c.area")
        self.assertEqual(area[":d"], "c.area")
        self.assertIsNotNone(svg.find("g", attrs={"v-for": "(tick,i) in c.xTicks"}))
        hit = svg.find("rect", class_="port-chart-hit")
        self.assertEqual(hit["@pointermove"], "portChartHover(c,$event)")
        self.assertEqual(hit["@click"], "portChartHover(c,$event)")
        self.assertEqual(hit["width"], "282")
        self.assertIsNone(article.find("input", type="range"))
        sliders = node.find_all("input", type="range")
        self.assertEqual(len(sliders), 1)
        self.assertEqual(sliders[0]["id"], "port-shared-slider")
        self.assertEqual(sliders[0]["@input"], "portChartCursor=Number($event.target.value)")
        self.assertIsNotNone(node.find("label", attrs={"for": "port-shared-slider"}))
        self.assertIsNotNone(template.find("div", class_="port-chart-kpi"))
        self.assertEqual(node.find("button", attrs={"v-for": "range in portChartRanges"})[":aria-pressed"], "portChartRange===range")
        # BeautifulSoup excludes TemplateString descendants from ancestor
        # get_text(); verify both labels and their actual Vue bindings directly.
        dd = template.find("div", class_="port-dd-kpis")
        self.assertIsNotNone(dd)
        self.assertEqual(dd["v-if"], "c.key==='dd'")
        self.assertEqual([str(x.string) for x in dd.find_all("small")],
                         ["目前回撤", "最大回撤 · 全歷史"])
        self.assertEqual([str(x.string) for x in dd.find_all("strong")],
                         ["{{ portOverviewHistory.currentDrawdown }}",
                          "{{ portOverviewHistory.maxDrawdown }}"])
        self.assertIn("portStatusTone(performanceAttribution?.actual_portfolio_audit?.status)", str(node))
        self.assertIn("獨立於上方私人報告期間", node.get_text())
        self.assertIn("非精確 TWR", node.get_text())
        self.assertIn("不同篩選口徑", node.get_text())
        self.assertIsNotNone(self.dom.find("link", href="assets/css/98-port-overview.css?v=port-context1"))
        css = (ROOT / "assets/css/98-port-overview.css").read_text(encoding="utf-8")
        self.assertIn("@media(max-width:640px)", css)
        self.assertNotIn("overflow-x:hidden", css)
        bundle = (ROOT / "assets/js/app.bundle.js").read_text(encoding="utf-8")
        self.assertIn("portOverviewSeries(rows, navTrendTwrIndexPoints(), portChartRange.value)", bundle)
        self.assertIn("portOverviewHistory, portProgress, portSignedTone,", bundle)
        self.assertIn("!rejected && rows.length >= 2", bundle)


    def test_port_history_chart_data_and_missing_values(self):
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for the pure frontend helper test")
        bundle = (ROOT / "assets/js/app.bundle.js").read_text(encoding="utf-8")
        parse = bundle[bundle.index("function navTrendParseDate("):bundle.index("function navTrendTwrIndexPoints(")]
        fmt = bundle[bundle.index("function performancePct("):bundle.index("function riskUnsignedPct(")]
        helper = bundle[bundle.index("function portNiceScale("):bundle.index("const portChartRange = ref(")]
        progress = bundle[bundle.index("function portChartPoint("):bundle.index("function navTrendShiftMonths(")]
        shift = bundle[bundle.index("function navTrendShiftMonths("):bundle.index("function navTrendMovingAverage(")]
        script = parse + fmt + helper + progress + shift + r"""
const assert = require('node:assert/strict');
const dates = ['2026-01-03','2026-01-10','2026-01-24'];
const rows = dates.map((date,i)=>({date,assets:[1000,1500,1400][i]}));
const points = dates.map((date,i)=>({ts:navTrendParseDate(date),rawNav:rows[i].assets,value:[100,110,99][i]}));
const out = portOverviewSeries(rows,points);
assert.equal(out.linkedAvailable,true);
assert.equal(out.charts[0].latest,'NT$ 1,400');
assert.equal(out.charts[1].latest,'-1.00%');
assert.equal(out.charts[2].latest,'-10.00%');
assert.equal(out.charts[2].max,'0.00%');
assert.ok(out.charts[0].points[1].x < 180); // actual uneven time spacing
assert.equal(portOverviewSeries(rows,[]).charts[1].count,0);
assert.equal(portOverviewSeries(rows,[]).charts[0].count,3);
assert.equal(portOverviewSeries([...rows,rows[0]],points).charts[0].count,0);
assert.equal(portOverviewSeries([{date:dates[0],assets:null}],[]).rejected,1);
assert.equal(portOverviewSeries([],[]).charts[0].count,0);
assert.equal(portOverviewSeries(rows.slice(0,1),points.slice(0,1)).linkedAvailable,false);
assert.equal(portOverviewSeries(rows,points.map(p=>({...p,rawNav:0}))).linkedAvailable,false);
assert.equal(portProgress(0,26),0);
assert.equal(portProgress(32,26),26);
assert.equal(portProgress(null,26),null);
assert.equal(portProgress(2,0),null);
assert.equal(portSignedTone(-1),'port-negative');
assert.equal(portSignedTone(1),'port-positive');
assert.equal(portSignedTone(null),'');
assert.equal(out.currentDrawdown,'-10.00%');
assert.equal(out.maxDrawdown,'-10.00%');
assert.ok(out.charts[0].yTicks.length>=3 && out.charts[0].yTicks.length<=7);
assert.deepEqual(portNiceScale(-15.37,0,'dd').ticks,[0,-5,-10,-15,-20]);
assert.deepEqual(portNiceScale(-4.79,12.5,'ret').ticks,[15,10,5,0,-5]);
assert.deepEqual(portNiceScale(501335,738283,'nav').ticks,[800000,700000,600000,500000]);
assert.ok(portNiceScale(0,0,'dd').lo<0);
assert.equal(portNiceScale(0,0,'dd').hi,0);
assert.equal(out.charts[1].yTicks.find(t=>t.zero).y,out.charts[1].zeroY);
assert.equal(out.charts[2].yTicks.find(t=>t.zero).y,out.charts[2].zeroY);
assert.ok(out.charts[2].area.startsWith('M ') && out.charts[2].area.endsWith(' Z'));
assert.equal(out.charts[0].area,null);
assert.equal(out.charts[1].area,null);
assert.equal(portNearestIndex(out.charts[0],-100),0);
assert.equal(portNearestIndex(out.charts[0],999),2);
assert.equal(portNearestIndex(out.charts[0],out.charts[0].points[1].x+2),1);
assert.equal(portNearestIndex({points:[]},100),null);
assert.equal(portNearestIndex(out.charts[0],NaN),null);
assert.equal(out.charts[0].xTicks.length,3);
assert.equal(out.charts[2].zeroY,12);
const laterDates=['2026-01-03','2026-04-10','2026-06-12','2026-06-26'];
const laterRows=laterDates.map((date,i)=>({date,assets:[1000,1200,800,1000][i]}));
const laterPoints=laterRows.map((r,i)=>({ts:navTrendParseDate(r.date),rawNav:r.assets,value:[100,120,80,100][i]}));
const full=portOverviewSeries(laterRows,laterPoints);
const recent=portOverviewSeries(laterRows,laterPoints,'1M');
assert.equal(recent.linkedFrom,'2026-01-03');
assert.equal(portOverviewSeries(rows,[]).linkedFrom,null);
assert.equal(recent.charts[0].count,2);
assert.equal(recent.charts[1].points[0].value,'-20.00%');
assert.equal(recent.currentDrawdown,full.currentDrawdown);
assert.equal(recent.maxDrawdown,'-33.33%');
assert.equal(recent.charts[2].points[0].value,'-33.33%');
assert.equal(recent.requestedFrom,'2026-05-26');
assert.equal(portOverviewSeries(laterRows,laterPoints,'1Y').partial,true);
assert.equal(portOverviewSeries(laterRows,laterPoints,'YTD').requestedFrom,'2026-01-01');
assert.equal(portChartPoint(recent.charts[0],null).date,'2026-06-26');
assert.equal(portChartPoint(recent.charts[0],0).date,'2026-06-12');
assert.equal(portChartPoint(recent.charts[0],99).date,'2026-06-26');
assert.equal(portChartPoint({count:0},null),null);
assert.equal(portStatusTone('REVIEW_REQUIRED'),'port-status-review');
assert.equal(portStatusTone('APPROVED_POLICY_RESEARCH_ONLY'),'port-status-neutral');
assert.equal(portStatusTone('RESEARCH_ONLY'),'port-status-neutral');
assert.equal(portStatusTone(null),'port-status-neutral');
const portChartCursor={value:null};
const hitTarget={getBoundingClientRect:()=>({left:100,width:282})};
portChartHover(out.charts[0],{type:'pointermove',pointerType:'mouse',clientX:382,currentTarget:hitTarget});
assert.equal(portChartCursor.value,2);
portChartHover(out.charts[0],{type:'pointermove',pointerType:'touch',clientX:100,currentTarget:hitTarget});
assert.equal(portChartCursor.value,2);
portChartHover(out.charts[0],{type:'click',clientX:100,currentTarget:hitTarget});
assert.equal(portChartCursor.value,0);
"""
        subprocess.run([node, "-e", script], check=True, capture_output=True, text=True)
        subprocess.run([node, "--check", str(ROOT / "assets/js/app.bundle.js")],
                       check=True, capture_output=True, text=True)

if __name__ == "__main__":
    unittest.main()
