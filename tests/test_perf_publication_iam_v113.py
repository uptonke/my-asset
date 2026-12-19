import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from datetime import datetime, timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from perf_publication_iam_v113 import iam_enabled, restricted_call, verify_terminal_v113
from perf_publisher_coordination_v103 import publisher_claim, bind_report, record_verified_publication

class IAMTests(unittest.TestCase):
    def setUp(self):
        self.env={"PERF_VERIFIER_EXECUTOR_V115":"true","PERF_PUBLICATION_IAM_V113":"true","PERF_PUBLISHER_STRICT_V110":"true","PERF_PUBLISHER_COORDINATION_V103":"true","PUB_V135_ENABLED":"true","PERF_WRITER_DSN_V113":"synthetic-dsn","PERF_DB_CA_FILE_V113":"synthetic-ca","GITHUB_ACTIONS":"true","GITHUB_REF":"refs/heads/main","GITHUB_SHA":"a"*40,"GITHUB_RUN_ID":"42","GITHUB_RUN_ATTEMPT":"1"}
        self.calls=[]
    def test_default_disabled_and_strict_flag(self):
        self.assertFalse(iam_enabled({}))
        for k in ("PERF_PUBLISHER_STRICT_V110","PERF_PUBLISHER_COORDINATION_V103","PUB_V135_ENABLED"):
            with self.assertRaises(RuntimeError):iam_enabled({**self.env,k:"false"})
    def mock_connection(self,login="perf_writer_login_v113",role="perf_publication_writer_v111",privilege=False):
        from perf_publication_iam_v113 import _GROUPS
        cursor=Mock()
        cursor.__enter__=Mock(return_value=cursor)
        cursor.__exit__=Mock(return_value=False)
        cursor.fetchone.side_effect=[(login,login,True),*((g==role,) for g in _GROUPS),(privilege,),(role,login,False),(True,)]
        conn=Mock()
        conn.__enter__=Mock(return_value=conn)
        conn.__exit__=Mock(return_value=False)
        conn.cursor.return_value=cursor
        return Mock(return_value=conn),cursor
    def test_restricted_identity_and_tls(self):
        conn,cur=self.mock_connection()
        self.assertTrue(restricted_call(self.env,"writer","SELECT synthetic(%s)",(42,),connect=conn))
        self.assertEqual(conn.call_args.kwargs["sslmode"],"verify-full")
        self.assertEqual(conn.call_args.kwargs["sslrootcert"],"synthetic-ca")
        self.assertEqual(cur.execute.call_args.args,("SELECT synthetic(%s)",(42,)))
        for login,privilege in (("postgres",False),("perf_writer_login_v113",True)):
            conn,cur=self.mock_connection(login=login,privilege=privilege)
            with self.assertRaisesRegex(RuntimeError,"UNCONFIRMED"):
                restricted_call(self.env,"writer","SELECT synthetic(%s)",(42,),connect=conn)
            self.assertNotIn("SELECT synthetic(%s)",[c.args[0] for c in cur.execute.call_args_list])
    def test_no_verifier_secret_or_automatic_release(self):
        class Client:
            def rpc(inner,name,args):
                self.calls.append((name,args))
                inner.data={"state":"COMMITTED_UNVERIFIED","current_parent_matches":True} if name=="perf_publication_state_v111" else True
                return inner
            def execute(inner):return SimpleNamespace(data=inner.data)
        client=Client()
        rid="12345678-1234-1234-1234-123456789abc"
        report={"commit_sha":"a"*40,"report_id":rid,"financial_econometrics":{"report_id":rid,"detail_sha256":"c"*64},"production_diagnostics":{"source_fingerprint":"b"*64}}
        with publisher_claim(self.env,lambda:client,lambda:"a"*40):
            bind_report(self.env,report)
            record_verified_publication(self.env,client,report)
        self.assertEqual([n for n,_ in self.calls],["perf_publisher_transition_v103","perf_publication_state_v111"])
        self.calls.clear()
        with self.assertRaisesRegex(RuntimeError,"COMMIT_UNCONFIRMED"):
            with publisher_claim(self.env,lambda:client,lambda:"a"*40):pass
        self.assertEqual(len(self.calls),1)
        with self.assertRaisesRegex(RuntimeError,"VERIFIER_EXECUTOR_REQUIRED"):
            with publisher_claim({**self.env,"PERF_VERIFIER_EXECUTOR_V115":"false"},lambda:self.fail("connected"),lambda:"a"*40):pass
        with self.assertRaisesRegex(RuntimeError,"WRITER_CONFIG"):
            with publisher_claim({**self.env,"PERF_VERIFIER_DSN_V113":"forbidden"},lambda:self.fail("connected"),lambda:"a"*40):pass
    def test_verifier_requires_separate_executor_and_terminal_success(self):
        claim={"run_id":42,"attempt":1,"head_sha":"a"*40}
        run={"id":42,"run_attempt":1,"head_sha":"a"*40,"head_branch":"main","path":".github/workflows/update-private-performance-attribution.yml","event":"workflow_dispatch","status":"completed","conclusion":"success","updated_at":"2026-12-16T00:00:00Z"}
        env={"PERF_VERIFIER_DSN_V113":"synthetic-verifier","PERF_DB_CA_FILE_V113":"synthetic-ca"}
        now=datetime(2026,12,16,0,1,tzinfo=timezone.utc)
        conn,cur=self.mock_connection("perf_verifier_login_v113","perf_publication_verifier_v111")
        read=lambda *args:run
        with self.assertRaisesRegex(RuntimeError,"NOT_APPROVED"):
            verify_terminal_v113(env,claim,"synthetic-read",approved=False,read_attempt=read,now=now,connect=conn)
        conn.assert_not_called()
        with self.assertRaisesRegex(RuntimeError,"WRITER_CREDENTIAL"):
            verify_terminal_v113({**env,"PERF_WRITER_DSN_V113":"forbidden"},claim,"synthetic-read",approved=True,read_attempt=read,now=now,connect=conn)
        conn.assert_not_called()
        run["conclusion"]="failure"
        with self.assertRaisesRegex(RuntimeError,"NOT_SUCCESS"):
            verify_terminal_v113(env,claim,"synthetic-read",approved=True,read_attempt=read,now=now,connect=conn)
        conn.assert_not_called()
        run["conclusion"]="success"
        self.assertTrue(verify_terminal_v113(env,claim,"synthetic-read",approved=True,read_attempt=read,now=now,connect=conn))
        self.assertIn("perf_verify_release_v113",cur.execute.call_args.args[0])

    def test_all_reusable_callers_have_explicit_writer_only_mapping(self):
        from perf_publisher_recovery_v103 import WORKFLOW_PATHS
        root=Path(__file__).resolve().parents[1]
        canonical=".github/workflows/update-private-performance-attribution.yml"
        for rel in WORKFLOW_PATHS-{canonical}:
            block=(root/rel).read_text().split("uses: ./.github/workflows/update-private-performance-attribution.yml",1)[1]
            self.assertIn("PERF_WRITER_DSN_V113: ${{ secrets.PERF_WRITER_DSN_V113 }}",block)
            self.assertIn("PERF_DB_CA_PEM_V113: ${{ secrets.PERF_DB_CA_PEM_V113 }}",block)
            self.assertNotIn("secrets: inherit",block)
            self.assertNotIn("PERF_VERIFIER_DSN_V113",block)
        source=(root/canonical).read_text()
        self.assertIn("github.ref == 'refs/heads/main' && vars.PERF_PUBLICATION_IAM_V113 == 'true' && vars.PERF_PUBLISHER_STRICT_V110 == 'true' && secrets.PERF_WRITER_DSN_V113",source)
        self.assertNotIn("PERF_VERIFIER_DSN_V113",source)
        self.assertNotIn("perf_verify_release_v113",source)
