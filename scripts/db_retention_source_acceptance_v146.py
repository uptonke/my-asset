"""DB 1.4.5/6: read-only retention and shared-source acceptance."""
import argparse
import os
import uuid

from scripts.archive_econometrics_v110 import require
from scripts.db_archive_maintenance_v140 import rpc, health_status
from scripts.db_reviewed_release_v142 import verify_released_archive

SOURCE_CHECKS = (
    "source_seal_valid", "source_chunk_coverage", "econ_manifest_boundary",
    "mc_research_boundary", "mc_binding_present",
    "agent_telemetry_present", "released_source_absent",
)


def policy_state(policy):
    require(policy["minimum_age_hours"] == 24 and policy["max_pending"] == 1
            and policy["storage_cap_bytes"] == 800_000_000
            and policy["storage_retention"] == "INDEFINITE_UNTIL_EXPLICIT_POLICY"
            and policy["automatic_release"] is False
            and policy["automatic_storage_eviction"] is False)
    for k in ("pending", "released", "eligible_unregistered", "unsealed",
              "shape_mismatch", "missing_archive_objects"):
        require(type(policy[k]) is int and policy[k] >= 0)
    require(policy["pending"] <= 1 and policy["missing_archive_objects"] == 0
            and policy["shape_mismatch"] == 0)
    if policy["pending"]:
        return "HOLD_PENDING_REVIEW"
    if policy["eligible_unregistered"]:
        return "ARCHIVE_CANDIDATE_AVAILABLE"
    return "NO_ELIGIBLE_CANDIDATE"


def accept(client, row_id, restore=False):
    require(type(row_id) is int and row_id > 0)
    args = {"p_row_id": row_id}
    health = rpc(client, "db_archive_health_v140")
    level = health_status(health)
    policy = rpc(client, "db_retention_policy_v145", args)
    state = policy_state(policy)
    require(health["unknown_size_objects"] == 0)
    require(health["storage_bytes"] <= policy["storage_cap_bytes"])
    candidates = rpc(client, "db_archive_candidates_v140", args)
    require(isinstance(candidates, list) and len(candidates) <= 1)
    require(len(candidates) == (1 if state == "ARCHIVE_CANDIDATE_AVAILABLE" else 0))
    print("DB_CAPACITY", level)
    print("DB_RETENTION_POLICY_PASS", state)
    if policy["unsealed"]:
        print("DB_UNSEALED_BATCHES_PROTECTED")
    try:
        source = rpc(client, "db_source_metadata_v146a", args)
    except Exception as exc:
        code = getattr(exc, "code", None)
        print("DB_SOURCE_METADATA_RPC_BLOCKED", code if code in
              ("57014", "42501", "PGRST202", "PGRST003") else "OTHER")
        raise
    require(source["status"] == "METADATA_CHECKED" and source["scope"] == "METADATA_ONLY")
    for name in SOURCE_CHECKS:
        if source.get(name) is not True:
            print("DB_SOURCE_METADATA_CHECK_FAILED", name)
            raise ValueError("SOURCE_METADATA_CHECK_FAILED")
    print("DB_SHARED_SOURCE_METADATA_PASS")
    print("DB_FULL_SOURCE_BYTES_AND_BROWSER_PROJECTION_OPERATOR_SQL_REQUIRED")
    if restore:
        receipt = source["released_archive"]
        rid = str(uuid.UUID(receipt["report_id"]))
        verify_released_archive(client, row_id, rid, receipt["manifest_sha256"],
                                receipt["detail_sha256"], receipt["detail_bytes"])
        print("DB_RELEASED_ARCHIVE_RESTORE_PASS")
    else:
        print("DB_RELEASED_ARCHIVE_RESTORE_NOT_RUN")
    print("DB_NUMERICAL_AND_AGENT_RUNTIME_REPLAY_NOT_RUN")
    require(level != "CRITICAL")
    return "DB_RETENTION_SOURCE_METADATA_ACCEPTANCE_PASS"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--row-id", type=int, required=True)
    p.add_argument("--mode", choices=["metadata", "restore"], default="metadata")
    args = p.parse_args()
    try:
        from supabase import create_client
        key = os.environ.get("SUPABASE_SECRET_KEY") or os.environ["SUPABASE_SERVICE_ROLE_KEY"]
        client = create_client(os.environ["SUPABASE_URL"], key)
        print(accept(client, args.row_id, args.mode == "restore"))
        return 0
    except Exception:
        print("DB_RETENTION_SOURCE_ACCEPTANCE_BLOCKED")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
