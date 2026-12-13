import unittest
from unittest.mock import Mock, patch

from scripts.db_archive_maintenance_v140 import (
    capacity_allows, health_status, maintain, release_reviewed,
)

RID = "00000000-0000-0000-0000-000000000001"


def health(db=350_000_000, storage=10_000_000, unknown=0, private=True):
    return {"database_bytes": db, "storage_bytes": storage,
            "unknown_size_objects": unknown, "private_bucket": private}


class RetentionTests(unittest.TestCase):
    def test_capacity_levels(self):
        self.assertEqual(health_status(health(db=349_999_999)), "OK")
        self.assertEqual(health_status(health()), "WATCH")
        self.assertEqual(health_status(health(db=425_000_000)), "HIGH")
        self.assertEqual(health_status(health(db=475_000_000)), "CRITICAL")

    def test_storage_headroom_and_unknown_size(self):
        candidate = {"part_count": 41}
        self.assertTrue(capacity_allows(health(), candidate))
        self.assertFalse(capacity_allows(health(storage=780_000_000), candidate))
        self.assertFalse(capacity_allows(health(unknown=1), candidate))

    def test_public_bucket_denied(self):
        with self.assertRaises(ValueError):
            health_status(health(private=False))

    @patch("scripts.db_archive_maintenance_v140.reverify_and_register")
    @patch("scripts.db_archive_maintenance_v140.archive")
    @patch("scripts.db_archive_maintenance_v140.rpc")
    def test_plan_has_no_side_effects(self, rpc, archive, register):
        rpc.side_effect = [health(), [{"report_id": RID, "part_count": 41, "has_archive": False}]]
        self.assertEqual(maintain(Mock(), 1, "plan"), ("WATCH", "PLAN_ONLY"))
        archive.assert_not_called()
        register.assert_not_called()

    @patch("scripts.db_archive_maintenance_v140.reverify_and_register")
    @patch("scripts.db_archive_maintenance_v140.archive")
    @patch("scripts.db_archive_maintenance_v140.rpc")
    def test_existing_pilot_is_reverified_without_reupload(self, rpc, archive, register):
        rpc.side_effect = [health(), [{"report_id": RID, "part_count": 41, "has_archive": True}]]
        client = Mock()
        self.assertEqual(maintain(client, 1, "archive"), ("WATCH", "ARCHIVE_REGISTERED"))
        archive.assert_not_called()
        register.assert_called_once_with(client, 1, RID)

    @patch("scripts.db_archive_maintenance_v140.reverify_and_register")
    @patch("scripts.db_archive_maintenance_v140.archive")
    @patch("scripts.db_archive_maintenance_v140.rpc")
    def test_no_candidate_no_write(self, rpc, archive, register):
        rpc.side_effect = [health(), []]
        self.assertEqual(maintain(Mock(), 1, "archive"), ("WATCH", "NO_CANDIDATE"))
        archive.assert_not_called()
        register.assert_not_called()

    @patch("scripts.db_archive_maintenance_v140.reverify_and_register")
    @patch("scripts.db_archive_maintenance_v140.archive")
    @patch("scripts.db_archive_maintenance_v140.rpc")
    def test_cap_blocks_upload(self, rpc, archive, register):
        rpc.side_effect = [health(storage=780_000_000), [{"report_id": RID, "part_count": 41, "has_archive": False}]]
        self.assertEqual(maintain(Mock(), 1, "archive"), ("WATCH", "STORAGE_CAP_BLOCKED"))
        archive.assert_not_called()
        register.assert_not_called()

    @patch("scripts.db_archive_maintenance_v140.rpc")
    @patch("scripts.db_archive_maintenance_v140.reverify_and_register")
    def test_release_requires_review_and_fresh_verification(self, register, rpc):
        client = Mock()
        with self.assertRaises(ValueError):
            release_reviewed(client, 1, RID)
        register.assert_not_called()
        rpc.assert_not_called()
        register.return_value = "a" * 64
        rpc.return_value = 2
        self.assertEqual(release_reviewed(client, 1, RID, True), "REVIEWED_RELEASE_COMPLETE")
        register.assert_called_once_with(client, 1, RID)
        rpc.assert_called_once_with(client, "db_release_archive_v140", {
            "p_row_id": 1, "p_report_id": RID, "p_manifest_sha256": "a" * 64,
            "p_dependency_reviewed": True,
        })

    @patch("scripts.db_archive_maintenance_v140.rpc")
    @patch("scripts.db_archive_maintenance_v140.reverify_and_register")
    def test_release_denial_is_not_success(self, register, rpc):
        register.return_value = "a" * 64
        rpc.return_value = 0
        with self.assertRaises(ValueError):
            release_reviewed(Mock(), 1, RID, True)

    @patch("scripts.db_archive_maintenance_v140.rpc")
    @patch("scripts.db_archive_maintenance_v140.reverify_and_register")
    def test_failed_readback_prevents_release(self, register, rpc):
        register.side_effect = ValueError("invalid")
        with self.assertRaises(ValueError):
            release_reviewed(Mock(), 1, RID, True)
        rpc.assert_not_called()


if __name__ == "__main__":
    unittest.main()
