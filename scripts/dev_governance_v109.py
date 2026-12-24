"""Offline structural DEV governance. No network, publication or authorization."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# First merged V2 snapshot; required minimum retention baseline, not authority.
MIGRATION_BASE = "94ace2cfd9714204c96dc659a810fb9d4d874ee8"
ACTIVE = "docs/development/HANDOFF.json"
ARCHIVE = "docs/development/HANDOFF_ARCHIVE.json"
ARCHIVE_INDEX = "docs/development/HANDOFF_ARCHIVE_INDEX.json"
ARCHIVE_DIR = "docs/development/handoff_archive"
MAX_BYTES = 65536
MAX_SHARDS = 100
SHARD_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,31}\.json")
SHA256 = re.compile(r"[0-9a-f]{64}")
NAME = re.compile(r"[a-z][a-z0-9-]{0,63}")
ID = re.compile(r"[A-Z][A-Z0-9-]{0,63}")
SHA = re.compile(r"[0-9a-f]{40}")
STATUS = {"PLANNED", "IMPLEMENTED", "PENDING", "BLOCKED", "CI_PASS",
          "INTEGRATION_PASS", "PRODUCTION_PASS", "ACCEPTED_EXCEPTION"}
POSITIVE = {"CI_PASS", "INTEGRATION_PASS", "PRODUCTION_PASS", "ACCEPTED_EXCEPTION"}
# Narrow obvious token-pattern screening, not a complete secret detector.
SENSITIVE = re.compile(r"(?i)(-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|sb_secret_[A-Za-z0-9_-]{12,}|bearer\s+[A-Za-z0-9._-]{20,})")


def require(ok, code):
    if not ok:
        raise ValueError(code)


def exact(obj, keys):
    return isinstance(obj, dict) and set(obj) == set(keys.split())


def matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def short(value):
    return (isinstance(value, str) and 0 < len(value.strip()) <= 240
            and len(value) <= 240 and not any(ord(c) < 32 for c in value)
            and not SENSITIVE.search(value) and "://" not in value)


def read_bytes(root, rel):
    p = root / rel
    require(not p.is_symlink() and p.is_file() and p.resolve().is_relative_to(root),
            "INVALID_FILE:" + rel)
    require(p.stat().st_size <= MAX_BYTES, "FILE_TOO_LARGE:" + rel)
    return p.read_bytes()


def read(root, rel):
    return read_bytes(root, rel).decode("utf-8")


def parse_json(raw):
    def pairs(items):
        obj = {}
        for k, v in items:
            require(k not in obj, "DUPLICATE_JSON_KEY")
            obj[k] = v
        return obj
    return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs)


def load(root, rel):
    return parse_json(read_bytes(root, rel))


def is_valid_shard_path(path):
    if not isinstance(path, str):
        return False
    if path == ARCHIVE:
        return True
    prefix = ARCHIVE_DIR + "/"
    return path.startswith(prefix) and matches(SHARD_NAME, path[len(prefix):])


def validate_archive_obj(obj):
    require(exact(obj, "version baseline workstreams known_issues")
            and type(obj["version"]) is int and obj["version"] == 1
            and matches(SHA, obj["baseline"])
            and obj["known_issues"] == [], "INVALID_HANDOFF_ARCHIVE")


def validate_index_structure(index):
    require(exact(index, "version baseline shards")
            and type(index["version"]) is int and index["version"] == 1
            and matches(SHA, index["baseline"])
            and isinstance(index["shards"], list)
            and 0 < len(index["shards"]) <= MAX_SHARDS, "INVALID_ARCHIVE_INDEX")
    seen = set()
    for entry in index["shards"]:
        require(exact(entry, "path sha256 count sealed"), "INVALID_ARCHIVE_INDEX")
        path = entry["path"]
        require(is_valid_shard_path(path), "INVALID_SHARD_PATH")
        require(path not in seen, "DUPLICATE_SHARD_PATH")
        seen.add(path)
        require(matches(SHA256, entry["sha256"]), "INVALID_SHARD_SHA256")
        require(type(entry["count"]) is int and 0 <= entry["count"] <= 50, "INVALID_SHARD_COUNT")
        require(type(entry["sealed"]) is bool, "INVALID_SHARD_SEALED")
    return seen


def validate_archive_index(root):
    index = load(root, ARCHIVE_INDEX)
    seen = validate_index_structure(index)
    if (root / ARCHIVE).exists() or (root / ARCHIVE).is_symlink():
        require(ARCHIVE in seen, "MISSING_LEGACY_ARCHIVE_SHARD")
    shards = {}
    for entry in index["shards"]:
        path = entry["path"]
        raw = read_bytes(root, path)
        require(hashlib.sha256(raw).hexdigest() == entry["sha256"], "SHARD_SHA256_MISMATCH")
        obj = parse_json(raw)
        validate_archive_obj(obj)
        require(isinstance(obj["workstreams"], list) and len(obj["workstreams"]) == entry["count"],
                "SHARD_COUNT_MISMATCH")
        shards[path] = obj
    archive_dir = root / ARCHIVE_DIR
    require(not archive_dir.is_symlink(), "INVALID_ARCHIVE_DIR")
    if archive_dir.exists():
        require(archive_dir.is_dir() and archive_dir.resolve().is_relative_to(root),
                "INVALID_ARCHIVE_DIR")
        for child in sorted(archive_dir.iterdir()):
            require(not child.is_symlink() and child.is_file(), "INVALID_ARCHIVE_DIR")
            rel = child.relative_to(root).as_posix()
            require(rel in seen, "UNINDEXED_ARCHIVE_SHARD:" + rel)
    return index, shards


def validate_registry(root):
    reg = load(root, ".agents/skills/registry.json")
    require(exact(reg, "version skills") and type(reg["version"]) is int
            and reg["version"] == 1 and isinstance(reg["skills"], list)
            and 0 < len(reg["skills"]) <= 100, "INVALID_REGISTRY")
    agents = read(root, "AGENTS.md")
    paths = set()
    names = set()
    for row in reg["skills"]:
        require(exact(row, "name path") and matches(NAME, row["name"]), "INVALID_SKILL")
        name = row["name"]
        path = f".agents/skills/{name}/SKILL.md"
        require(row["path"] == path and name not in names, "SKILL_PATH_OR_DUPLICATE")
        names.add(name)
        paths.add(path)
        require(f"]({path})" in agents, "UNINDEXED_SKILL:" + name)
        text = read(root, path)
        parts = text.split("---\n", 2)
        require(len(parts) == 3 and parts[0] == "", "MISSING_FRONTMATTER:" + name)
        fields = {}
        for line in parts[1].splitlines():
            key, sep, val = line.partition(":")
            require(bool(sep) and key not in fields, "INVALID_FRONTMATTER:" + name)
            fields[key] = val.strip()
        require(fields.get("name") == name and bool(fields.get("description"))
                and bool(parts[2].strip()), "SKILL_METADATA_MISMATCH:" + name)
    discovered = {p.relative_to(root).as_posix() for p in (root / ".agents/skills").rglob("SKILL.md")}
    require(discovered == paths, "SKILL_INVENTORY_MISMATCH")
    linked = set(re.findall(r"\]\((\.agents/skills/[^)\s]+/SKILL\.md)\)", agents))
    require(linked == paths, "AGENTS_SKILL_LINK_MISMATCH")
    return len(paths)


def validate_handoff(root, *, allow_legacy=False):
    h = load(root, ACTIVE)
    require(isinstance(h, dict) and type(h.get("version")) is int
            and h["version"] in (1, 2, 3), "INVALID_HANDOFF")
    version = h["version"]
    if version == 3:
        require(exact(h, "version baseline archive_index workstreams known_issues")
                and matches(SHA, h["baseline"]), "INVALID_HANDOFF")
        require(h["archive_index"] == ARCHIVE_INDEX, "INVALID_ARCHIVE_INDEX_PATH")
        ids = set()
        active_counts = (len(h["workstreams"]) if isinstance(h["workstreams"], list) else 0,
                         len(h["known_issues"]) if isinstance(h["known_issues"], list) else 0)
        validate_handoff_rows(h, ids)
        index, shards = validate_archive_index(root)
        for entry in index["shards"]:
            shard = shards[entry["path"]]
            validate_handoff_rows(shard, ids)
            require(all(row["status"] in POSITIVE for row in shard["workstreams"]),
                    "ARCHIVE_UNRESOLVED_WORKSTREAM")
        return active_counts
    require(exact(h, "version baseline workstreams known_issues")
            and matches(SHA, h["baseline"]), "INVALID_HANDOFF")
    require(version == 2 or allow_legacy, "HANDOFF_DOWNGRADE")
    ids = set()
    active_counts = (len(h["workstreams"]) if isinstance(h["workstreams"], list) else 0,
                     len(h["known_issues"]) if isinstance(h["known_issues"], list) else 0)
    validate_handoff_rows(h, ids)
    if version == 2:
        archive = load(root, ARCHIVE)
        validate_archive_obj(archive)
        validate_handoff_rows(archive, ids)
        require(all(row["status"] in POSITIVE for row in archive["workstreams"]),
                "ARCHIVE_UNRESOLVED_WORKSTREAM")
    return active_counts


def validate_handoff_rows(h, ids):
    for key, fields, statuses, text_key in (
        ("workstreams", "id status scope evidence next", STATUS, "scope"),
        ("known_issues", "id status summary next", {"OPEN", "UNVERIFIED", "RESOLVED"}, "summary"),
    ):
        rows = h[key]
        require(isinstance(rows, list) and len(rows) <= 50, "INVALID_ROWS:" + key)
        for row in rows:
            require(exact(row, fields) and matches(ID, row["id"])
                    and row["id"] not in ids and isinstance(row["status"], str)
                    and row["status"] in statuses and short(row[text_key])
                    and short(row["next"]), "INVALID_HANDOFF_ROW:" + key)
            ids.add(row["id"])
            if key == "workstreams":
                e = row["evidence"]
                require(isinstance(e, list) and len(e) <= 10, "INVALID_EVIDENCE")
                require(row["status"] not in POSITIVE or bool(e), "POSITIVE_WITHOUT_EVIDENCE")
                refs = set()
                for r in e:
                    require(exact(r, "target kind id") and matches(SHA, r["target"])
                            and r["kind"] in ("run", "pr") and type(r["id"]) is int
                            and 0 < r["id"] < 10**16, "INVALID_EVIDENCE_REF")
                    ref = (r["target"], r["kind"], r["id"])
                    require(ref not in refs, "DUPLICATE_EVIDENCE")
                    refs.add(ref)


def validate_preservation_v3(old, old_index, old_shards, current, current_index, current_shards,
                             *, strict_migration=True):
    """Compare structurally validated V2/V3 snapshots; sealed shards are byte-immutable."""
    old_ver = old["version"]
    cur_ver = current["version"]
    require(cur_ver in (2, 3), "HANDOFF_DOWNGRADE")
    require(not (old_ver == 3 and cur_ver < 3), "HANDOFF_DOWNGRADE")
    active = {r["id"]: r for r in current["workstreams"]}
    issues = {r["id"] for r in current["known_issues"]}
    archived_all = {}
    for shard in current_shards.values():
        for r in shard["workstreams"]:
            require(r["id"] not in archived_all, "DUPLICATE_ARCHIVE_ID")
            archived_all[r["id"]] = r
    for row in old["workstreams"]:
        key = row["id"]
        require(key in active or key in archived_all, "HANDOFF_RECORD_REMOVED")
        if key in archived_all and strict_migration:
            require(row["status"] in POSITIVE and archived_all[key] == row,
                    "HANDOFF_ARCHIVE_MIGRATION_CHANGED")
        retained = archived_all[key] if key in archived_all else active[key]
        require(all(ref in retained["evidence"] for ref in row["evidence"]),
                "HANDOFF_EVIDENCE_REMOVED")
    if old_index is None:
        legacy_old = old_shards[ARCHIVE]
        if cur_ver == 3:
            require(ARCHIVE in current_shards, "HANDOFF_SHARD_REMOVED")
            legacy_cur = {r["id"]: r for r in current_shards[ARCHIVE]["workstreams"]}
            for row in legacy_old["workstreams"]:
                require(legacy_cur.get(row["id"]) == row, "HANDOFF_ARCHIVE_CHANGED")
        else:
            for row in legacy_old["workstreams"]:
                require(archived_all.get(row["id"]) == row, "HANDOFF_ARCHIVE_CHANGED")
    else:
        cur_entries = {e["path"]: e for e in current_index["shards"]}
        for old_entry in old_index["shards"]:
            path = old_entry["path"]
            require(path in cur_entries, "HANDOFF_SHARD_REMOVED")
            cur_entry = cur_entries[path]
            if old_entry["sealed"]:
                require(cur_entry == old_entry, "HANDOFF_SEALED_SHARD_CHANGED")
            cur_rows = {r["id"]: r for r in current_shards[path]["workstreams"]}
            for row in old_shards[path]["workstreams"]:
                require(cur_rows.get(row["id"]) == row, "HANDOFF_ARCHIVE_CHANGED")
    require(all(row["id"] in issues for row in old["known_issues"]),
            "HANDOFF_ISSUE_REMOVED")


def validate_preservation(old, old_archive, current, current_archive, *, strict_migration=True):
    """Compare structurally validated V2 snapshots; archived rows are immutable."""
    validate_preservation_v3(
        old, None, {ARCHIVE: old_archive},
        current, None, {ARCHIVE: current_archive},
        strict_migration=strict_migration,
    )


def git_show_regular_bytes(root, sha, path):
    tree_line = subprocess.run(
        ["git", "ls-tree", sha, "--", path],
        cwd=root, check=True, capture_output=True, text=True,
    ).stdout.strip()
    require(bool(tree_line), "MISSING_BASE_FILE:" + path)
    mode = tree_line.split(None, 1)[0]
    require(mode in ("100644", "100755"), "INVALID_BASE_FILE_MODE:" + path)
    raw = subprocess.run(["git", "show", f"{sha}:{path}"], cwd=root,
                         check=True, capture_output=True).stdout
    require(len(raw) <= MAX_BYTES, "BASE_FILE_TOO_LARGE")
    return raw


def git_snapshot(root, sha):
    require(matches(SHA, sha), "INVALID_BASE_SHA")
    subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"],
                   cwd=root, check=True, capture_output=True)
    old = parse_json(git_show_regular_bytes(root, sha, ACTIVE))
    version = old.get("version") if isinstance(old, dict) else None
    if version == 2:
        archive = parse_json(git_show_regular_bytes(root, sha, ARCHIVE))
        validate_archive_obj(archive)
        return old, None, {ARCHIVE: archive}
    if version == 3:
        require(old.get("archive_index") == ARCHIVE_INDEX, "INVALID_ARCHIVE_INDEX_PATH")
        index = parse_json(git_show_regular_bytes(root, sha, ARCHIVE_INDEX))
        validate_index_structure(index)
        shards = {}
        for entry in index["shards"]:
            path = entry["path"]
            raw = git_show_regular_bytes(root, sha, path)
            require(hashlib.sha256(raw).hexdigest() == entry["sha256"], "SHARD_SHA256_MISMATCH")
            obj = parse_json(raw)
            validate_archive_obj(obj)
            require(isinstance(obj["workstreams"], list) and len(obj["workstreams"]) == entry["count"],
                    "SHARD_COUNT_MISMATCH")
            shards[path] = obj
        return old, index, shards
    raise ValueError("BASE_HANDOFF_VERSION")


def validate_git_preservation(root=ROOT):
    """Offline CI check: pinned migration baseline plus actual PR base."""
    bases = {MIGRATION_BASE: False}
    if os.environ.get("GITHUB_EVENT_NAME") == "pull_request":
        with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
            event = json.load(f)
        require(event["pull_request"]["base"]["ref"] == "main", "INVALID_PR_BASE")
        bases[event["pull_request"]["base"]["sha"]] = True
    elif os.environ.get("GITHUB_ACTIONS") == "true":
        require(os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch",
                "UNSUPPORTED_GOVERNANCE_EVENT")
    current = load(root, ACTIVE)
    if current["version"] == 3:
        current_index, current_shards = validate_archive_index(root)
    else:
        current_index, current_shards = None, {ARCHIVE: load(root, ARCHIVE)}
    for base, strict in sorted(bases.items()):
        old, old_index, old_shards = git_snapshot(root, base)
        validate_preservation_v3(
            old, old_index, old_shards,
            current, current_index, current_shards,
            strict_migration=strict,
        )
    return len(bases)


def validate(root=ROOT, *, allow_legacy=False):
    root = Path(root).resolve(strict=True)
    return validate_registry(root), *validate_handoff(root, allow_legacy=allow_legacy)


def main():
    try:
        skills, workstreams, issues = validate()
        bases = validate_git_preservation()
    except (ValueError, OSError, TypeError, KeyError, subprocess.CalledProcessError) as exc:
        # Do not print arbitrary source text or exception values from malformed inputs.
        print("DEV_GOVERNANCE_BLOCKED", type(exc).__name__)
        return 1
    print(f"DEV_GOVERNANCE_OK skills={skills} workstreams={workstreams} issues={issues} preservation_bases={bases}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
