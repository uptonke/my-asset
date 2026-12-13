"""One-report release acceptance. No automatic or scheduled deletion."""
import argparse
import os
import json
import uuid

from scripts.archive_econometrics_v110 import digest, private_bucket, require, verify_archive
from scripts.db_archive_maintenance_v140 import rpc, reverify_and_register

CONFIRM = "RELEASE_ONE_REVIEWED_REPORT"


def current_manifest(client, row_id):
    row = client.table("portfolio_db").select(
        "report_id:performance_attribution->financial_econometrics->>report_id"
    ).eq("id", row_id).single().execute().data
    rid = str(uuid.UUID(row["report_id"]))
    m = rpc(client, "archive_econometrics_manifest_v110", {"p_row_id": row_id, "p_report_id": rid})
    require(isinstance(m, dict) and m["report_id"] == rid)
    return m


def verify_released_archive(client, row_id, rid, manifest_sha, detail_sha, expected_bytes):
    bucket = private_bucket(client)
    prefix = f"v1/{row_id}/{rid}"
    encoded = bucket.download(prefix + "/manifest.json")
    require(isinstance(encoded, bytes) and len(encoded) <= 1_004_096
            and digest(encoded) == manifest_sha)
    manifest = json.loads(encoded)
    raw = verify_archive(manifest, lambda i: bucket.download(f"{prefix}/{i:03d}.gz"))
    require(len(raw) == expected_bytes and digest(raw) == detail_sha)


def review(client, row_id, mode, confirmation=""):
    require(mode in ("plan", "release"))
    require(mode != "release" or confirmation == CONFIRM)
    args = {"p_row_id": row_id}
    target = rpc(client, "db_reviewed_release_target_v142", args)
    require(isinstance(target, dict) and target["status"] == "ONE_CANDIDATE")
    rid = str(uuid.UUID(target["report_id"]))
    detail_sha = target["detail_sha256"]
    require(type(target["part_count"]) is int and 1 <= target["part_count"] <= 128)
    before = current_manifest(client, row_id)
    require(before["report_id"] != rid)
    refs = rpc(client, "db_reviewed_release_scan_v142",
               {**args, "p_report_id": rid, "p_detail_sha": detail_sha})
    require(type(refs["tables_scanned"]) is int and refs["tables_scanned"] > 0
            and refs["matched_rows"] == 0 and refs["matched_tables"] == 0)
    if mode == "plan":
        return "REVIEW_PLAN_PASS"
    # The operator must have reviewed indirect dependencies and coordinated writers.
    # Refresh trusted receipt only after exact independent Storage byte verification.
    manifest_sha = reverify_and_register(client, row_id, rid)
    require(current_manifest(client, row_id) == before)
    n = rpc(client, "db_release_one_reviewed_v142", {
        **args, "p_report_id": rid, "p_manifest_sha": manifest_sha,
        "p_detail_sha": detail_sha, "p_reviewed": True,
    })
    require(type(n) is int and n == target["part_count"])
    # If these checks fail after commit, stop and inspect; never blindly retry.
    require(current_manifest(client, row_id) == before)
    require(rpc(client, "archive_econometrics_manifest_v110",
                {**args, "p_report_id": rid}) is None)
    verify_released_archive(client, row_id, rid, manifest_sha, detail_sha, target["detail_bytes"])
    return "REVIEWED_RELEASE_PASS"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--row-id", type=int, required=True)
    p.add_argument("--mode", choices=["plan", "release"], default="plan")
    p.add_argument("--confirmation", default="")
    args = p.parse_args()
    try:
        require(args.row_id > 0)
        from supabase import create_client
        key = os.environ.get("SUPABASE_SECRET_KEY") or os.environ["SUPABASE_SERVICE_ROLE_KEY"]
        client = create_client(os.environ["SUPABASE_URL"], key)
        print("DB_RELEASE", review(client, args.row_id, args.mode, args.confirmation))
        return 0
    except Exception:
        # Public logs must not expose IDs, paths, response bodies or secrets.
        print("DB_RELEASE_BLOCKED_CHECK_PRIVATE_STATE_BEFORE_RETRY")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
