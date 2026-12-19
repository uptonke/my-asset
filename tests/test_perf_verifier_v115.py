import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))

class VerifierTests(unittest.TestCase):
    def test_discovery_and_exact_terminal_dispatch(self):
        from perf_verifier_v115 import run_pending
        env={"PERF_VERIFIER_EXECUTOR_V115":"true","PERF_VERIFIER_DSN_V113":"synthetic","PERF_DB_CA_FILE_V113":"synthetic","GITHUB_ACTIONS":"true","GITHUB_REF":"refs/heads/main","GITHUB_REPOSITORY":"uptonke/my-asset"}
        claim={"run_id":42,"attempt":1,"head_sha":"a"*40}
        discover=Mock(return_value=claim)
        verify=Mock(return_value=True)
        self.assertEqual(run_pending(env,"read",event_claim=claim,discover=discover,verify=verify),"VERIFIED")
        verify.assert_called_once_with(env,claim,"read",approved=True)
        verify.reset_mock()
        self.assertEqual(run_pending(env,"read",event_claim={**claim,"attempt":2},discover=discover,verify=verify),"NO_MATCH")
        verify.assert_not_called()
        discover.return_value=None
        self.assertEqual(run_pending(env,"read",event_claim=claim,discover=discover,verify=verify),"NO_PENDING")

    def test_discovery_shape_and_isolation(self):
        from perf_verifier_v115 import decode_pending, run_pending
        self.assertIsNone(decode_pending((None,)))
        for malformed in (None,(),({},),({"run_id":True,"attempt":1,"head_sha":"a"*40},)):
            with self.assertRaises(RuntimeError):decode_pending(malformed)
        env={"PERF_VERIFIER_EXECUTOR_V115":"true","PERF_VERIFIER_DSN_V113":"synthetic","PERF_DB_CA_FILE_V113":"synthetic","GITHUB_ACTIONS":"true","GITHUB_REF":"refs/heads/main","GITHUB_REPOSITORY":"uptonke/my-asset"}
        discover=Mock()
        for change in ({"GITHUB_REF":"refs/heads/other"},{"GITHUB_REPOSITORY":"fork/repo"},{"PERF_WRITER_DSN_V113":"forbidden"},{"PERF_VERIFIER_DSN_V113":""}):
            with self.assertRaises(RuntimeError):run_pending({**env,**change},"read",discover=discover)
        discover.assert_not_called()

    def test_workflow_is_opt_in_and_credential_separated(self):
        from perf_publisher_recovery_v103 import WORKFLOW_PATHS
        root=Path(__file__).resolve().parents[1]
        workflow=(root/".github/workflows/perf-independent-verifier-v115.yml").read_text()
        for path in WORKFLOW_PATHS:
            name=(root/path).read_text().splitlines()[0].removeprefix("name: ")
            self.assertIn("      - "+name+"\n",workflow)
        for expected in ("persist-credentials: false","environment: perf-verifier-v115","vars.PERF_VERIFIER_EXECUTOR_V115 == 'true'","github.event.workflow_run.head_repository.full_name == github.repository","actions: read","contents: read"):
            self.assertIn(expected,workflow)
        self.assertNotIn("PERF_WRITER_DSN_V113",workflow)
        self.assertNotIn("SUPABASE_SERVICE_ROLE_KEY",workflow)

    def test_closed_defaults_and_wrong_context(self):
        from perf_verifier_v115 import run_pending
        discover=Mock()
        verify=Mock()
        self.assertEqual(run_pending({},"",discover=discover,verify=verify),"DISABLED")
        with self.assertRaises(RuntimeError):
            run_pending({"PERF_VERIFIER_EXECUTOR_V115":"true"},"read",discover=discover,verify=verify)
        discover.assert_not_called()
        verify.assert_not_called()

if __name__=="__main__":unittest.main()
