"""PUB 1.3.7c: independently verify an explicitly selected active report.

Read-only: no build, archive capture, cleanup, finalize, publication or database
mutation. Verify exact persisted manifest bytes and stable parent, not the
original in-memory summary or the economic validity of its model.
"""
import hashlib
import os
import re
import sys
import uuid
from decimal import Decimal

from build_performance_attribution import (
    CHUNK_BYTES, MAX_CHUNKS, MAX_DETAIL_BYTES, ReadbackRetryBudget,
    _exact_json_loads, _json_difference, read_chunk, read_parent_retry, publish_stage,
)

def canonical_id(value):
    try:
        if not isinstance(value,str) or str(uuid.UUID(value))!=value:
            raise ValueError()
    except (ValueError,TypeError,AttributeError):
        raise ValueError("RECOVERY_REPORT_ID_INVALID") from None
    return value

def bounded_integer(value,limit):
    if (not isinstance(value,Decimal) or not value.is_finite() or
        value<1 or value>limit or value!=value.to_integral_value()):
        raise ValueError("RECOVERY_MANIFEST_RANGE")
    return int(value)

def recover(client,table,row_id,expected_id):
    expected_id=canonical_id(expected_id)
    if table!="portfolio_db" or type(row_id) is not int or row_id!=1:
        raise ValueError("RECOVERY_SCOPE_INVALID")
    budget=ReadbackRetryBudget()
    with publish_stage("RECOVERY_PIN_PARENT"):
        raw=read_parent_retry(client,table,row_id,budget)
        if not isinstance(raw,str):raise ValueError("RECOVERY_PARENT_MISSING")
        parent=_exact_json_loads(raw)
        if not isinstance(parent,dict) or parent.get("report_id")!=expected_id or parent.get("execution_permission") is not False:
            raise ValueError("RECOVERY_PARENT_ID_OR_PERMISSION")
        manifest=parent.get("financial_econometrics")
        if (not isinstance(manifest,dict) or manifest.get("report_id")!=expected_id or
            manifest.get("storage")!="SPLIT_V1" or manifest.get("detail_format")!="CHUNKED_JSON_V1" or
            manifest.get("research_only") is not True or manifest.get("execution_permission") is not False or
            not isinstance(manifest.get("version"),str) or not isinstance(manifest.get("status"),str) or
            not isinstance(manifest.get("detail_sha256"),str) or not re.fullmatch(r"[a-f0-9]{64}",manifest["detail_sha256"])):
            raise ValueError("RECOVERY_MANIFEST_INVALID")
        n=bounded_integer(manifest.get("part_count"),MAX_CHUNKS)
        size=bounded_integer(manifest.get("detail_bytes"),MAX_DETAIL_BYTES)
    with publish_stage("RECOVERY_VERIFY_CHUNKS"):
        parts=[]
        digest=hashlib.sha256()
        total=0
        for i in range(n):
            body=read_chunk(client,row_id,expected_id,i,budget)
            if not isinstance(body,str):raise ValueError("RECOVERY_CHUNK_MISSING")
            data=body.encode("utf-8")
            if not 0<len(data)<=CHUNK_BYTES:raise ValueError("RECOVERY_CHUNK_SIZE")
            total+=len(data)
            if total>size:raise ValueError("RECOVERY_TOTAL_SIZE")
            digest.update(data)
            parts.append(body)
        if total!=size:raise ValueError("RECOVERY_TOTAL_SIZE")
        if digest.hexdigest()!=manifest["detail_sha256"]:raise ValueError("RECOVERY_DIGEST_MISMATCH")
    with publish_stage("RECOVERY_VERIFY_DETAIL_CONTRACT"):
        detail=_exact_json_loads("".join(parts))
        if (not isinstance(detail,dict) or detail.get("version")!=manifest["version"] or
            detail.get("status")!=manifest["status"] or detail.get("research_only") is not True or
            detail.get("execution_permission") is not False):
            raise ValueError("RECOVERY_DETAIL_CONTRACT")
    with publish_stage("RECOVERY_RECHECK_PARENT"):
        latest=read_parent_retry(client,table,row_id,budget)
        if not isinstance(latest,str) or _json_difference(parent,_exact_json_loads(latest)) is not None:
            raise ValueError("RECOVERY_PARENT_CHANGED")
    print("PUB_V137_ACTIVE_REPORT_INTEGRITY PASS","chunks="+str(n),"bytes="+str(total),
          "scope=PERSISTED_MANIFEST_AND_STABLE_PARENT_READ_ONLY",flush=True)
    return {"chunks":n,"bytes":total}

def main():
    try:
        expected=canonical_id(os.getenv("EXPECTED_REPORT_ID"))
        if not os.getenv("SUPABASE_SECRET_KEY") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
            os.environ["SUPABASE_SECRET_KEY"]=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
        import update_stock_meta as q
        if q.SUPABASE_TABLE!="portfolio_db" or str(q.PORTFOLIO_ROW_ID)!="1":
            raise ValueError("RECOVERY_SCOPE_INVALID")
        recover(q.connect_supabase(),q.SUPABASE_TABLE,int(q.PORTFOLIO_ROW_ID),expected)
        return 0
    except Exception:
        # Never expose exception bodies, identifiers or report values.
        print("PUB_V137_ACTIVE_REPORT_INTEGRITY BLOCKED CHECK_SAFE_STAGE_LOGS",flush=True)
        return 1

if __name__=="__main__":sys.exit(main())
