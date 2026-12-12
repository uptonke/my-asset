"""No credentials, provider requests, or real portfolio fixtures."""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("audit_agent_baseline", ROOT / "scripts/audit_agent_baseline.py")
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)

FIXTURE = """async function generateQuantInsight() {
 const model_pipeline = ["synthetic-a", "synthetic-b"];
 const promptText = `Synthetic instruction
[INPUT_DATA]
SYNTHETIC_PRIVATE_MARKER`;
 localStorage.setItem('GEMINI_API_KEY', apiKey);
 fetch(`https://example.invalid?key=${apiKey}`);
 console.info('model', data.usageMetadata);
 await db.update({ cro_insight: [] });
}
function generateAutoViews() {}"""


class AgentBaselineTests(unittest.TestCase):
    def test_aggregate_only(self):
        result = audit.inspect(FIXTURE, FIXTURE)
        self.assertTrue(result["source_bundle_equal"])
        self.assertEqual(result["configured_model_count"], 2)
        self.assertTrue(result["browser_key_storage_marker"])
        self.assertTrue(result["key_query_parameter_marker"])
        self.assertTrue(result["usage_console_marker"])
        self.assertTrue(result["cro_persistence_marker"])
        self.assertFalse(result["explicit_timeout_marker"])
        self.assertFalse(result["structured_response_schema_marker"])
        self.assertEqual(result["live_api_calls"], 0)
        self.assertIsNone(result["runtime_benchmark"])
        self.assertNotIn("SYNTHETIC_PRIVATE_MARKER", json.dumps(result))
        self.assertNotIn("synthetic-a", json.dumps(result))

    def test_markers_not_runtime_claims(self):
        modified = FIXTURE.replace("fetch(", "const c = new AbortController(); responseSchema = {}; fetch(")
        result = audit.inspect(modified, FIXTURE)
        self.assertFalse(result["source_bundle_equal"])
        self.assertTrue(result["explicit_timeout_marker"])
        self.assertTrue(result["structured_response_schema_marker"])

    def test_changed_boundaries_fail_explicitly(self):
        with self.assertRaises(ValueError):
            audit.inspect("not CRO source", "")
        with self.assertRaises(ValueError):
            audit.inspect(FIXTURE.replace("const model_pipeline", "const changed"), FIXTURE)
        with self.assertRaises(ValueError):
            audit.inspect(FIXTURE.replace("[INPUT_DATA]", "[CHANGED]"), FIXTURE)

    def test_reference_repository(self):
        source = (ROOT / "assets/js/src/app.bundle.source.js").read_text(encoding="utf-8")
        bundle = (ROOT / "assets/js/app.bundle.js").read_text(encoding="utf-8")
        result = audit.inspect(source, bundle)
        self.assertTrue(result["source_bundle_equal"])
        self.assertGreater(result["configured_model_count"], 0)
        self.assertGreater(result["fixed_prompt_characters"], 0)


    def test_mc_opt_replay_uses_autonomous_report_and_visible_entry(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        js = (ROOT / "assets/js/src/app.bundle.source.js").read_text(encoding="utf-8")
        start = html.index('AUTONOMOUS RESEARCH · AGENT')
        entry = html.index('aria-label="MC OPT Browser replay"', start)
        table = html.index('MC OPT 2.1.1 · 配置研究候選', entry)
        self.assertLess(entry, table)
        self.assertIn('重新讀取全部', html[start:entry])
        self.assertIn('此份報告未包含候選投組', html[entry:table])
        self.assertIn('v-if="rbPolicyParent?.mc_optimizer_research?.candidate_evidence_v211"', html[entry:table])
        self.assertEqual(html.count('@click="runMcOptBrowserAudit"'), 1)
        runner = js.split('async function runMcOptBrowserAudit(){',1)[1].split('const econSelectedAsset',1)[0]
        self.assertIn('parent=rbPolicyParent.value', runner)
        self.assertIn('parent===rbPolicyParent.value', runner)
        self.assertNotIn('parent=performanceAttribution.value', runner)
        self.assertIn('watch([rbPolicyParent,performanceAttribution,autonomousHealth,isLoggedIn]', js)
        self.assertRegex(html, r'app\.bundle\.js\?v=[^"]+-mcopt216d"')


if __name__ == "__main__":
    unittest.main()
