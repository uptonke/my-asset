import copy
import json
import tempfile
import unittest
from pathlib import Path

from scripts.dev_governance_v109 import validate, validate_preservation, ROOT


class GovernanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = ".agents/skills/demo/SKILL.md"
        self.registry = {"version": 1, "skills": [{"name": "demo", "path": self.path}]}
        self.handoff = {
            "version": 2, "baseline": "a"*40,
            "workstreams": [{"id": "DEV-DEMO", "status": "PLANNED", "scope": "Synthetic",
                             "evidence": [], "next": "Review."}],
            "known_issues": [{"id": "ISSUE-DEMO", "status": "OPEN", "summary": "Synthetic",
                              "next": "Check."}],
        }
        self.write("AGENTS.md", f"[Demo]({self.path})\n")
        self.write(self.path, "---\nname: demo\ndescription: demo\n---\n# Demo\n")
        self.archive_path = "docs/development/HANDOFF_ARCHIVE.json"
        self.archive = {"version": 1, "baseline": "a"*40, "workstreams": [], "known_issues": []}
        self.write(self.archive_path, json.dumps(self.archive))
        self.save()

    def write(self, path, value):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(value, encoding="utf-8")

    def save(self):
        self.write(".agents/skills/registry.json", json.dumps(self.registry))
        self.write("docs/development/HANDOFF.json", json.dumps(self.handoff))

    def reject(self, reason):
        self.save()
        with self.assertRaisesRegex(ValueError, reason):
            validate(self.root)

    def test_real_repository_and_synthetic(self):
        self.assertGreaterEqual(validate(ROOT)[0], 10)
        self.assertEqual(validate(self.root), (1, 1, 1))

    def test_missing_link(self):
        self.write("AGENTS.md", "# no link")
        self.reject("UNINDEXED_SKILL")

    def test_extra_skill(self):
        self.write(".agents/skills/extra/SKILL.md", "# extra")
        self.reject("SKILL_INVENTORY_MISMATCH")

    def test_dangling_link(self):
        self.write("AGENTS.md", f"[Demo]({self.path})\n[Old](.agents/skills/old/SKILL.md)")
        self.reject("AGENTS_SKILL_LINK_MISMATCH")

    def test_bad_metadata(self):
        self.write(self.path, "---\nname: wrong\ndescription: demo\n---\n# Demo\n")
        self.reject("SKILL_METADATA_MISMATCH")

    def test_duplicate_and_escape(self):
        self.registry["skills"].append(dict(self.registry["skills"][0]))
        self.reject("SKILL_PATH_OR_DUPLICATE")
        self.registry["skills"].pop()
        self.registry["skills"][0]["path"] = "../outside"
        self.reject("SKILL_PATH_OR_DUPLICATE")

    def test_positive_status_requires_reference(self):
        row = self.handoff["workstreams"][0]
        row["status"] = "CI_PASS"
        self.reject("POSITIVE_WITHOUT_EVIDENCE")
        row["evidence"] = [{"target": "a"*40, "kind": "run", "id": 123}]
        self.save()
        self.assertEqual(validate(self.root), (1, 1, 1))
        row["evidence"][0]["target"] = "main"
        self.reject("INVALID_EVIDENCE_REF")

    def test_bad_handoff_and_duplicate_ids(self):
        self.handoff["workstreams"][0]["status"] = "DONE"
        self.reject("INVALID_HANDOFF_ROW")
        self.handoff["workstreams"][0]["status"] = "PLANNED"
        self.handoff["known_issues"][0]["id"] = "DEV-DEMO"
        self.reject("INVALID_HANDOFF_ROW")

    def test_public_text_boundary(self):
        row = self.handoff["workstreams"][0]
        for invalid in ("a"*241, "line\nbreak", "https://example.invalid/private",
                        "ghp_" + "A"*30, "sb_secret_" + "A"*20):
            row["scope"] = invalid
            self.reject("INVALID_HANDOFF_ROW")
        row["scope"] = "Safe summary"
        row["transcript"] = "unexpected field"
        self.reject("INVALID_HANDOFF_ROW")

    def test_duplicate_json_keys(self):
        self.write("docs/development/HANDOFF.json", '{"version":1,"version":1}')
        with self.assertRaisesRegex(ValueError, "DUPLICATE_JSON_KEY"):
            validate(self.root)

    def test_archive_required_and_cross_file_duplicate(self):
        (self.root / self.archive_path).unlink()
        self.reject("INVALID_FILE")
        archive = {"version": 1, "baseline": "b"*40, "workstreams": [], "known_issues": []}
        row = dict(self.handoff["workstreams"][0], status="CI_PASS",
                   evidence=[{"target": "b"*40, "kind": "run", "id": 123}])
        archive["workstreams"] = [row]
        path = "docs/development/HANDOFF_ARCHIVE.json"
        self.write(path, json.dumps(archive))
        self.reject("INVALID_HANDOFF_ROW")
        row["id"] = "DEV-ARCHIVED"
        self.write(path, json.dumps(archive))
        self.assertEqual(validate(self.root), (1, 1, 1))
        row["status"] = "PENDING"
        self.write(path, json.dumps(archive))
        self.reject("ARCHIVE_UNRESOLVED_WORKSTREAM")

    def test_v095_f02_downgrade_rejected(self):
        self.handoff["version"] = 1
        self.reject("HANDOFF_DOWNGRADE")
        (self.root / self.archive_path).unlink()
        self.reject("HANDOFF_DOWNGRADE")
        # Explicit historical inspection only; not the production CLI.
        self.assertEqual(validate(self.root, allow_legacy=True), (1, 1, 1))

    def test_v095_f02_preservation(self):
        old=copy.deepcopy(self.handoff)
        ref={"target":"a"*40,"kind":"run","id":123}
        done=dict(old["workstreams"][0],id="DEV-DONE",status="CI_PASS",evidence=[ref])
        old["workstreams"].append(done)
        prior_archive=copy.deepcopy(self.archive)
        prior_archive["workstreams"].append(dict(done,id="DEV-OLDER"))
        current=copy.deepcopy(old); archive=copy.deepcopy(prior_archive)
        # Valid promotion, append, and unchanged migration of previously positive row.
        current["workstreams"][0].update(status="CI_PASS",evidence=[ref])
        archive["workstreams"].append(current["workstreams"].pop())
        current["workstreams"].append(dict(done,id="DEV-NEW"))
        validate_preservation(old,prior_archive,current,archive)
        for mutation,reason in (("active","HANDOFF_RECORD_REMOVED"),("archived","HANDOFF_ARCHIVE_CHANGED"),
                                ("issue","HANDOFF_ISSUE_REMOVED"),("moved","HANDOFF_ARCHIVE_MIGRATION_CHANGED"),
                                ("downgrade","HANDOFF_DOWNGRADE"),("evidence","HANDOFF_EVIDENCE_REMOVED")):
            c=copy.deepcopy(current); a=copy.deepcopy(archive)
            if mutation=="active": c["workstreams"].pop(0)
            if mutation=="archived": a["workstreams"].pop(0)
            if mutation=="issue": c["known_issues"].clear()
            if mutation=="moved": a["workstreams"][-1]["next"]="Changed"
            if mutation=="downgrade": c["version"]=1
            if mutation=="evidence":
                a["workstreams"].pop(); c["workstreams"].append(dict(done,evidence=[]))
            with self.subTest(mutation=mutation), self.assertRaisesRegex(ValueError,reason):
                validate_preservation(old,prior_archive,c,a)
        # Moving an unresolved row cannot be disguised by a new positive status.
        c=copy.deepcopy(current); a=copy.deepcopy(archive)
        a["workstreams"].append(c["workstreams"].pop(0))
        with self.assertRaisesRegex(ValueError,"HANDOFF_ARCHIVE_MIGRATION_CHANGED"):
            validate_preservation(old,prior_archive,c,a)
        # A later already-promoted row can move unchanged relative to the PR
        # base even if it was pending at the original migration checkpoint.
        promoted=copy.deepcopy(old)
        promoted["workstreams"][0].update(status="CI_PASS",evidence=[ref])
        validate_preservation(old,prior_archive,c,a,strict_migration=False)
        validate_preservation(promoted,prior_archive,c,a)

    def test_active_cap_preserved(self):
        row = self.handoff["workstreams"][0]
        self.handoff["workstreams"] = [dict(row, id=f"DEV-{i}") for i in range(51)]
        self.reject("INVALID_ROWS:workstreams")

    def test_symlink_skill(self):
        p = self.root / self.path
        p.unlink()
        p.symlink_to(self.root / "AGENTS.md")
        self.reject("INVALID_FILE")


class PartitionedArchiveV3Tests(unittest.TestCase):
    def setUp(self):
        import hashlib
        self.hashlib = hashlib
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.skill_path = ".agents/skills/demo/SKILL.md"
        self.write("AGENTS.md", f"[Demo]({self.skill_path})\n")
        self.write(self.skill_path, "---\nname: demo\ndescription: demo\n---\n# Demo\n")
        self.write(
            ".agents/skills/registry.json",
            json.dumps({"version": 1, "skills": [{"name": "demo", "path": self.skill_path}]}),
        )
        self.ref = {"target": "a" * 40, "kind": "run", "id": 123}
        self.done_legacy = {
            "id": "DEV-LEGACY", "status": "CI_PASS", "scope": "Legacy done",
            "evidence": [self.ref], "next": "Preserved.",
        }
        self.done_q1 = {
            "id": "DEV-Q1", "status": "INTEGRATION_PASS", "scope": "Q1 done",
            "evidence": [self.ref], "next": "Sealed soon.",
        }
        self.active = {
            "version": 3,
            "baseline": "a" * 40,
            "archive_index": "docs/development/HANDOFF_ARCHIVE_INDEX.json",
            "workstreams": [{
                "id": "DEV-ACTIVE", "status": "PENDING", "scope": "In progress",
                "evidence": [], "next": "Finish.",
            }],
            "known_issues": [{
                "id": "ISSUE-DEMO", "status": "OPEN", "summary": "Synthetic",
                "next": "Track.",
            }],
        }
        self.legacy_path = "docs/development/HANDOFF_ARCHIVE.json"
        self.q1_path = "docs/development/handoff_archive/2027-q1.json"
        self.index_path = "docs/development/HANDOFF_ARCHIVE_INDEX.json"

        self.legacy = {
            "version": 1, "baseline": "a" * 40,
            "workstreams": [self.done_legacy], "known_issues": [],
        }
        self.q1 = {
            "version": 1, "baseline": "a" * 40,
            "workstreams": [self.done_q1], "known_issues": [],
        }
        self.legacy_raw = self.write_bytes(self.legacy_path, json.dumps(self.legacy).encode("utf-8"))
        self.q1_raw = self.write_bytes(self.q1_path, json.dumps(self.q1).encode("utf-8"))
        self.index = {
            "version": 1,
            "baseline": "a" * 40,
            "shards": [
                self.shard_entry(self.legacy_path, self.legacy_raw, 1, True),
                self.shard_entry(self.q1_path, self.q1_raw, 1, False),
            ],
        }
        self.save()

    def shard_entry(self, path, raw, count, sealed):
        return {
            "path": path,
            "sha256": self.hashlib.sha256(raw).hexdigest(),
            "count": count,
            "sealed": sealed,
        }

    def write(self, rel, text):
        return self.write_bytes(rel, text.encode("utf-8"))

    def write_bytes(self, rel, raw):
        dest = self.root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        return raw

    def save(self):
        self.write("docs/development/HANDOFF.json", json.dumps(self.active))
        self.write(self.index_path, json.dumps(self.index))

    def reject(self, reason):
        self.save()
        with self.assertRaisesRegex(ValueError, reason):
            validate(self.root)

    def test_valid_v3_partitioned_archive(self):
        self.assertEqual(validate(self.root), (1, 1, 1))

    def test_valid_v3_without_archive_dir_yet(self):
        # Initial PR-3 migration may register only untouched legacy HANDOFF_ARCHIVE.json.
        (self.root / self.q1_path).unlink()
        (self.root / "docs/development/handoff_archive").rmdir()
        self.index["shards"] = [self.index["shards"][0]]
        self.save()
        self.assertEqual(validate(self.root), (1, 1, 1))

    def test_bad_index_path_and_missing_legacy(self):
        self.active["archive_index"] = "docs/development/other.json"
        self.reject("INVALID_ARCHIVE_INDEX_PATH")
        self.active["archive_index"] = self.index_path
        self.index["shards"] = [self.index["shards"][1]]
        self.reject("MISSING_LEGACY_ARCHIVE_SHARD")

    def test_sha256_count_and_type_mismatches(self):
        self.index["shards"][0]["sha256"] = "0" * 64
        self.reject("SHARD_SHA256_MISMATCH")
        self.index["shards"][0]["sha256"] = self.hashlib.sha256(self.legacy_raw).hexdigest()

        # Byte mutation without updating digest must fail.
        self.write_bytes(self.legacy_path, self.legacy_raw + b"\n")
        self.reject("SHARD_SHA256_MISMATCH")
        self.write_bytes(self.legacy_path, self.legacy_raw)

        self.index["shards"][0]["count"] = 2
        self.reject("SHARD_COUNT_MISMATCH")
        self.index["shards"][0]["count"] = 51
        self.reject("INVALID_SHARD_COUNT")
        self.index["shards"][0]["count"] = True
        self.reject("INVALID_SHARD_COUNT")
        self.index["shards"][0]["count"] = 1
        self.index["shards"][0]["sealed"] = 1
        self.reject("INVALID_SHARD_SEALED")
        self.index["shards"][0]["sealed"] = True
        self.index["shards"] = []
        self.reject("INVALID_ARCHIVE_INDEX")

    def test_shard_cap_and_size_limit(self):
        self.index["shards"] = [
            {"path": f"docs/development/handoff_archive/s-{i}.json",
             "sha256": "0" * 64, "count": 0, "sealed": True}
            for i in range(101)
        ]
        self.reject("INVALID_ARCHIVE_INDEX")
        self.index["shards"] = [
            self.shard_entry(self.legacy_path, self.legacy_raw, 1, True),
            self.shard_entry(self.q1_path, self.q1_raw, 1, False),
        ]
        oversized = json.dumps(self.q1).encode("utf-8") + b" " * 65536
        self.write_bytes(self.q1_path, oversized)
        self.index["shards"][1] = self.shard_entry(self.q1_path, oversized, 1, False)
        self.reject("FILE_TOO_LARGE")

    def test_path_traversal_duplicate_unindexed_and_symlink(self):
        for bad in (
            "../HANDOFF_ARCHIVE.json",
            "docs/development/handoff_archive/../HANDOFF_ARCHIVE.json",
            "docs/development/handoff_archive/sub/a.json",
            "docs/development/handoff_archive/UPPER.json",
            "/etc/passwd",
        ):
            self.index["shards"][1]["path"] = bad
            self.reject("INVALID_SHARD_PATH")
        self.index["shards"][1]["path"] = self.legacy_path
        self.reject("DUPLICATE_SHARD_PATH")
        self.index["shards"][1]["path"] = self.q1_path

        # Unindexed file inside handoff_archive/ must fail closed.
        extra = self.root / "docs/development/handoff_archive/unindexed.json"
        extra.write_text("{}", encoding="utf-8")
        self.reject("UNINDEXED_ARCHIVE_SHARD")
        extra.unlink()

        # Symlink shard must fail closed.
        target = self.root / self.q1_path
        target.unlink()
        target.symlink_to(self.root / self.legacy_path)
        self.reject("INVALID_FILE")
        target.unlink()
        self.write_bytes(self.q1_path, self.q1_raw)

        # Symlink archive directory must fail closed.
        arch_dir = self.root / "docs/development/handoff_archive"
        real_dir = self.root / "real_archive_dir"
        arch_dir.rename(real_dir)
        arch_dir.symlink_to(real_dir)
        self.reject("INVALID_ARCHIVE_DIR")

    def test_cross_shard_duplicates_and_unresolved_rows(self):
        # Duplicate ID across two shards.
        dup_q1 = dict(self.q1, workstreams=[dict(self.done_legacy)])
        raw = self.write_bytes(self.q1_path, json.dumps(dup_q1).encode("utf-8"))
        self.index["shards"][1] = self.shard_entry(self.q1_path, raw, 1, False)
        self.reject("INVALID_HANDOFF_ROW")

        # Duplicate ID across active + shard.
        self.write_bytes(self.q1_path, self.q1_raw)
        self.index["shards"][1] = self.shard_entry(self.q1_path, self.q1_raw, 1, False)
        self.active["workstreams"][0]["id"] = "DEV-Q1"
        self.reject("INVALID_HANDOFF_ROW")
        self.active["workstreams"][0]["id"] = "DEV-ACTIVE"

        # Non-POSITIVE row in shard.
        bad_status = dict(self.q1, workstreams=[dict(self.done_q1, status="PENDING")])
        raw = self.write_bytes(self.q1_path, json.dumps(bad_status).encode("utf-8"))
        self.index["shards"][1] = self.shard_entry(self.q1_path, raw, 1, False)
        self.reject("ARCHIVE_UNRESOLVED_WORKSTREAM")

        # Non-empty known_issues in shard.
        bad_issues = dict(self.q1, known_issues=[{"id": "I-1", "status": "OPEN", "summary": "x", "next": "y"}])
        raw = self.write_bytes(self.q1_path, json.dumps(bad_issues).encode("utf-8"))
        self.index["shards"][1] = self.shard_entry(self.q1_path, raw, 1, False)
        self.reject("INVALID_HANDOFF_ARCHIVE")

    def test_v3_preservation_sealed_immutability_and_git_snapshot(self):
        from scripts.dev_governance_v109 import git_snapshot, validate_preservation_v3
        import subprocess

        # Set up disposable git repo for real V2 -> V3 -> sealed/unsealed transition checks.
        repo = self.root / "gitrepo"
        repo.mkdir()
        def git(*args):
            return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()
        def put(rel, obj_or_bytes):
            p = repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            raw = obj_or_bytes if isinstance(obj_or_bytes, bytes) else (json.dumps(obj_or_bytes) + "\n").encode("utf-8")
            p.write_bytes(raw)
            return raw

        git("init", "-q", "-b", "main")
        git("config", "user.name", "Synthetic")
        git("config", "user.email", "synthetic@example.invalid")

        # Commit 1: V2 base
        v2_active = {
            "version": 2, "baseline": "a" * 40,
            "workstreams": [
                {"id": "DEV-WAIT", "status": "PENDING", "scope": "Wait", "evidence": [], "next": "Do."},
                self.done_q1,
            ],
            "known_issues": [{"id": "ISSUE-1", "status": "OPEN", "summary": "Open", "next": "Fix."}],
        }
        legacy_raw = put(self.legacy_path, self.legacy)
        put("docs/development/HANDOFF.json", v2_active)
        git("add", ".")
        git("commit", "-qm", "v2 base")
        v2_sha = git("rev-parse", "HEAD")

        # Commit 2: V2 -> V3 migration (legacy untouched & sealed; DEV-Q1 moved verbatim into unsealed 2027-q1)
        q1_raw = put(self.q1_path, self.q1)
        v3_active = {
            "version": 3, "baseline": v2_sha,
            "archive_index": self.index_path,
            "workstreams": [v2_active["workstreams"][0]],
            "known_issues": v2_active["known_issues"],
        }
        v3_index = {
            "version": 1, "baseline": v2_sha,
            "shards": [
                self.shard_entry(self.legacy_path, legacy_raw, 1, True),
                self.shard_entry(self.q1_path, q1_raw, 1, False),
            ],
        }
        put("docs/development/HANDOFF.json", v3_active)
        put(self.index_path, v3_index)
        git("add", ".")
        git("commit", "-qm", "v3 migrate")
        v3_sha = git("rev-parse", "HEAD")

        old_v2, old_v2_idx, old_v2_shards = git_snapshot(repo, v2_sha)
        cur_v3, cur_v3_idx, cur_v3_shards = git_snapshot(repo, v3_sha)
        validate_preservation_v3(old_v2, old_v2_idx, old_v2_shards, cur_v3, cur_v3_idx, cur_v3_shards)

        # Valid append + seal of unsealed shard.
        new_done = {"id": "DEV-Q1B", "status": "CI_PASS", "scope": "Done", "evidence": [self.ref], "next": "Ok."}
        sealed_q1 = dict(self.q1, workstreams=[self.done_q1, new_done])
        sealed_q1_raw = (json.dumps(sealed_q1) + "\n").encode("utf-8")
        next_idx = copy.deepcopy(cur_v3_idx)
        next_idx["shards"][1] = self.shard_entry(self.q1_path, sealed_q1_raw, 2, True)
        next_shards = dict(cur_v3_shards, **{self.q1_path: sealed_q1})
        next_active = copy.deepcopy(cur_v3)
        next_active["workstreams"].append(new_done)
        validate_preservation_v3(cur_v3, cur_v3_idx, cur_v3_shards, next_active, next_idx, next_shards)

        # Negative preservation cases against V3 base:
        # 1. Downgrade V3 -> V2
        v2_down = dict(cur_v3, version=2)
        v2_down.pop("archive_index")
        with self.assertRaisesRegex(ValueError, "HANDOFF_DOWNGRADE"):
            validate_preservation_v3(cur_v3, cur_v3_idx, cur_v3_shards, v2_down, None, {self.legacy_path: self.legacy})

        # 2. Unseal a sealed shard
        unsealed = copy.deepcopy(cur_v3_idx)
        unsealed["shards"][0]["sealed"] = False
        with self.assertRaisesRegex(ValueError, "HANDOFF_SEALED_SHARD_CHANGED"):
            validate_preservation_v3(cur_v3, cur_v3_idx, cur_v3_shards, cur_v3, unsealed, cur_v3_shards)

        # 3. Mutate sealed shard digest & bytes
        mutated_idx = copy.deepcopy(cur_v3_idx)
        mutated_idx["shards"][0]["sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "HANDOFF_SEALED_SHARD_CHANGED"):
            validate_preservation_v3(cur_v3, cur_v3_idx, cur_v3_shards, cur_v3, mutated_idx, cur_v3_shards)

        # 4. Remove a shard
        dropped_idx = copy.deepcopy(cur_v3_idx)
        dropped_idx["shards"].pop()
        dropped_shards = {self.legacy_path: cur_v3_shards[self.legacy_path]}
        with self.assertRaisesRegex(ValueError, "HANDOFF_SHARD_REMOVED"):
            validate_preservation_v3(cur_v3, cur_v3_idx, cur_v3_shards, cur_v3, dropped_idx, dropped_shards)

        # 5. Modify existing row inside unsealed shard
        edited_q1 = dict(self.q1, workstreams=[dict(self.done_q1, next="Mutated.")])
        edited_raw = (json.dumps(edited_q1) + "\n").encode("utf-8")
        edited_idx = copy.deepcopy(cur_v3_idx)
        edited_idx["shards"][1] = self.shard_entry(self.q1_path, edited_raw, 1, False)
        edited_shards = dict(cur_v3_shards, **{self.q1_path: edited_q1})
        with self.assertRaisesRegex(ValueError, "HANDOFF_ARCHIVE_CHANGED"):
            validate_preservation_v3(cur_v3, cur_v3_idx, cur_v3_shards, cur_v3, edited_idx, edited_shards)

        # 6. Move row from unsealed shard to a different shard
        other_path = "docs/development/handoff_archive/2027-q2.json"
        empty_q1 = dict(self.q1, workstreams=[])
        moved_q2 = dict(self.q1, workstreams=[self.done_q1])
        empty_raw = (json.dumps(empty_q1) + "\n").encode("utf-8")
        moved_raw = (json.dumps(moved_q2) + "\n").encode("utf-8")
        moved_idx = copy.deepcopy(cur_v3_idx)
        moved_idx["shards"][1] = self.shard_entry(self.q1_path, empty_raw, 0, False)
        moved_idx["shards"].append(self.shard_entry(other_path, moved_raw, 1, False))
        moved_shards = {self.legacy_path: cur_v3_shards[self.legacy_path], self.q1_path: empty_q1, other_path: moved_q2}
        with self.assertRaisesRegex(ValueError, "HANDOFF_ARCHIVE_CHANGED"):
            validate_preservation_v3(cur_v3, cur_v3_idx, cur_v3_shards, cur_v3, moved_idx, moved_shards)

        # 7. Move PENDING row disguised as CI_PASS into unsealed shard (strict_migration=True)
        disguised_row = dict(v2_active["workstreams"][0], status="CI_PASS", evidence=[self.ref])
        disguised_q1 = dict(self.q1, workstreams=[self.done_q1, disguised_row])
        disguised_raw = (json.dumps(disguised_q1) + "\n").encode("utf-8")
        disguised_idx = copy.deepcopy(cur_v3_idx)
        disguised_idx["shards"][1] = self.shard_entry(self.q1_path, disguised_raw, 2, False)
        disguised_shards = dict(cur_v3_shards, **{self.q1_path: disguised_q1})
        disguised_active = dict(cur_v3, workstreams=[])
        with self.assertRaisesRegex(ValueError, "HANDOFF_ARCHIVE_MIGRATION_CHANGED"):
            validate_preservation_v3(
                old_v2, old_v2_idx, old_v2_shards,
                disguised_active, disguised_idx, disguised_shards,
                strict_migration=True,
            )

        # 8. Drop evidence ref from retained active row
        ev_row = dict(v2_active["workstreams"][0], status="CI_PASS", evidence=[self.ref])
        ev_old = dict(cur_v3, workstreams=[ev_row])
        ev_active = dict(cur_v3, workstreams=[dict(ev_row, evidence=[])])
        with self.assertRaisesRegex(ValueError, "HANDOFF_EVIDENCE_REMOVED"):
            validate_preservation_v3(ev_old, cur_v3_idx, cur_v3_shards, ev_active, cur_v3_idx, cur_v3_shards)

        # 9. Symlink shard in git base history rejected by git_snapshot
        sym_shard = repo / self.q1_path
        sym_shard.unlink()
        sym_shard.symlink_to("../HANDOFF_ARCHIVE.json")
        git("add", self.q1_path)
        git("commit", "-qm", "bad symlink shard")
        bad_sym_sha = git("rev-parse", "HEAD")
        with self.assertRaisesRegex(ValueError, "INVALID_BASE_FILE_MODE"):
            git_snapshot(repo, bad_sym_sha)


if __name__ == "__main__":
    unittest.main()
