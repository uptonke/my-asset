"""Offline unit and negative-control tests for AOS Research Skill Registry V1."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from aos.dual_research_agent import ROLE_TOOLS
from aos.provider_contract import ContractError
from aos.research_skill_registry import (
    CATALOG_VERSION,
    RECEIPT_VERSION,
    build_skill_receipt,
    catalog_digest,
    check_baseline_role_compatibility,
    load_catalog,
    resolve_skill,
    validate_catalog,
    validate_skill_receipt,
)
from aos.safe_function_calling import digest


def _recompute_skill_digest(skill):
    body = {k: v for k, v in skill.items() if k != "digest"}
    skill["digest"] = digest(body)
    return skill


class ResearchSkillRegistryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        self.catalog = load_catalog()

    def _fresh_catalog(self):
        return deepcopy(self.catalog)

    def test_default_catalog_metadata_and_no_authority_flags(self):
        self.assertEqual(self.catalog["version"], CATALOG_VERSION)
        self.assertEqual(self.catalog["mode"], "OFFLINE_READ_ONLY")
        for flag in (
            "execution_permission",
            "ledger_write_permission",
            "live_call_authorized",
            "remote_loading_allowed",
        ):
            self.assertIs(self.catalog[flag], False)
        ids = {s["skill_id"] for s in self.catalog["skills"]}
        self.assertEqual(
            ids,
            {
                "portfolio_snapshot_check",
                "tracking_error_recompute_26w",
                "financial_recompute_52w",
                "twse_public_monitor_brief",
            },
        )
        # Ensure caller mutation cannot corrupt subsequent loads.
        mutated = load_catalog()
        mutated["skills"].clear()
        self.assertEqual(len(load_catalog()["skills"]), 4)

    def test_baseline_role_tools_compatibility_zero_widening(self):
        report = check_baseline_role_compatibility(self.catalog)
        self.assertEqual(report["status"], "COMPATIBLE")
        for role, allowed in ROLE_TOOLS.items():
            for skill in self.catalog["skills"]:
                if role in skill["permitted_roles"]:
                    self.assertTrue(set(skill["allowed_tools"]) <= set(allowed))

    def test_resolve_skill_with_pins_and_deterministic_dependency_order(self):
        pin = catalog_digest()
        entry = resolve_skill(
            "financial_recompute_52w",
            role="AUDITOR",
            expected_catalog_sha256=pin,
        )
        self.assertEqual(entry["skill"]["skill_id"], "financial_recompute_52w")
        self.assertEqual(entry["catalog_sha256"], pin)
        self.assertEqual(
            entry["resolution_order"],
            ["portfolio_snapshot_check", "financial_recompute_52w"],
        )
        self.assertIs(entry["manifest_grants_authority"], False)
        self.assertIs(entry["execution_permission"], False)
        self.assertIs(entry["ledger_write_permission"], False)
        self.assertIs(entry["live_call_authorized"], False)

        # Skill digest pin enforcement.
        skill_pin = entry["skill"]["digest"]
        resolve_skill("financial_recompute_52w", role="AUDITOR", expected_skill_sha256=skill_pin)
        with self.assertRaisesRegex(ContractError, "SKILL_DIGEST_MISMATCH"):
            resolve_skill("financial_recompute_52w", role="AUDITOR", expected_skill_sha256="0" * 64)
        with self.assertRaisesRegex(ContractError, "CATALOG_DIGEST_MISMATCH"):
            resolve_skill("financial_recompute_52w", role="AUDITOR", expected_catalog_sha256="0" * 64)

    def test_cross_role_denials(self):
        cases = [
            ("financial_recompute_52w", "CIO"),
            ("financial_recompute_52w", "CRO"),
            ("tracking_error_recompute_26w", "CIO"),
            ("portfolio_snapshot_check", "PUBLIC_MONITOR"),
            ("twse_public_monitor_brief", "CIO"),
            ("twse_public_monitor_brief", "AUDITOR"),
            ("portfolio_snapshot_check", "UNKNOWN_ROLE"),
        ]
        for skill_id, role in cases:
            with self.subTest(skill_id=skill_id, role=role):
                with self.assertRaisesRegex(ContractError, "CROSS_ROLE_DENIED|ROLE_INVALID"):
                    resolve_skill(skill_id, role=role)

    def test_catalog_rejects_structural_and_security_violations(self):
        # Duplicate skill ID.
        dup = self._fresh_catalog()
        dup["skills"].append(deepcopy(dup["skills"][0]))
        with self.assertRaisesRegex(ContractError, "SKILL_DUPLICATE"):
            validate_catalog(dup, root=self.root)

        # Unknown top-level and skill fields.
        extra_top = self._fresh_catalog()
        extra_top["remote_url"] = "https://example.invalid/skill.json"
        with self.assertRaisesRegex(ContractError, "SKILL_CATALOG_FIELDS"):
            validate_catalog(extra_top, root=self.root)

        extra_skill = self._fresh_catalog()
        extra_skill["skills"][0]["exec"] = "rm -rf /"
        _recompute_skill_digest(extra_skill["skills"][0])
        with self.assertRaisesRegex(ContractError, "SKILL_FIELDS"):
            validate_catalog(extra_skill, root=self.root)

        # Tampered skill digest.
        tampered = self._fresh_catalog()
        tampered["skills"][0]["description"] += " tampered"
        with self.assertRaisesRegex(ContractError, "SKILL_DIGEST_MISMATCH"):
            validate_catalog(tampered, root=self.root)

        # Invalid SemVer.
        bad_ver = self._fresh_catalog()
        bad_ver["skills"][0]["version"] = "v1.0"
        _recompute_skill_digest(bad_ver["skills"][0])
        with self.assertRaisesRegex(ContractError, "SKILL_VERSION"):
            validate_catalog(bad_ver, root=self.root)

        # Unregistered and UNBOUND tools.
        for bad_tool in ("arbitrary_shell", "simulate_scenarios", "check_statistical_eligibility"):
            with self.subTest(tool=bad_tool):
                bad = self._fresh_catalog()
                bad["skills"][0]["allowed_tools"] = [bad_tool]
                _recompute_skill_digest(bad["skills"][0])
                with self.assertRaisesRegex(ContractError, "SKILL_TOOL_NOT_ALLOWED"):
                    validate_catalog(bad, root=self.root)

        # Cyclic and missing dependencies.
        cycle = self._fresh_catalog()
        cycle["skills"][0]["depends_on"] = ["financial_recompute_52w"]
        _recompute_skill_digest(cycle["skills"][0])
        with self.assertRaisesRegex(ContractError, "SKILL_CYCLE"):
            validate_catalog(cycle, root=self.root)

        missing_dep = self._fresh_catalog()
        missing_dep["skills"][0]["depends_on"] = ["nonexistent_skill"]
        _recompute_skill_digest(missing_dep["skills"][0])
        with self.assertRaisesRegex(ContractError, "SKILL_DEPENDENCY"):
            validate_catalog(missing_dep, root=self.root)

        # Path traversal, absolute path, URL scheme, and symlink in schema_ref.
        for bad_ref in ("../AGENTS.md", "/etc/passwd", "https://example.invalid/s.json", "aos\\bad.py"):
            with self.subTest(schema_ref=bad_ref):
                bad = self._fresh_catalog()
                bad["skills"][0]["input_schema_ref"] = bad_ref
                _recompute_skill_digest(bad["skills"][0])
                with self.assertRaisesRegex(ContractError, "SKILL_SCHEMA_REF"):
                    validate_catalog(bad, root=self.root)

        with tempfile.TemporaryDirectory() as tmp:
            link_path = self.root / ".tmp_skill_link_test"
            try:
                outside = Path(tmp) / "outside.json"
                outside.write_text("{}", encoding="utf-8")
                link_path.symlink_to(outside)
                bad = self._fresh_catalog()
                bad["skills"][0]["output_schema_ref"] = link_path.name
                _recompute_skill_digest(bad["skills"][0])
                with self.assertRaisesRegex(ContractError, "SKILL_SCHEMA_REF"):
                    validate_catalog(bad, root=self.root)
            finally:
                if link_path.is_symlink():
                    link_path.unlink()

        # Non-zero provider budget or invalid data classification.
        bad_budget = self._fresh_catalog()
        bad_budget["skills"][0]["resource_limits"]["max_provider_usd_micros"] = 1
        _recompute_skill_digest(bad_budget["skills"][0])
        with self.assertRaisesRegex(ContractError, "SKILL_RESOURCE_LIMIT"):
            validate_catalog(bad_budget, root=self.root)

        bad_cls = self._fresh_catalog()
        bad_cls["skills"][0]["data_classification"] = "SECRET_LIVE"
        _recompute_skill_digest(bad_cls["skills"][0])
        with self.assertRaisesRegex(ContractError, "SKILL_DATA_CLASSIFICATION"):
            validate_catalog(bad_cls, root=self.root)

        # Flag enabling execution or remote loading must fail closed.
        for flag in ("execution_permission", "ledger_write_permission", "live_call_authorized", "remote_loading_allowed"):
            with self.subTest(flag=flag):
                bad = self._fresh_catalog()
                bad[flag] = True
                with self.assertRaisesRegex(ContractError, "SKILL_AUTHORITY_FLAG"):
                    validate_catalog(bad, root=self.root)

    def test_transitive_dependency_role_denial(self):
        # Ensure a caller cannot smuggle a privileged dependency through a permitted parent skill.
        custom = self._fresh_catalog()
        pub = next(s for s in custom["skills"] if s["skill_id"] == "twse_public_monitor_brief")
        pub["depends_on"] = ["portfolio_snapshot_check"]
        _recompute_skill_digest(pub)
        validate_catalog(custom, root=self.root)
        with self.assertRaisesRegex(ContractError, "CROSS_ROLE_DENIED"):
            resolve_skill("twse_public_monitor_brief", role="PUBLIC_MONITOR", data=custom, root=self.root)

    def test_skill_receipt_v1_contract_and_negative_controls(self):
        resolved = resolve_skill("portfolio_snapshot_check", role="CIO")
        receipt = build_skill_receipt(
            task_id="task-001",
            run_id="run-001",
            role_id="CIO",
            resolved=resolved,
            tool_receipt_sha256=["a" * 64],
            input_manifest_sha256="b" * 64,
            policy_sha256="c" * 64,
            admission_decision="ADMITTED",
            status="COMPLETE",
            reason_code=None,
        )
        self.assertEqual(receipt["schema_version"], RECEIPT_VERSION)
        self.assertEqual(receipt["cost_basis"], "UNKNOWN")
        self.assertIsNone(receipt["cost_usd_micros"])
        self.assertIsNone(receipt["provider_model"])
        self.assertIs(receipt["research_only"], True)
        self.assertIs(receipt["execution_permission"], False)
        self.assertIs(receipt["ledger_write_permission"], False)
        validate_skill_receipt(receipt, expected_receipt_sha256=receipt["receipt_sha256"])

        # Unknown cost with 0 must fail closed.
        bad_cost = deepcopy(receipt)
        bad_cost["cost_usd_micros"] = 0
        body = {k: v for k, v in bad_cost.items() if k != "receipt_sha256"}
        bad_cost["receipt_sha256"] = digest(body)
        with self.assertRaisesRegex(ContractError, "RECEIPT_ACCOUNTING"):
            validate_skill_receipt(bad_cost)

        # Unknown schema version rejected.
        bad_ver = deepcopy(receipt)
        bad_ver["schema_version"] = "AOS_SKILL_RECEIPT_V99"
        body = {k: v for k, v in bad_ver.items() if k != "receipt_sha256"}
        bad_ver["receipt_sha256"] = digest(body)
        with self.assertRaisesRegex(ContractError, "RECEIPT_VERSION"):
            validate_skill_receipt(bad_ver)

        # Tampered digest rejected.
        tampered = deepcopy(receipt)
        tampered["status"] = "ABSTAIN"
        with self.assertRaisesRegex(ContractError, "RECEIPT_DIGEST_MISMATCH"):
            validate_skill_receipt(tampered, expected_receipt_sha256=receipt["receipt_sha256"])

        # Authority escalation flags rejected.
        for key, bad_val in (
            ("research_only", False),
            ("execution_permission", True),
            ("ledger_write_permission", True),
        ):
            with self.subTest(key=key):
                esc = deepcopy(receipt)
                esc[key] = bad_val
                body = {k: v for k, v in esc.items() if k != "receipt_sha256"}
                esc["receipt_sha256"] = digest(body)
                with self.assertRaisesRegex(ContractError, "RECEIPT_AUTHORITY"):
                    validate_skill_receipt(esc)

        # LLM-backed receipt requires request_sha256 and payload_sha256 binding.
        with self.assertRaisesRegex(ContractError, "RECEIPT_PROVIDER_BINDING"):
            build_skill_receipt(
                task_id="task-002",
                run_id="run-002",
                role_id="CIO",
                resolved=resolved,
                tool_receipt_sha256=["a" * 64],
                input_manifest_sha256="b" * 64,
                policy_sha256="c" * 64,
                admission_decision="ADMITTED",
                status="COMPLETE",
                reason_code=None,
                provider_model={"provider": "gemini", "id": "synthetic-probe", "version": None},
            )


if __name__ == "__main__":
    unittest.main()
