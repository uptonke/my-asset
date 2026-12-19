import os
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from perf_control_base_v103 import FIXED, DISABLED, validate_base, guard_controller

class ControllerBase(unittest.TestCase):
    def fixture(self):
        return {**FIXED, **dict.fromkeys(DISABLED,"false"),
                "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REF":"refs/heads/main",
                "GITHUB_SHA":"a"*40,"PERF_CONTROL_REQUEST":"12345678-1234-1234-1234-123456789abc"}
    def test_legacy_unchanged_and_controller_hard_disabled(self):
        self.assertIsNone(guard_controller({}))
        self.assertIsNone(guard_controller({"PERF_CONTROL_REQUEST":"","OPS_MODE":"LEGACY"}))
        self.assertTrue(validate_base(self.fixture()))
        with self.assertRaisesRegex(RuntimeError,"PERF_CONTROLLER_DISABLED"):
            guard_controller(self.fixture())
    def test_every_flag_fails_closed(self):
        for k in (*FIXED,*DISABLED):
            with self.subTest(k=k):
                env=self.fixture();del env[k]
                with self.assertRaises(ValueError):guard_controller(env)
                env=self.fixture();env[k]="true" if env[k]!="true" else "false"
                with self.assertRaises(ValueError):guard_controller(env)
    def test_untrusted_context(self):
        for k,v in {"FINMIND_TOKEN":"synthetic","GITHUB_EVENT_NAME":"schedule",
                    "GITHUB_REF":"refs/heads/other","GITHUB_SHA":"unknown",
                    "PERF_CONTROL_REQUEST":"invalid"}.items():
            with self.subTest(k=k):
                env=self.fixture();env[k]=v
                with self.assertRaises(ValueError):guard_controller(env)
    def test_source_integration(self):
        root=Path(__file__).resolve().parents[1]
        source=(root/"scripts/build_performance_attribution.py").read_text()
        main=source.split("def main():",1)[1]
        self.assertLess(main.index("guard_controller(os.environ)"),main.index("q.connect_supabase()"))
        workflow=(root/".github/workflows/update-private-performance-attribution.yml").read_text()
        self.assertIn("PERF_CONTROL_REQUEST: ${{ inputs.perf_control_request || '' }}",workflow)

    def test_workflow_pins_effective_controller_base(self):
        workflow=(Path(__file__).resolve().parents[1]/".github/workflows/update-private-performance-attribution.yml").read_text()
        for key,value in {**FIXED,**dict.fromkeys(DISABLED,"false")}.items():
            with self.subTest(key=key):
                line=next(l.strip() for l in workflow.splitlines() if l.strip().startswith(key+":"))
                self.assertTrue(line.startswith(key+": ${{ inputs.perf_control_request && '"+value+"' || ("),line)
        self.assertIn("FINMIND_TOKEN: ${{ !inputs.perf_control_request && secrets.FINMIND_TOKEN || '' }}",workflow)
        self.assertIn("PERF_CONTROL_REQUEST: ${{ inputs.perf_control_request || '' }}",workflow)
        # GitHub expressions use nonempty strings (including 'false') as truthy.
        # These assertions inspect actual YAML; they do not execute GitHub expressions.
        self.assertNotIn("PERF_CONTROL_GITHUB_DISPATCH_TOKEN:",workflow)
        self.assertIn("PERF_CONTROL_GITHUB_READ_TOKEN: ${{ inputs.perf_control_request && vars.PERF_PUBLISHER_STRICT_V110 == 'true' && secrets.PERF_CONTROL_RUN_READ_TOKEN || '' }}",workflow)
        self.assertIn("PERF_CONTROL_GITHUB_ACTOR_ID: ${{ inputs.perf_control_request && vars.PERF_CONTROL_GITHUB_ACTOR_ID || '' }}",workflow)
        self.assertIn("PERF_CONTROL_GITHUB_OWNER_ACTOR_ID: ${{ inputs.perf_control_request && vars.PERF_CONTROL_GITHUB_OWNER_ACTOR_ID || '' }}",workflow)


class ControllerArchiveBoundary(unittest.TestCase):
    def test_canonical_correlated_archive_mapping(self):
        source=(Path(__file__).resolve().parents[1]/"scripts/build_performance_attribution.py").read_text()
        self.assertIn('allow_archive_write=not bool(os.environ.get("PERF_CONTROL_REQUEST",""))',source)
        self.assertIn("archive_status(econ,client,allow_write=allow_archive_write)",source)
        self.assertIn("capture_status(econ,client,allow_write=allow_archive_write)",source)

if __name__=="__main__":unittest.main()
