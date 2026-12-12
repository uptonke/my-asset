"""DB 1.1: explicitly invoked, private, sealed-report archive pilot.

No database writes, cleanup, automatic schedules or financial model changes.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
import uuid

BUCKET = "econometrics-private-archive"
MAX_PART = 1_000_000
MAX_TOTAL = 64_000_000


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def require(condition):
    if not condition:
        raise ValueError("Archive integrity or policy check failed")


def validate_manifest(m, row_id, report_id):
    require(isinstance(m, dict))
    require(m.get("row_id") == row_id and m.get("report_id") == report_id)
    require(type(m.get("part_count")) is int and 1 <= m["part_count"] <= 128)
    require(type(m.get("detail_bytes")) is int and 1 <= m["detail_bytes"] <= MAX_TOTAL)
    sha = m.get("detail_sha256")
    require(isinstance(sha, str) and len(sha) == 64 and all(c in "0123456789abcdef" for c in sha))
    require(isinstance(m.get("version"), str) and isinstance(m.get("status"), str))


def inflate(blob):
    require(isinstance(blob, bytes) and len(blob) <= MAX_PART + 4096)
    with gzip.GzipFile(fileobj=io.BytesIO(blob)) as f:
        raw = f.read(MAX_PART + 1)
    require(0 < len(raw) <= MAX_PART)
    return raw


def build_archive(m, parts):
    require(len(parts) == m["part_count"])
    require(all(isinstance(p, bytes) and 0 < len(p) <= MAX_PART for p in parts))
    raw = b"".join(parts)
    require(len(raw) == m["detail_bytes"] and digest(raw) == m["detail_sha256"])
    detail = json.loads(raw)
    require(isinstance(detail, dict) and detail.get("version") == m["version"]
            and detail.get("status") == m["status"]
            and detail.get("research_only") is True and detail.get("execution_permission") is False)
    records = [{"part_no": i, "bytes": len(p), "sha256": digest(p)} for i, p in enumerate(parts)]
    return {"format": "ECON_GZIP_PARTS_V1", "seal": m, "parts": records}


def verify_archive(manifest, get_part):
    m = manifest["seal"]
    validate_manifest(m, m["row_id"], str(uuid.UUID(m["report_id"])))
    require(manifest.get("format") == "ECON_GZIP_PARTS_V1")
    require(len(manifest["parts"]) == m["part_count"])
    parts = []
    for i, rec in enumerate(manifest["parts"]):
        require(rec["part_no"] == i)
        raw = inflate(get_part(i))
        require(len(raw) == rec["bytes"] and digest(raw) == rec["sha256"])
        parts.append(raw)
    require(build_archive(m, parts) == manifest)
    return b"".join(parts)


def private_bucket(client):
    metadata = client.storage.get_bucket(BUCKET)
    public = metadata.get("public") if isinstance(metadata, dict) else getattr(metadata, "public", None)
    require(public is False)
    return client.storage.from_(BUCKET)


class ArchiveTransferError(RuntimeError):
    """Fixed diagnostic codes only; never expose paths or response bodies."""


def upload_checked(bucket, path, blob, check):
    # storage3 accepts bytes, not arbitrary BytesIO (which is treated as a path).
    require(isinstance(blob, bytes))
    upload_failed = False
    try:
        bucket.upload(path, blob, file_options={
            "content-type": "application/octet-stream", "upsert": "false", "cache-control": "0"})
    except Exception:
        # Ambiguous upload failure or immutable collision: accept only exact readback.
        upload_failed = True
    try:
        readback = bucket.download(path)
    except Exception:
        raise ArchiveTransferError(
            "UPLOAD_AND_READBACK_FAILED" if upload_failed else "READBACK_FAILED"
        ) from None
    try:
        verified = check(readback)
    except Exception:
        verified = False
    if not verified:
        raise ArchiveTransferError("READBACK_INTEGRITY_FAILED") from None


def archive(client, row_id, report_id, mode):
    args = {"p_row_id": row_id, "p_report_id": report_id}
    prefix = f"v1/{row_id}/{report_id}"
    path = prefix + "/manifest.json"
    if mode == "verify":
        bucket = private_bucket(client)
        manifest = json.loads(bucket.download(path))
        validate_manifest(manifest["seal"], row_id, report_id)
        raw = verify_archive(manifest, lambda i: bucket.download(f"{prefix}/{i:03d}.gz"))
        return {"status": "RESTORE_BYTES_VERIFIED", "raw_bytes": len(raw)}
    m = client.rpc("archive_econometrics_manifest_v110", args).execute().data
    validate_manifest(m, row_id, report_id)
    if mode == "plan":
        return {"status": "PLAN_ONLY", "parts": m["part_count"], "raw_bytes": m["detail_bytes"]}
    parts = []
    for i in range(m["part_count"]):
        body = client.rpc("archive_econometrics_part_v110", {**args, "p_part_no": i}).execute().data
        require(isinstance(body, str))
        parts.append(body.encode("utf-8"))
    manifest = build_archive(m, parts)
    # Source might be cleaned by an intervening publication; fail closed before upload.
    require(client.rpc("archive_econometrics_manifest_v110", args).execute().data == m)
    bucket = private_bucket(client)
    total = 0
    for i, raw in enumerate(parts):
        blob = gzip.compress(raw, compresslevel=6, mtime=0)
        total += len(blob)
        upload_checked(bucket, f"{prefix}/{i:03d}.gz", blob, lambda b: inflate(b) == raw)
    # Commit marker last: only complete verified archives have a manifest.
    encoded = canonical(manifest)
    upload_checked(bucket, path, encoded, lambda b: b == encoded)
    return {"status": "ARCHIVE_READBACK_VERIFIED", "raw_bytes": m["detail_bytes"],
            "compressed_bytes": total, "parts": len(parts)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--row-id", type=int, required=True)
    parser.add_argument("--report-id", type=uuid.UUID, required=True)
    parser.add_argument("--mode", choices=["plan", "archive", "verify"], default="plan")
    args = parser.parse_args()
    try:
        require(args.row_id > 0)
        from supabase import create_client
        client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
        result = archive(client, args.row_id, str(args.report_id), args.mode)
        print(json.dumps(result))
    except Exception:
        # Public repository: never print URLs, IDs, credentials, response bodies or exception details.
        print("DB_ARCHIVE_BLOCKED")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
