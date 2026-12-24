"""Offline synthetic regressions for DEV Git workflow and bisect SOP.

Runs exclusively against disposable temporary Git repositories under
tempfile.TemporaryDirectory(). Never mutates the real repository, network,
credentials, or production systems.
"""
from __future__ import annotations

import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.pop("GIT_DIR", None)
    env.pop("GIT_WORK_TREE", None)
    env.pop("GIT_INDEX_FILE", None)
    env["LC_ALL"] = "C"
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=check,
        capture_output=True,
        text=True,
        env=env,
    )


class DevGitWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="dev-git-workflow-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.origin = self.base / "origin.git"
        self.repo = self.base / "repo"
        run_git(self.base, "init", "--bare", "--initial-branch=main", str(self.origin))
        run_git(self.base, "clone", str(self.origin), str(self.repo))
        run_git(self.repo, "config", "user.name", "Synthetic Tester")
        run_git(self.repo, "config", "user.email", "synthetic@example.invalid")

        # Seed the disposable repo with the repository's real .gitignore.
        (self.repo / ".gitignore").write_text(
            (ROOT / ".gitignore").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        self._commit(".gitignore", "chore: seed .gitignore")

    def _commit(self, rel_path: str, message: str, repo: Path | None = None) -> str:
        target = repo or self.repo
        run_git(target, "add", "--", rel_path)
        run_git(target, "commit", "-q", "-m", message)
        return run_git(target, "rev-parse", "HEAD").stdout.strip()

    def _write_bisect_classifier(self) -> Path:
        script = self.base / "offline-regression-test.py"
        script.write_text(
            f"#!{sys.executable}\n"
            "import ast, importlib.util, pathlib, sys\n"
            "src = pathlib.Path('calc.py')\n"
            "try:\n"
            "    ast.parse(src.read_text(encoding='utf-8'))\n"
            "except Exception:\n"
            "    sys.exit(125)\n"
            "try:\n"
            "    spec = importlib.util.spec_from_file_location('calc_under_test', src)\n"
            "    mod = importlib.util.module_from_spec(spec)\n"
            "    spec.loader.exec_module(mod)\n"
            "    val = mod.simple_return(100.0, 120.0, 10.0)\n"
            "except Exception:\n"
            "    sys.exit(125)\n"
            "sys.exit(0 if abs(val - 0.10) < 1e-12 else 1)\n",
            encoding="utf-8",
        )
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
        return script

    def _build_bisect_history(self) -> dict[str, str]:
        (self.repo / "calc.py").write_text(
            "def simple_return(start_val, end_val, ext_flow):\n"
            "    return (end_val - start_val - ext_flow) / start_val\n",
            encoding="utf-8",
        )
        good_sha = self._commit("calc.py", "feat: C1 baseline return calc (GOOD)")

        (self.repo / "notes.txt").write_text("note 1\n", encoding="utf-8")
        self._commit("notes.txt", "docs: C2 unrelated note")

        # Midpoint untestable commit (syntax error -> exit 125).
        (self.repo / "calc.py").write_text(
            "def simple_return(start_val, end_val, ext_flow):\n"
            "    return (end_val - start_val - ext_flow /\n",
            encoding="utf-8",
        )
        skip_sha = self._commit("calc.py", "wip: C3 broken syntax (untestable midpoint)")

        (self.repo / "calc.py").write_text(
            "def simple_return(start_val, end_val, ext_flow):\n"
            "    # restored valid syntax\n"
            "    return (end_val - start_val - ext_flow) / start_val\n",
            encoding="utf-8",
        )
        c4_good_sha = self._commit("calc.py", "fix: C4 restore syntax (GOOD)")

        # Regression: silently drops external cash flow subtraction.
        (self.repo / "calc.py").write_text(
            "def simple_return(start_val, end_val, ext_flow):\n"
            "    return (end_val - start_val) / start_val\n",
            encoding="utf-8",
        )
        first_bad_sha = self._commit("calc.py", "refactor: C5 drops ext_flow (FIRST BAD)")

        (self.repo / "notes.txt").write_text("note 1\nnote 2\n", encoding="utf-8")
        bad_sha = self._commit("notes.txt", "docs: C6 follow-up note (BAD)")
        run_git(self.repo, "push", "-q", "origin", "main")
        return {
            "good": good_sha,
            "skip": skip_sha,
            "parent_good": c4_good_sha,
            "first_bad": first_bad_sha,
            "bad": bad_sha,
        }

    def test_bisect_unique_culprit_with_midpoint_skip(self):
        shas = self._build_bisect_history()
        classifier = self._write_bisect_classifier()
        wt = self.base / "wt-bisect"
        run_git(self.repo, "worktree", "add", "--detach", "-q", str(wt), shas["bad"])
        self.addCleanup(lambda: run_git(self.repo, "worktree", "remove", "--force", str(wt), check=False))

        # Independently verify endpoints and skip commit before bisecting.
        for sha, expected_rc in ((shas["good"], 0), (shas["bad"], 1), (shas["skip"], 125)):
            run_git(wt, "checkout", "-q", sha)
            rc = subprocess.run([sys.executable, "-B", str(classifier)], cwd=wt).returncode
            self.assertEqual(rc, expected_rc)

        run_git(wt, "checkout", "-q", shas["bad"])
        run_git(wt, "bisect", "start")
        run_git(wt, "bisect", "bad", shas["bad"])
        run_git(wt, "bisect", "good", shas["good"])
        res = run_git(wt, "bisect", "run", sys.executable, "-B", str(classifier))
        log = run_git(wt, "bisect", "log").stdout
        culprit = run_git(wt, "rev-parse", "refs/bisect/bad").stdout.strip()
        run_git(wt, "bisect", "reset")

        self.assertEqual(culprit, shas["first_bad"])
        self.assertIn(f"git bisect skip {shas['skip']}", log)
        self.assertRegex(res.stdout, rf"{shas['first_bad']} is the first '?bad'? commit")

        # Confirm parent (good) vs candidate (bad) independently.
        parent = run_git(wt, "rev-parse", f"{culprit}^").stdout.strip()
        self.assertEqual(parent, shas["parent_good"])
        run_git(wt, "checkout", "-q", parent)
        self.assertEqual(subprocess.run([sys.executable, "-B", str(classifier)], cwd=wt).returncode, 0)
        run_git(wt, "checkout", "-q", culprit)
        self.assertEqual(subprocess.run([sys.executable, "-B", str(classifier)], cwd=wt).returncode, 1)

    def test_bisect_adjacent_skip_ambiguity_returns_exit_2(self):
        shas = self._build_bisect_history()
        classifier = self._write_bisect_classifier()

        # Branch immediately from the untestable commit so skip is direct parent of first-bad.
        run_git(self.repo, "checkout", "-q", "-b", "test/adjacent-skip", shas["skip"])
        (self.repo / "calc.py").write_text(
            "def simple_return(start_val, end_val, ext_flow):\n"
            "    return (end_val - start_val) / start_val\n",
            encoding="utf-8",
        )
        adj_bad = self._commit("calc.py", "refactor: adjacent bad after skip")
        run_git(self.repo, "checkout", "-q", "main")

        wt = self.base / "wt-bisect-adj"
        run_git(self.repo, "worktree", "add", "--detach", "-q", str(wt), adj_bad)
        self.addCleanup(lambda: run_git(self.repo, "worktree", "remove", "--force", str(wt), check=False))

        run_git(wt, "bisect", "start")
        run_git(wt, "bisect", "bad", adj_bad)
        run_git(wt, "bisect", "good", shas["good"])
        res = run_git(wt, "bisect", "run", sys.executable, "-B", str(classifier), check=False)
        log = run_git(wt, "bisect", "log").stdout
        run_git(wt, "bisect", "reset")

        self.assertEqual(res.returncode, 2)
        self.assertIn(f"git bisect skip {shas['skip']}", log)
        self.assertIn("only 'skip'ped commits left", res.stdout)

    def test_deliberate_staging_and_sensitive_artifact_isolation(self):
        self._build_bisect_history()
        wt = self.base / "wt-feat"
        run_git(self.repo, "worktree", "add", "-q", "-b", "feat/fix-calc", str(wt), "origin/main")
        self.addCleanup(lambda: run_git(self.repo, "worktree", "remove", "--force", str(wt), check=False))

        (wt / "calc.py").write_text(
            "def simple_return(start_val, end_val, ext_flow):\n"
            "    return (end_val - start_val - ext_flow) / start_val\n",
            encoding="utf-8",
        )
        (wt / "notes.txt").write_text("unrelated local edit\n", encoding="utf-8")
        (wt / "scratch.txt").write_text("untracked scratch\n", encoding="utf-8")

        # Synthetic local sensitive/cache artifacts covered by .gitignore.
        (wt / ".env").write_text("FAKE_TOKEN=not-a-secret\n", encoding="utf-8")
        (wt / "local.key").write_text("SYNTHETIC_KEY_PLACEHOLDER\n", encoding="utf-8")
        (wt / "local.pem").write_text("SYNTHETIC_CERT_PLACEHOLDER\n", encoding="utf-8")
        (wt / "local.sqlite").write_text("", encoding="utf-8")
        (wt / "trace.har").write_text("{}\n", encoding="utf-8")
        (wt / ".venv" / "bin").mkdir(parents=True)
        (wt / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
        (wt / "__pycache__").mkdir()
        (wt / "__pycache__" / "calc.cpython-312.pyc").write_bytes(b"\x00")

        run_git(wt, "add", "--", "calc.py")
        staged = run_git(wt, "diff", "--cached", "--name-only").stdout.strip().splitlines()
        self.assertEqual(staged, ["calc.py"])
        run_git(wt, "diff", "--cached", "--check")
        run_git(wt, "commit", "-q", "-m", "fix: restore ext_flow subtraction")

        committed = run_git(wt, "show", "--pretty=", "--name-only", "HEAD").stdout.strip().splitlines()
        self.assertEqual(committed, ["calc.py"])

        status_lines = set(run_git(wt, "status", "--short").stdout.splitlines())
        self.assertIn(" M notes.txt", status_lines)
        self.assertIn("?? scratch.txt", status_lines)

        all_status = "\n".join(status_lines)
        tracked = run_git(wt, "ls-files").stdout
        for forbidden in (".env", "local.key", "local.pem", "local.sqlite", "trace.har", ".venv", ".pyc"):
            self.assertNotIn(forbidden, all_status)
            self.assertNotIn(forbidden, tracked)

    def test_stale_base_detection_and_safe_merge_revert(self):
        self._build_bisect_history()
        wt = self.base / "wt-stale"
        run_git(self.repo, "worktree", "add", "-q", "-b", "feat/fix-calc", str(wt), "origin/main")
        self.addCleanup(lambda: run_git(self.repo, "worktree", "remove", "--force", str(wt), check=False))

        (wt / "calc.py").write_text(
            "def simple_return(start_val, end_val, ext_flow):\n"
            "    return (end_val - start_val - ext_flow) / start_val\n",
            encoding="utf-8",
        )
        self._commit("calc.py", "fix: restore ext_flow", repo=wt)

        # Advance origin/main concurrently.
        (self.repo / "concurrent.txt").write_text("concurrent PR\n", encoding="utf-8")
        self._commit("concurrent.txt", "feat: concurrent main change")
        run_git(self.repo, "push", "-q", "origin", "main")

        run_git(wt, "fetch", "-q", "origin")
        behind = int(run_git(wt, "rev-list", "--count", "HEAD..origin/main").stdout.strip())
        self.assertEqual(behind, 1)
        is_anc = run_git(wt, "merge-base", "--is-ancestor", "origin/main", "HEAD", check=False)
        self.assertNotEqual(is_anc.returncode, 0)

        # Merge via --no-ff and roll back via reviewed git revert -m 1 without history rewrite.
        pre_merge_tree = run_git(self.repo, "rev-parse", "HEAD^{tree}").stdout.strip()
        run_git(self.repo, "merge", "--no-ff", "-q", "feat/fix-calc", "-m", "Merge PR: fix calc")
        merge_sha = run_git(self.repo, "rev-parse", "HEAD").stdout.strip()
        run_git(self.repo, "push", "-q", "origin", "main")

        run_git(self.repo, "revert", "--no-edit", "-m", "1", merge_sha)
        revert_sha = run_git(self.repo, "rev-parse", "HEAD").stdout.strip()
        post_revert_tree = run_git(self.repo, "rev-parse", "HEAD^{tree}").stdout.strip()

        self.assertEqual(post_revert_tree, pre_merge_tree)
        self.assertEqual(
            run_git(self.repo, "merge-base", "--is-ancestor", merge_sha, revert_sha, check=False).returncode,
            0,
        )
        run_git(self.repo, "push", "-q", "origin", "main")

    def test_sop_links_and_real_repo_gitignore_hygiene(self):
        link_re = re.compile(r"\]\(([^)#\s]+)\)")
        for rel_doc in (
            "docs/development/DEV_GIT_WORKFLOW.md",
            "AGENTS.md",
            ".agents/skills/systematic-debugging/SKILL.md",
        ):
            doc_path = ROOT / rel_doc
            text = doc_path.read_text(encoding="utf-8")
            for target in link_re.findall(text):
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                resolved = (doc_path.parent / target).resolve()
                self.assertTrue(
                    resolved.exists(),
                    f"Broken relative link {target!r} in {rel_doc}",
                )

        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        for expected in (".env", ".env.*", "*.enc", ".venv/", "*.sqlite", "*.pem", "*.key", "*.har"):
            self.assertIn(expected, gitignore)

        tracked = run_git(ROOT, "ls-files").stdout.splitlines()
        forbidden_re = re.compile(
            r"(?:^|/)(?:\.venv|venv|__pycache__|node_modules)/|\.(?:env|pem|key|p12|pfx|sqlite|sqlite3|db|har|pyc|pyo|enc)$",
            re.IGNORECASE,
        )
        offenders = [p for p in tracked if forbidden_re.search(p) and not p.endswith(".env.example")]
        self.assertEqual(offenders, [], f"Unexpected tracked local/sensitive files: {offenders}")


if __name__ == "__main__":
    unittest.main()
