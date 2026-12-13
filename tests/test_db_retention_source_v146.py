import unittest
from unittest.mock import patch
from scripts.db_retention_source_acceptance_v146 import policy_state, accept, SOURCE_CHECKS


def policy(**kw):
    return dict(minimum_age_hours=24, max_pending=1, storage_cap_bytes=800_000_000,
                storage_retention="INDEFINITE_UNTIL_EXPLICIT_POLICY",
                automatic_release=False, automatic_storage_eviction=False,
                pending=0, released=1, eligible_unregistered=1, unsealed=1,
                shape_mismatch=0, missing_archive_objects=0, **{}) | kw


class RetentionSourceTests(unittest.TestCase):
    def test_available(self):
        self.assertEqual(policy_state(policy()), "ARCHIVE_CANDIDATE_AVAILABLE")

    def test_pending_blocks_next_candidate(self):
        self.assertEqual(policy_state(policy(pending=1)), "HOLD_PENDING_REVIEW")

    def test_empty_queue(self):
        self.assertEqual(policy_state(policy(eligible_unregistered=0)), "NO_ELIGIBLE_CANDIDATE")

    def test_unsafe_policy_rejected(self):
        for change in (dict(pending=2), dict(automatic_release=True),
                       dict(automatic_storage_eviction=True), dict(shape_mismatch=1),
                       dict(missing_archive_objects=1), dict(minimum_age_hours=0)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                policy_state(policy(**change))

    @patch("scripts.db_retention_source_acceptance_v146.verify_released_archive")
    @patch("scripts.db_retention_source_acceptance_v146.rpc")
    @patch("scripts.db_retention_source_acceptance_v146.health_status", return_value="WATCH")
    def test_metadata_mode_does_not_download(self, health, rpc, restore):
        rpc.side_effect = [dict(unknown_size_objects=0, storage_bytes=100),
                           policy(), [{}],
                           dict(status="METADATA_CHECKED", scope="METADATA_ONLY", **dict.fromkeys(SOURCE_CHECKS, True))]
        self.assertEqual(accept(object(), 1), "DB_RETENTION_SOURCE_METADATA_ACCEPTANCE_PASS")
        restore.assert_not_called()
        self.assertEqual(rpc.call_args.args[1], "db_source_metadata_v146a")

    @patch("scripts.db_retention_source_acceptance_v146.rpc")
    @patch("scripts.db_retention_source_acceptance_v146.health_status", return_value="WATCH")
    def test_missing_source_boundary_fails(self, health, rpc):
        source = dict(status="METADATA_CHECKED", scope="METADATA_ONLY", **dict.fromkeys(SOURCE_CHECKS, True))
        source["mc_research_boundary"] = False
        rpc.side_effect = [dict(unknown_size_objects=0, storage_bytes=100), policy(), [{}], source]
        with self.assertRaises(ValueError):
            accept(object(), 1)

    @patch("scripts.db_retention_source_acceptance_v146.rpc")
    @patch("scripts.db_retention_source_acceptance_v146.health_status", return_value="WATCH")
    def test_full_sql_status_not_accepted_as_metadata(self, health, rpc):
        rpc.side_effect = [dict(unknown_size_objects=0, storage_bytes=100),
                           policy(), [{}], dict(status="CHECKED", scope="METADATA_ONLY",
                           **dict.fromkeys(SOURCE_CHECKS, True))]
        with self.assertRaises(ValueError):
            accept(object(), 1)

    @patch("scripts.db_retention_source_acceptance_v146.rpc")
    @patch("scripts.db_retention_source_acceptance_v146.health_status", return_value="WATCH")
    def test_unexpected_second_candidate_fails(self, health, rpc):
        rpc.side_effect = [dict(unknown_size_objects=0, storage_bytes=100), policy(pending=1), [{}]]
        with self.assertRaises(ValueError):
            accept(object(), 1)


if __name__ == "__main__":
    unittest.main()
