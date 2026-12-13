"""DEV static architecture inventory; no network, runtime imports, writes or deletion."""
from __future__ import annotations

import argparse
import ast
from collections import defaultdict
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE_SUFFIXES = {".py", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".sql", ".html", ".css"}
MIRROR = {"assets/js/app.bundle.js", "assets/js/src/app.bundle.source.js"}
EVENTS = {"push", "pull_request", "pull_request_target", "workflow_dispatch",
          "workflow_call", "workflow_run", "schedule", "repository_dispatch",
          "release", "issues", "issue_comment", "check_run", "check_suite"}


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def tracked(root):
    result = {}
    for item in git(root, "ls-files", "--stage", "-z").split(b"\0"):
        if not item:
            continue
        meta, path = item.split(b"\t", 1)
        mode, sha, stage = meta.decode("ascii").split()
        if stage != "0":
            raise ValueError("UNMERGED_INDEX")
        result[path.decode("utf-8")] = (mode, sha)
    return result


def is_cache(path):
    p = PurePosixPath(path)
    return "__pycache__" in p.parts or p.suffix.lower() in {".pyc", ".pyo"}


def text(root, path, entries):
    p = root / path
    if entries[path][0] not in {"100644", "100755"} or p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root):
        return None
    if p.stat().st_size > 4_000_000:
        return None
    try:
        return p.read_text(encoding="utf-8")
    except UnicodeError:
        return None


def items(value):
    value = value.strip()
    if value.startswith("[") and value.endswith("]"):
        value = value[1:-1]
    return [v.strip().strip("'\"") for v in value.split(",") if v.strip()]


def workflow_observations(source, paths):
    # Narrow lexical extraction, not a YAML interpreter. Never evaluate expressions.
    top = re.search(r"(?m)^name:\s*([^\n]+)", source)
    name = top.group(1).strip().strip("'\"") if top else None
    on = re.search(r"(?m)^(?:on|'on'|\"on\"):[ \t]*([^\n]*)", source)
    events, upstream = set(), set()
    if on:
        inline = on.group(1).strip()
        if inline:
            events.update(set(items(inline)) & EVENTS)
        # stop at next unindented mapping key
        block = source[on.end():]
        block = re.split(r"(?m)^[^\s#][^\n]*:", block, maxsplit=1)[0]
        for key in re.findall(r"(?m)^  ([a-z_]+):", block):
            if key in EVENTS:
                events.add(key)
        if "workflow_run" in events:
            section = re.search(r"(?m)^  workflow_run:\s*\n((?:^    [^\n]*\n?|^      [^\n]*\n?)*)", block)
            if section:
                part = section.group(1)
                m = re.search(r"(?m)^    workflows:[ \t]*([^\n]*)", part)
                if m:
                    upstream.update(items(m.group(1)))
                    if not m.group(1).strip():
                        for line in part[m.end():].splitlines():
                            if not line.strip():
                                continue
                            v = re.match(r"^\s{6}-\s+(.+)$", line)
                            if not v:
                                break
                            upstream.update(items(v.group(1)))
    calls = set(re.findall(r"(?m)^\s*uses:\s*\./(\.github/workflows/[\w./-]+\.ya?ml)\s*$", source))
    needs = set()
    for raw in re.findall(r"(?m)^    needs:[ \t]*([^\n#]+)", source):
        needs.update(items(raw))
    # Literal script/test references (including path filters). Not necessarily invocations.
    refs = set(re.findall(r"(?<![\w./-])(?:scripts|tests)/[\w./-]+\.(?:py|mjs|js|sql|sh)(?![\w./-])", source))
    return {"name": name, "events_observed": sorted(events),
            "workflow_run_names_observed": sorted(upstream),
            "local_reusable_calls": sorted(calls), "job_needs_tokens_observed": sorted(needs),
            "tracked_script_test_mentions": sorted(refs & paths),
            "unresolved_literal_mentions": sorted(refs - paths)}


def python_imports(source, path, paths):
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return [], False
    found = set()
    parent = PurePosixPath(path).parent
    def resolve(module, base):
        if not module:
            return
        stem = base / module.replace(".", "/")
        for p in (str(stem) + ".py", str(stem / "__init__.py")):
            if p in paths and p != path:
                found.add(p)
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for alias in n.names:
                for base in (PurePosixPath("."), parent, PurePosixPath("scripts")):
                    resolve(alias.name, base)
        elif isinstance(n, ast.ImportFrom):
            if n.level:
                base = parent
                for _ in range(n.level - 1):
                    base = base.parent
                resolve(n.module, base)
                if not n.module:
                    for alias in n.names:
                        resolve(alias.name, base)
            else:
                for base in (PurePosixPath("."), parent, PurePosixPath("scripts")):
                    resolve(n.module, base)
    return sorted(found), True


def inventory(root=ROOT):
    root = Path(root).resolve(strict=True)
    entries = tracked(root)
    paths = set(entries)
    cache = sorted(p for p in paths if is_cache(p))
    code = sorted(p for p in paths if PurePosixPath(p).suffix in SOURCE_SUFFIXES and not is_cache(p))
    duplicate, basename = defaultdict(list), defaultdict(list)
    for p in code:
        if entries[p][0] in {"100644", "100755"}:
            duplicate[entries[p][1]].append(p)
            basename[PurePosixPath(p).name].append(p)
    exact = [{"paths": v, "classification": "INTENTIONAL_FRONTEND_MIRROR" if set(v) == MIRROR else "REVIEW_ONLY"} for v in duplicate.values() if len(v)>1]
    same_names = [v for v in basename.values() if len(v)>1 and len({entries[p][1] for p in v})>1]
    workflows, imports, skipped = {}, {}, []
    for p in sorted(paths):
        if p.startswith(".github/workflows/") and PurePosixPath(p).suffix in {".yml", ".yaml"}:
            s = text(root, p, entries)
            if s is None:
                skipped.append(p)
            else:
                workflows[p] = workflow_observations(s, paths)
        elif p.endswith(".py") and not is_cache(p):
            s = text(root, p, entries)
            links, parsed = python_imports(s, p, paths) if s is not None else ([], False)
            if not parsed:
                skipped.append(p)
            elif links:
                imports[p] = links
    referenced = {p for links in imports.values() for p in links}
    referenced.update(p for w in workflows.values() for p in w["tracked_script_test_mentions"])
    candidates = sorted(p for p in code if p.startswith("scripts/") and p.endswith(".py") and p not in referenced)
    return {"version": "DEV_1.0.10", "head": git(root,"rev-parse","HEAD").decode().strip(),
            "basis":"INDEX_BLOBS_AND_WORKTREE_STATIC_OBSERVATIONS",
            "tracked_files":len(paths), "tracked_cache":cache,
            "workflow_count":len(workflows), "workflows":workflows,
            "python_local_import_candidates":imports, "unparsed":skipped,
            "exact_source_blob_groups":exact,"same_basename_different_blob_groups":same_names,
            "scripts_without_observed_inbound_reference":candidates,
            "deletion_authorized":False,
            "limitations":["No full YAML or shell evaluation; events, names, needs and mentions are lexical observations.",
              "Local Python imports are possible matches, not resolved runtime imports; JS dynamic imports and external callers are not covered.",
              "No inbound static reference does not establish dead code. Index blob groups may differ from uncommitted worktree content."]}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true",help="Fail if Git index tracks Python cache/bytecode; print summary only.")
    args=parser.parse_args()
    if args.check:
        cache=[p for p in tracked(ROOT) if is_cache(p)]
        if cache:
            print("DEV_ARCH_CACHE_BLOCKED", len(cache))
            return 1
        print("DEV_ARCH_CACHE_OK")
        return 0
    print(json.dumps(inventory(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
