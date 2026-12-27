import unittest
from copy import deepcopy
from uuid import uuid4

from aos.hq_task_contract import SyntheticRun, assignment, review_request


class ContractTests(unittest.TestCase):
    def test_no_real_or_arbitrary_commands(self):
        command = assignment("PORTFOLIO_REPORT")
        for extra in (dict(mode="LIVE"), dict(task_kind="TRADE"), dict(targets={}), dict(request_id=""),
                      dict(action="APPROVE"), dict(schema_version="UNKNOWN")):
            with self.assertRaises(ValueError):
                SyntheticRun({**command, **extra})

    def test_no_premature_stale_duplicate_or_escalated_review(self):
        run = SyntheticRun(assignment("CONCENTRATION_REVIEW"))
        with self.assertRaises(ValueError):
            run.publish()
        for _ in range(3):
            run.advance()
        run.publish()
        command = review_request(run.bundle(), "RETURN", "CHECK_METHOD")
        before = deepcopy(run.bundle())
        for extra in (dict(task_id=str(uuid4())), dict(run_id=str(uuid4())), dict(expected_seq=True),
                      dict(result_sha256="0" * 64), dict(log_sha256="1" * 64), dict(scope="READ"),
                      dict(actor="OWNER"), dict(reason=None), dict(decision="APPROVE"), dict(mode="LIVE")):
            with self.assertRaises(ValueError):
                run.review({**command, **extra})
            self.assertEqual(run.bundle(), before)
        run.review(command)
        with self.assertRaises(ValueError):
            run.review(command)
        with self.assertRaises(ValueError):
            run.advance()

    def test_stop_is_final(self):
        run = SyntheticRun(assignment("EVIDENCE_REVIEW"))
        run.advance()
        run.stop("INTERRUPTED")
        with self.assertRaises(ValueError):
            run.advance()
        with self.assertRaises(ValueError):
            run.stop("FAILED")
        self.assertIsNone(run.bundle()["result"])
