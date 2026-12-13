"""Cross-language synthetic compatibility only; fixed test worker, no live calls."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import unittest

from aos.quant_tool_registry import validate_proposal, TOOL_VERSION
from aos.provider_contract import ContractError

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 11, 1, tzinfo=timezone.utc)
NAME = "get_portfolio_snapshot"


class ReplayCompatibility(unittest.TestCase):
    def fixture(self):
        p = {"as_of": "2026-12-05", "generated_at": "2026-12-06T00:00:00Z",
             "source_version": "RECORDED_AUTOMATED_RECONCILED", "source_sha256": "a"*64}
        m = {"version": "AOS_SYNTHETIC_MANIFEST_V021", "mode": "SYNTHETIC_ONLY",
             "owner_scope": "fixture-python", "anchor": "2026-12-05",
             "captured_at": "2026-12-10T00:00:00Z",
             "registry": {"PORT_NAV": {"id": "PORT_NAV", "value": 110, "unit": "TWD"}},
             "provenance": {"PORT_NAV": p}, "available_at": {"PORT_NAV": "2026-12-06T01:00:00Z"}}
        raw = json.dumps(m, separators=(",", ":"), ensure_ascii=False)
        digest = sha256(raw.encode()).hexdigest()
        a = {"tool_version": TOOL_VERSION, "anchor_date": "2026-12-05",
             "decision_at": "2026-12-11T00:00:00Z", "source_manifest_sha256": digest,
             "metric_ids": ["PORT_NAV"]}
        return {"name": NAME, "arguments": a, "manifest": raw,
                "context": {"approved_names": [NAME], "expected_manifest_sha256": digest,
                            "expected_owner_scope": "fixture-python", "now": "2026-12-11T01:00:00Z"}}

    def run_worker(self, packet):
        return subprocess.run(["node", str(ROOT / "tests/aos_quant_replay_fixture.mjs")],
                              input=json.dumps(packet), text=True, capture_output=True,
                              timeout=10, cwd=ROOT, check=False)

    def test_python_registry_and_js_replay(self):
        p = self.fixture()
        result = validate_proposal(NAME, p["arguments"], approved_names=(NAME,), now=NOW)
        self.assertFalse(result["source_verified"])
        proc = self.run_worker(p)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["rows"][0]["value"], 110)
        self.assertEqual(out["status"], "CANDIDATE_ONLY")
        self.assertFalse(out["source_verified"])
        self.assertFalse(out["execution_permission"])
        self.assertTrue(out["manifest_integrity_verified"])

    def test_tampered_capture_and_scope_reject(self):
        p = self.fixture()
        p["manifest"] = p["manifest"].replace('"value":110', '"value":111')
        self.assertNotEqual(self.run_worker(p).returncode, 0)
        p = self.fixture()
        p["context"]["expected_owner_scope"] = "fixture-other"
        proc = self.run_worker(p)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "")

    def test_registry_denial_preserved(self):
        p = self.fixture()
        with self.assertRaises(ContractError):
            validate_proposal(NAME, p["arguments"], now=NOW)
        p["context"]["approved_names"] = []
        self.assertNotEqual(self.run_worker(p).returncode, 0)


if __name__ == "__main__":
    unittest.main()
