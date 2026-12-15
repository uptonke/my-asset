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


if __name__ == "__main__":
    unittest.main()
