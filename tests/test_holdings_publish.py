import pathlib
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts/publish_holdings_snapshots.sh"

def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()

class HoldingsPublishTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.remote = self.root / "remote.git"
        git(self.root, "init", "--bare", "--initial-branch=main", str(self.remote))
        self.writer = self.root / "writer"
        git(self.root, "clone", str(self.remote), str(self.writer))
        self.configure(self.writer)
        p = self.writer / "data/holdings/latest"
        p.mkdir(parents=True)
        (p / "summary.json").write_text("old")
        (self.writer / "README.md").write_text("old")
        (self.writer / "scripts").mkdir()
        (self.writer / "scripts/fetch_portfolio_holdings.py").write_text("# old")
        self.commit_push(self.writer, "init")
        self.worker = self.root / "worker"
        git(self.root, "clone", str(self.remote), str(self.worker))
        self.configure(self.worker)

    def configure(self, path):
        git(path, "config", "user.name", "test")
        git(path, "config", "user.email", "test@example.invalid")

    def commit_push(self, path, message):
        git(path, "add", ".")
        git(path, "commit", "-m", message)
        git(path, "push", "origin", "main")

    def update(self, value="fresh"):
        (self.worker / "data/holdings/latest/summary.json").write_text(value)

    def publish(self):
        return subprocess.run(["bash", str(SCRIPT)], cwd=self.worker,
                              capture_output=True, text=True, timeout=30)

    def remote_file(self, name):
        git(self.writer, "fetch", "origin")
        return git(self.writer, "show", "origin/main:" + name)

    def test_clean_publication(self):
        self.update()
        result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.remote_file("data/holdings/latest/summary.json"), "fresh")

    def test_remote_unrelated_commit_preserved(self):
        self.update()
        (self.writer / "README.md").write_text("new UI")
        self.commit_push(self.writer, "concurrent UI")
        result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.remote_file("README.md"), "new UI")
        self.assertEqual(self.remote_file("data/holdings/latest/summary.json"), "fresh")

    def test_remote_holdings_change_not_overwritten(self):
        self.update()
        (self.writer / "data/holdings/latest/summary.json").write_text("newer")
        self.commit_push(self.writer, "concurrent holdings")
        result = self.publish()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Remote holdings or generator changed", result.stderr)
        self.assertEqual(self.remote_file("data/holdings/latest/summary.json"), "newer")

    def test_remote_generator_change_not_replayed(self):
        self.update()
        (self.writer / "scripts/fetch_portfolio_holdings.py").write_text("# new")
        self.commit_push(self.writer, "concurrent generator")
        result = self.publish()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.remote_file("data/holdings/latest/summary.json"), "old")

    def test_no_change_fast_forwards(self):
        (self.writer / "README.md").write_text("new UI")
        self.commit_push(self.writer, "concurrent UI")
        result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(git(self.worker, "rev-parse", "HEAD"), git(self.writer, "rev-parse", "HEAD"))

    def test_unexpected_tracked_change_blocks(self):
        self.update()
        (self.worker / "README.md").write_text("unexpected")
        self.assertNotEqual(self.publish().returncode, 0)
        self.assertEqual(self.remote_file("README.md"), "old")

    def test_push_race_retries(self):
        self.update()
        hook = self.worker / ".git/hooks/pre-push"
        hook.write_text("#!/bin/sh\n"
            + "if [ ! -f .git/race-once ]; then\n"
            + "  touch .git/race-once\n"
            + "  printf raced > '" + str(self.writer / "README.md") + "'\n"
            + "  git -C '" + str(self.writer) + "' add README.md\n"
            + "  git -C '" + str(self.writer) + "' commit -m race >/dev/null\n"
            + "  git -C '" + str(self.writer) + "' push origin main >/dev/null\n"
            + "fi\n")
        hook.chmod(0o755)
        result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("attempt 2", result.stdout)
        self.assertEqual(self.remote_file("README.md"), "raced")
        self.assertEqual(self.remote_file("data/holdings/latest/summary.json"), "fresh")

if __name__ == "__main__":
    unittest.main()
