"""DB 1.4 archive maintenance: plan or one-report archive, never scheduled release."""
import argparse
import json
import os
import uuid

from scripts.archive_econometrics_v110 import (
    archive, canonical, digest, private_bucket, require, validate_manifest, verify_archive,
)

# Conservative local policy, NOT the metered Supabase billing counters.
DB_LIMIT = 500_000_000
STORAGE_CAP = 800_000_000


def rpc(client, name, args=None):
    return client.rpc(name, args or {}).execute().data


def health_status(h):
    require(isinstance(h, dict))
    require(type(h["database_bytes"]) is int and h["database_bytes"] >= 0)
    require(type(h["storage_bytes"]) is int and h["storage_bytes"] >= 0)
    require(type(h["unknown_size_objects"]) is int and h["unknown_size_objects"] >= 0)
    require(h["private_bucket"] is True)
    ratio = h["database_bytes"] / DB_LIMIT
    return "CRITICAL" if ratio >= .95 else "HIGH" if ratio >= .85 else "WATCH" if ratio >= .70 else "OK"


def capacity_allows(h, c):
    # Worst-case upper bound per gzip object, plus one bounded manifest.
    require(type(c["part_count"]) is int and 1 <= c["part_count"] <= 128)
    return (h["unknown_size_objects"] == 0 and
            h["storage_bytes"] + (c["part_count"] + 1) * 1_004_096 <= STORAGE_CAP)


def reverify_and_register(client, row_id, report_id):
    args = {"p_row_id": row_id, "p_report_id": report_id}
    source = rpc(client, "archive_econometrics_manifest_v110", args)
    validate_manifest(source, row_id, report_id)
    bucket = private_bucket(client)
    prefix = f"v1/{row_id}/{report_id}"
    encoded = bucket.download(prefix + "/manifest.json")
    require(isinstance(encoded, bytes) and 0 < len(encoded) <= 1_004_096)
    manifest = json.loads(encoded)
    require(canonical(manifest) == encoded and manifest["seal"] == source)
    raw = verify_archive(manifest, lambda i: bucket.download(f"{prefix}/{i:03d}.gz"))
    require(digest(raw) == source["detail_sha256"])
    manifest_sha = digest(encoded)
    require(rpc(client, "db_register_archive_v140", {
        **args, "p_detail_sha256": source["detail_sha256"], "p_manifest_sha256": manifest_sha,
    }) is True)
    return manifest_sha


def maintain(client, row_id, mode):
    require(mode in ("plan", "archive"))
    h = rpc(client, "db_archive_health_v140")
    level = health_status(h)
    candidates = rpc(client, "db_archive_candidates_v140", {"p_row_id": row_id})
    require(isinstance(candidates, list) and len(candidates) <= 1)
    if not candidates:
        return level, "NO_CANDIDATE"
    c = candidates[0]
    report_id = str(uuid.UUID(c["report_id"]))
    if mode == "plan":
        return level, "PLAN_ONLY"
    require(type(c["has_archive"]) is bool)
    if not c["has_archive"]:
        if not capacity_allows(h, c):
            return level, "STORAGE_CAP_BLOCKED"
        result = archive(client, row_id, report_id, "archive")
        require(result["status"] == "ARCHIVE_READBACK_VERIFIED")
    reverify_and_register(client, row_id, report_id)
    return level, "ARCHIVE_REGISTERED"


def release_reviewed(client, row_id, report_id, confirmed=False):
    # Private operator invocation only; no scheduled or CI caller.
    require(confirmed is True)
    sha = reverify_and_register(client, row_id, report_id)
    n = rpc(client, "db_release_archive_v140", {
        "p_row_id": row_id, "p_report_id": report_id,
        "p_manifest_sha256": sha, "p_dependency_reviewed": True,
    })
    require(type(n) is int and n > 0)
    return "REVIEWED_RELEASE_COMPLETE"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--row-id", type=int, required=True)
    p.add_argument("--mode", choices=["plan", "archive", "release"], default="plan")
    p.add_argument("--report-id", type=uuid.UUID)
    p.add_argument("--dependency-reviewed", action="store_true")
    args = p.parse_args()
    try:
        require(args.row_id > 0)
        from supabase import create_client
        key = os.environ.get("SUPABASE_SECRET_KEY") or os.environ["SUPABASE_SERVICE_ROLE_KEY"]
        client = create_client(os.environ["SUPABASE_URL"], key)
        if args.mode == "release":
            require(args.report_id is not None and args.dependency_reviewed)
            print("DB_RETENTION", release_reviewed(client, args.row_id, str(args.report_id), True))
            return 0
        require(args.report_id is None and not args.dependency_reviewed)
        level, status = maintain(client, args.row_id, args.mode)
        print("DB_CAPACITY", level)
        print("DB_RETENTION", status)
        return 1 if status == "STORAGE_CAP_BLOCKED" or level == "CRITICAL" else 0
    except Exception:
        print("DB_RETENTION_BLOCKED")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
