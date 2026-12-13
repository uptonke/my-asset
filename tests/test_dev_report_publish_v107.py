import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from scripts.dev_report_publish_v107 import REPORTS, REPORT_DIR, stage_reports

ROOT = Path(__file__).resolve().parents[1]


class ReportPublicationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        self.root.mkdir()
        self.art = Path(self.tmp.name) / "artifact"
        self.art.mkdir()
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Synthetic test")
        (self.root / REPORT_DIR).mkdir(parents=True)
        for name in REPORTS["architecture"]:
            (self.root / REPORT_DIR / name).write_text("old\n", encoding="utf-8")
        (self.root / "source.py").write_text("x = 1\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "baseline")
        self.fill("validation")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args])

    def fill(self, mode):
        for p in self.art.iterdir():
            p.unlink()
        for name in REPORTS[mode]:
            value = json.dumps({"status": "OK", "summary": {"error_count": 0}}) if name.endswith(".json") else "# Report\n"
            (self.art / name).write_text(value, encoding="utf-8")

    def assert_clean(self):
        self.assertEqual(self.git("status", "--porcelain"), b"")

    def test_exact_validation_and_noop(self):
        staged = stage_reports(self.root, self.art, "validation")
        self.assertEqual(set(staged), {(REPORT_DIR / n).as_posix() for n in REPORTS["validation"]})
        self.assertEqual((self.root / "source.py").read_text(), "x = 1\n")
        self.git("commit", "-qm", "reports")
        self.assertEqual(stage_reports(self.root, self.art, "validation"), [])
        self.assert_clean()

    def test_architecture(self):
        self.fill("architecture")
        self.assertEqual(set(stage_reports(self.root, self.art, "architecture")), {(REPORT_DIR / n).as_posix() for n in REPORTS["architecture"]})

    def test_extra_missing_and_failed_report(self):
        extra = self.art / "source.py"
        extra.write_text("unexpected")
        with self.assertRaisesRegex(ValueError, "FILE_SET"):
            stage_reports(self.root, self.art, "validation")
        self.assert_clean()
        extra.unlink()
        first = self.art / REPORTS["validation"][0]
        first.unlink()
        with self.assertRaisesRegex(ValueError, "FILE_SET"):
            stage_reports(self.root, self.art, "validation")
        self.assert_clean()
        first.write_text('{"status":"FAIL","summary":{"error_count":1}}')
        with self.assertRaisesRegex(ValueError, "VALIDATION_NOT_OK"):
            stage_reports(self.root, self.art, "validation")
        self.assert_clean()

    def test_dirty_checkout_and_symlink(self):
        (self.root / "source.py").write_text("x = 2\n")
        with self.assertRaisesRegex(ValueError, "DIRTY_CHECKOUT"):
            stage_reports(self.root, self.art, "validation")
        self.git("restore", "source.py")
        first = self.art / REPORTS["validation"][0]
        first.unlink()
        first.symlink_to(self.root / "source.py")
        with self.assertRaisesRegex(ValueError, "INVALID_REPORT_FILE"):
            stage_reports(self.root, self.art, "validation")
        self.assert_clean()

    def test_nonfinite_and_malformed(self):
        first = self.art / REPORTS["validation"][0]
        first.write_text('{"status":"OK","summary":{"error_count":0},"x":NaN}')
        with self.assertRaisesRegex(ValueError, "NONFINITE_JSON"):
            stage_reports(self.root, self.art, "validation")
        self.assert_clean()
        first.write_text("not json")
        with self.assertRaises(ValueError):
            stage_reports(self.root, self.art, "validation")
        self.assert_clean()

    def test_workflow_boundaries(self):
        # Narrow source contract regression, not a general YAML/security analyzer.
        for name in ("validation-gate.yml.yml", "repo-architecture-audit.yml.yml"):
            text = (ROOT / ".github/workflows" / name).read_text()
            read, write = text.split("\n  publish:\n")
            self.assertIn("permissions:\n  contents: read", read)
            self.assertIn("persist-credentials: false", read)
            self.assertNotIn("contents: write", read)
            self.assertNotIn("git push", read)
            self.assertIn("github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'", write)
            self.assertIn("contents: write", write)
            self.assertIn("git ls-remote origin refs/heads/main", write)
            self.assertIn("dev_report_publish_v107.py", write)
            self.assertIn("git push origin HEAD:refs/heads/main", write)
            self.assertNotIn("git add -A", write)
            self.assertNotIn("--force", write)


if __name__ == "__main__":
    unittest.main()
