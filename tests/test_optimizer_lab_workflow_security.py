"""Offline security-boundary regression checks for optimizer-lab.yml.yml.

Narrow source-contract test only (stdlib, no network or live dispatch).
Does not replace full YAML/Actions security scanning or runtime testing.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/optimizer-lab.yml.yml"


class OptimizerLabWorkflowSecurityTests(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")
        self.header, self.jobs = self.text.split("\njobs:\n", 1)

    def test_least_privilege_and_main_guard(self):
        self.assertIn("permissions:\n  contents: read", self.header)
        self.assertNotIn("contents: write", self.text)
        self.assertIn("concurrency:\n  group: optimizer-lab", self.header)
        self.assertIn(
            "if: ${{ github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main' }}",
            self.jobs,
        )
        self.assertIn("persist-credentials: false", self.jobs)
        self.assertNotIn("persist-credentials: true", self.text)

    def test_all_actions_sha_pinned(self):
        action_lines = re.findall(r"(?m)^\s*-?\s*uses:\s*([^\s#]+)", self.text)
        self.assertGreaterEqual(len(action_lines), 4)
        for ref in action_lines:
            self.assertRegex(
                ref,
                r"^actions/[a-z0-9-]+@[0-9a-f]{40}$",
                f"Action not pinned to 40-char commit SHA: {ref}",
            )

    def test_secrets_not_top_level_and_not_in_install_step(self):
        # No secrets or unused provider tokens in workflow-level env.
        self.assertNotIn("secrets.", self.header)
        self.assertNotIn("SUPABASE_", self.header)
        self.assertNotIn("FINMIND_TOKEN", self.text)
        self.assertNotIn("TWELVE_DATA_API_KEY", self.text)

        # Install step (pip/npm) must never receive secrets.
        install_match = re.search(
            r"(?s)- name: Install task dependencies\n(.*?)\n      - name:",
            self.jobs,
        )
        self.assertIsNotNone(install_match)
        self.assertNotIn("secrets.", install_match.group(1))
        self.assertNotIn("SUPABASE_", install_match.group(1))

    def test_no_broad_staging_autopush_or_always_upload(self):
        for forbidden in (
            "git add",
            "git commit",
            "git push",
            "config/manual_approval_override.json",
            "if: always()",
        ):
            self.assertNotIn(forbidden, self.text)

    def test_no_duplicate_mc_reference_build(self):
        self.assertEqual(
            self.text.count("python scripts/build_daily_quant_monte_carlo_reference.py"),
            1,
        )


if __name__ == "__main__":
    unittest.main()
