import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.dev_architecture_v110 import ROOT, inventory, is_cache, tracked, workflow_observations, python_imports


class ArchitectureTests(unittest.TestCase):
    def test_cache_names(self):
        for path in ("__pycache__/a.pyc", "scripts/__pycache__/x", "x/a.pyo", "a.PYC"):
            self.assertTrue(is_cache(path))
        for path in ("scripts/cache.py", "docs/cache.md", "a.py"):
            self.assertFalse(is_cache(path))

    def test_workflow_observations(self):
        src = """name: Demo
on:
  workflow_dispatch:
  workflow_run:
    workflows: [Upstream A, Upstream B]
    types: [completed]
jobs:
  run:
    needs: [first, second]
    uses: ./.github/workflows/reused.yml
  other:
    steps:
      - run: python scripts/example.py
"""
        out = workflow_observations(src, {"scripts/example.py"})
        self.assertEqual(out["events_observed"], ["workflow_dispatch", "workflow_run"])
        self.assertEqual(out["workflow_run_names_observed"], ["Upstream A", "Upstream B"])
        self.assertEqual(out["local_reusable_calls"], [".github/workflows/reused.yml"])
        self.assertEqual(out["job_needs_tokens_observed"], ["first", "second"])
        self.assertEqual(out["tracked_script_test_mentions"], ["scripts/example.py"])
        self.assertEqual(workflow_observations("on: [push, pull_request]\n", set())["events_observed"], ["pull_request","push"])

    def test_imports(self):
        paths = {"scripts/a.py", "scripts/b.py", "scripts/c.py"}
        links, ok = python_imports("import b\nfrom . import c\n", "scripts/a.py", paths)
        self.assertTrue(ok)
        self.assertEqual(links, ["scripts/b.py","scripts/c.py"])
        self.assertEqual(python_imports("def (", "scripts/a.py", paths), ([], False))

    def test_disposable_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-C", tmp, *args])
            git("init", "-q")
            git("config", "user.email", "test@example.invalid")
            git("config", "user.name", "Synthetic")
            for path, body in {"scripts/a.py":"import b\n","scripts/b.py":"x=1\n",
                               "scripts/c.py":"x=1\n","scripts/__pycache__/a.pyc":"synthetic",
                               ".github/workflows/demo.yml":"name: Demo\non: [push]\njobs:\n  a:\n    steps:\n      - run: python scripts/a.py\n"}.items():
                p=root/path
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(body)
            git("add", "-f", ".")
            git("commit","-qm","synthetic")
            out=inventory(root)
            self.assertEqual(out["tracked_cache"],["scripts/__pycache__/a.pyc"])
            self.assertEqual(out["workflow_count"],1)
            self.assertIn({"paths":["scripts/b.py","scripts/c.py"],"classification":"REVIEW_ONLY"},out["exact_source_blob_groups"])
            self.assertIn("scripts/c.py",out["scripts_without_observed_inbound_reference"])
            self.assertFalse(out["deletion_authorized"])
            git("rm","--cached","scripts/__pycache__/a.pyc")
            self.assertFalse(any(is_cache(p) for p in tracked(root)))

    def test_real_checkout(self):
        out=inventory(ROOT)
        self.assertEqual(out["tracked_cache"],[])
        self.assertGreaterEqual(out["workflow_count"], 1)
        self.assertFalse(out["deletion_authorized"])
        self.assertIn({"paths":["assets/js/app.bundle.js","assets/js/src/app.bundle.source.js"],
                       "classification":"INTENTIONAL_FRONTEND_MIRROR"},out["exact_source_blob_groups"])
        self.assertIn(["scripts/update_stock_meta.py","update_stock_meta.py"],out["same_basename_different_blob_groups"])
        for w in out["workflows"].values():
            self.assertIsInstance(w["local_reusable_calls"],list)


if __name__ == "__main__":
    unittest.main()
