"""Offline structural DEV governance. No network, publication or authorization."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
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


def read(root, rel):
    p = root / rel
    require(not p.is_symlink() and p.is_file() and p.resolve().is_relative_to(root),
            "INVALID_FILE:" + rel)
    require(p.stat().st_size <= 65536, "FILE_TOO_LARGE:" + rel)
    return p.read_text(encoding="utf-8")


def load(root, rel):
    def pairs(items):
        obj = {}
        for k, v in items:
            require(k not in obj, "DUPLICATE_JSON_KEY")
            obj[k] = v
        return obj
    return json.loads(read(root, rel), object_pairs_hook=pairs)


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


def validate_handoff(root):
    h = load(root, "docs/development/HANDOFF.json")
    require(exact(h, "version baseline workstreams known_issues")
            and type(h["version"]) is int and h["version"] in (1, 2)
            and matches(SHA, h["baseline"]), "INVALID_HANDOFF")
    ids = set()
    active_counts = (len(h["workstreams"]) if isinstance(h["workstreams"], list) else 0,
                     len(h["known_issues"]) if isinstance(h["known_issues"], list) else 0)
    validate_handoff_rows(h, ids)
    if h["version"] == 2:
        archive = load(root, "docs/development/HANDOFF_ARCHIVE.json")
        require(exact(archive, "version baseline workstreams known_issues")
                and type(archive["version"]) is int and archive["version"] == 1
                and matches(SHA, archive["baseline"])
                and archive["known_issues"] == [], "INVALID_HANDOFF_ARCHIVE")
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


def validate(root=ROOT):
    root = Path(root).resolve(strict=True)
    return validate_registry(root), *validate_handoff(root)


def main():
    try:
        skills, workstreams, issues = validate()
    except (ValueError, OSError, TypeError) as exc:
        # Do not print arbitrary source text or exception values from malformed inputs.
        print("DEV_GOVERNANCE_BLOCKED", type(exc).__name__)
        return 1
    print(f"DEV_GOVERNANCE_OK skills={skills} workstreams={workstreams} issues={issues}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
