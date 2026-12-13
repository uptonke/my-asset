"""DB 1.3.3b: one-time read-only API comparison against raw current chunks."""
import hashlib
import json
import os
import re
import uuid

from build_performance_attribution import (
    CHUNK_BYTES, MAX_CHUNKS, MAX_DETAIL_BYTES, ReadbackRetryBudget,
    read_chunk, readback_chunk_digests,
)


def manifest(client):
    row = client.table("portfolio_db").select(
        "econ:performance_attribution->financial_econometrics"
    ).eq("id", 1).single().execute().data
    m = row["econ"]
    if (not isinstance(m, dict) or m.get("storage") != "SPLIT_V1"
            or m.get("detail_format") != "CHUNKED_JSON_V1"
            or m.get("research_only") is not True
            or m.get("execution_permission") is not False
            or not isinstance(m.get("detail_sha256"), str)
            or not re.fullmatch(r"[a-f0-9]{64}", m["detail_sha256"])
            or type(m.get("part_count")) is not int
            or not 1 <= m["part_count"] <= MAX_CHUNKS
            or type(m.get("detail_bytes")) is not int
            or not 1 <= m["detail_bytes"] <= MAX_DETAIL_BYTES
            or str(uuid.UUID(m["report_id"])) != m["report_id"]):
        raise ValueError("INVALID_MANIFEST")
    return m


def audit(client):
    m = manifest(client)
    rid = m["report_id"]
    budget = ReadbackRetryBudget()
    parts = []
    total = 0
    h = hashlib.sha256()
    for i in range(m["part_count"]):
        body = read_chunk(client, 1, rid, i, budget)
        if not isinstance(body, str):
            raise ValueError("RAW_CHUNK_MISSING")
        data = body.encode("utf-8")
        if not 0 < len(data) <= CHUNK_BYTES:
            raise ValueError("RAW_CHUNK_SIZE")
        total += len(data)
        if total > m["detail_bytes"]:
            raise ValueError("RAW_TOTAL_SIZE")
        h.update(data)
        parts.append(body)
    if total != m["detail_bytes"] or h.hexdigest() != m["detail_sha256"]:
        raise ValueError("RAW_MANIFEST_MISMATCH")
    detail = json.loads("".join(parts))
    if (not isinstance(detail, dict) or detail.get("version") != m.get("version")
            or detail.get("status") != m.get("status")
            or detail.get("research_only") is not True
            or detail.get("execution_permission") is not False):
        raise ValueError("RAW_DETAIL_CONTRACT")
    print("DB_DIGEST_RAW_MANIFEST_PASS", flush=True)
    readback_chunk_digests(client, 1, rid, parts, detail, budget=budget)
    if manifest(client) != m:
        raise ValueError("CURRENT_MANIFEST_CHANGED")
    missing = client.rpc("verify_econometrics_chunk_digest_v133b",
                         {"p_row_id": 1, "p_report_id": rid,
                          "p_part_no": m["part_count"]}).execute().data
    if missing is not None:
        raise ValueError("OUT_OF_RANGE_NOT_BLOCKED")
    if manifest(client) != m:
        raise ValueError("CURRENT_MANIFEST_CHANGED")
    print("DB_DIGEST_API_PARITY_PASS", flush=True)


def main():
    try:
        from supabase import create_client
        key = os.environ.get("SUPABASE_SECRET_KEY") or os.environ["SUPABASE_SERVICE_ROLE_KEY"]
        audit(create_client(os.environ["SUPABASE_URL"], key))
        return 0
    except Exception:
        print("DB_DIGEST_API_ACCEPTANCE_BLOCKED", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
