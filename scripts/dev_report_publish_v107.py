"""Offline staging helper: exact allowlists for generated public repo audit reports.

No network, commit or push. Use only from a clean, trusted checkout. This is
path/syntax validation, not a general secret scanner or evidence authenticator.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

VALIDATION = ("validation_gate_latest.json", "validation_gate_summary.md")
ARCHITECTURE = (
    "repo_architecture_audit_latest.json",
    "repo_architecture_audit_summary.md",
    "frontend_source_of_truth_latest.json",
    "frontend_source_of_truth_summary.md",
    "ui_component_registry_latest.json",
    "ui_component_registry_summary.md",
    "backend_module_registry_latest.json",
    "backend_module_registry_summary.md",
    "dead_file_cleanup_plan_latest.json",
    "dead_file_cleanup_plan_summary.md",
    "consolidated_release_manifest_latest.json",
    "consolidated_release_manifest_summary.md",
    "frontend_build_status_latest.json",
    "frontend_build_status_summary.md",
    "validation_gate_latest.json",
    "validation_gate_summary.md",
)
REPORTS = {"validation": VALIDATION, "architecture": ARCHITECTURE}
REPORT_DIR = Path("data/repo_architecture")


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(root), *args])


def stage_reports(root: Path, artifact: Path, mode: str) -> list[str]:
    if mode not in REPORTS:
        raise ValueError("INVALID_MODE")
    root = root.resolve(strict=True)
    if Path(git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve() != root:
        raise ValueError("NOT_REPOSITORY_ROOT")
    if git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all"):
        raise ValueError("DIRTY_CHECKOUT")
    if artifact.is_symlink():
        raise ValueError("ARTIFACT_SYMLINK")
    artifact = artifact.resolve(strict=True)
    if not artifact.is_dir() or artifact.is_relative_to(root):
        raise ValueError("ARTIFACT_MUST_BE_OUTSIDE_CHECKOUT")
    names = REPORTS[mode]
    if {p.name for p in artifact.iterdir()} != set(names):
        raise ValueError("ARTIFACT_FILE_SET_MISMATCH")
    dest = root / REPORT_DIR
    for part in (root / "data", dest):
        if part.is_symlink() or not part.is_dir():
            raise ValueError("INVALID_DESTINATION")
    # Preflight every file before modifying the worktree.
    paths = []
    for name in names:
        src, dst = artifact / name, dest / name
        if src.is_symlink() or not src.is_file() or dst.is_symlink() or not dst.is_file():
            raise ValueError("INVALID_REPORT_FILE")
        rel = (REPORT_DIR / name).as_posix()
        if git(root, "ls-files", "--", rel).decode().strip() != rel:
            raise ValueError("UNTRACKED_REPORT_DESTINATION")
        text = src.read_text(encoding="utf-8")
        if not text.strip():
            raise ValueError("EMPTY_REPORT")
        if src.suffix == ".json":
            def reject_constant(_):
                raise ValueError("NONFINITE_JSON")
            obj = json.loads(text, parse_constant=reject_constant)
            if not isinstance(obj, dict):
                raise ValueError("INVALID_REPORT_JSON")
            if name == VALIDATION[0] and (
                obj.get("status") != "OK"
                or type(obj.get("summary", {}).get("error_count")) is not int
                or obj["summary"]["error_count"] != 0
            ):
                raise ValueError("VALIDATION_NOT_OK")
        paths.append(rel)
    for name in names:
        shutil.copyfile(artifact / name, dest / name)
    git(root, "add", "--", *paths)
    staged = [p.decode() for p in git(root, "diff", "--cached", "--name-only", "-z").split(b"\0") if p]
    if not set(staged).issubset(paths):
        raise ValueError("UNEXPECTED_STAGED_PATH")
    return staged


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=REPORTS)
    p.add_argument("artifact", type=Path)
    args = p.parse_args()
    staged = stage_reports(Path.cwd(), args.artifact, args.mode)
    print("DEV_REPORT_STAGE_OK", len(staged))


if __name__ == "__main__":
    main()
