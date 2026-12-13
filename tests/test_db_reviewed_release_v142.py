import unittest
from unittest.mock import Mock, patch

from scripts.db_reviewed_release_v142 import CONFIRM, review

RID = "00000000-0000-0000-0000-000000000001"
CURRENT = {"report_id": "00000000-0000-0000-0000-000000000002"}
TARGET = {"status": "ONE_CANDIDATE", "report_id": RID, "part_count": 2,
          "detail_bytes": 20, "detail_sha256": "a" * 64}
NO_REFS = {"tables_scanned": 20, "matched_rows": 0, "matched_tables": 0}


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()

    @patch("scripts.db_reviewed_release_v142.rpc")
    def test_release_requires_confirmation(self, rpc):
        with self.assertRaises(ValueError):
            review(self.client, 1, "release")
        rpc.assert_not_called()

    @patch("scripts.db_reviewed_release_v142.current_manifest", return_value=CURRENT)
    @patch("scripts.db_reviewed_release_v142.reverify_and_register")
    @patch("scripts.db_reviewed_release_v142.rpc")
    def test_plan_is_read_only(self, rpc, reverify, current):
        rpc.side_effect = [TARGET, NO_REFS]
        self.assertEqual(review(self.client, 1, "plan"), "REVIEW_PLAN_PASS")
        reverify.assert_not_called()

    @patch("scripts.db_reviewed_release_v142.rpc")
    def test_ambiguous_candidate_blocked(self, rpc):
        rpc.return_value = {"status": "REQUIRES_EXACTLY_ONE_CANDIDATE", "count": 2}
        with self.assertRaises(ValueError):
            review(self.client, 1, "plan")

    @patch("scripts.db_reviewed_release_v142.current_manifest", return_value=CURRENT)
    @patch("scripts.db_reviewed_release_v142.reverify_and_register")
    @patch("scripts.db_reviewed_release_v142.rpc")
    def test_referenced_candidate_blocked(self, rpc, reverify, current):
        rpc.side_effect = [TARGET, dict(NO_REFS, matched_rows=1, matched_tables=1)]
        with self.assertRaises(ValueError):
            review(self.client, 1, "release", CONFIRM)
        reverify.assert_not_called()

    @patch("scripts.db_reviewed_release_v142.current_manifest", return_value=CURRENT)
    @patch("scripts.db_reviewed_release_v142.reverify_and_register", return_value="b" * 64)
    @patch("scripts.db_reviewed_release_v142.archive")
    @patch("scripts.db_reviewed_release_v142.rpc")
    def test_release_checks_exact_count_and_storage(self, rpc, archive, reverify, current):
        rpc.side_effect = [TARGET, NO_REFS, 2, None]
        archive.return_value = {"status": "RESTORE_BYTES_VERIFIED", "raw_bytes": 20}
        self.assertEqual(review(self.client, 1, "release", CONFIRM), "REVIEWED_RELEASE_PASS")
        archive.assert_called_once_with(self.client, 1, RID, "verify")
        self.assertEqual(current.call_count, 3)

    @patch("scripts.db_reviewed_release_v142.current_manifest", return_value=CURRENT)
    @patch("scripts.db_reviewed_release_v142.reverify_and_register", return_value="b" * 64)
    @patch("scripts.db_reviewed_release_v142.rpc")
    def test_denied_release_not_pass(self, rpc, reverify, current):
        rpc.side_effect = [TARGET, NO_REFS, 0]
        with self.assertRaises(ValueError):
            review(self.client, 1, "release", CONFIRM)

    @patch("scripts.db_reviewed_release_v142.current_manifest")
    @patch("scripts.db_reviewed_release_v142.reverify_and_register", return_value="b" * 64)
    @patch("scripts.db_reviewed_release_v142.rpc")
    def test_changed_current_blocks_release(self, rpc, reverify, current):
        current.side_effect = [CURRENT, dict(CURRENT, version="new")]
        rpc.side_effect = [TARGET, NO_REFS]
        with self.assertRaises(ValueError):
            review(self.client, 1, "release", CONFIRM)
        self.assertEqual(rpc.call_count, 2)


if __name__ == "__main__":
    unittest.main()
