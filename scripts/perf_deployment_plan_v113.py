"""Build exact fresh-install PERF stack for an externally controlled SQL transaction.
No execution entry point, connection, credential, production defaults or auto rollback.
Only the reviewed outer BEGIN/COMMIT lines are removed. The caller must choose
COMMIT or ROLLBACK explicitly and hold an approved maintenance window.
"""
from pathlib import Path
import hashlib

MIGRATIONS=(
    "perf_report_control_v102.sql",
    "perf_publisher_coordination_v103.sql",
    "perf_publication_receipt_v103.sql",
    "perf_publisher_enforcement_v103.sql",
    "perf_publisher_recovery_v103.sql",
    "perf_publication_proof_v110.sql",
    "perf_publisher_admission_v110.sql",
    "perf_publisher_noop_v110.sql",
    "perf_publisher_recovery_v110.sql",
    "perf_completed_history_v111.sql",
    "perf_publication_integrity_v111.sql",
    "perf_reconciliation_v112.sql",
    "perf_deployment_iam_v113.sql",
    "perf_verifier_remediation_v115.sql",
)
def reviewed_stack(root):
    chunks=[];manifest={}
    for name in MIGRATIONS:
        raw=(Path(root)/"sql"/name).read_bytes()
        manifest[name]=hashlib.sha256(raw).hexdigest()
        lines=raw.decode("utf-8").splitlines()
        statements=[i for i,l in enumerate(lines) if l.strip() and not l.lstrip().startswith("--")]
        if not statements or lines[statements[0]].strip().upper()!="BEGIN;" or lines[statements[-1]].strip().upper()!="COMMIT;":
            raise ValueError("PERF migration transaction envelope")
        body=lines[statements[0]+1:statements[-1]]
        if any(l.strip().upper() in ("BEGIN;","COMMIT;","ROLLBACK;","START TRANSACTION;") for l in body):
            raise ValueError("PERF unexpected nested transaction")
        chunks.append("-- reviewed migration "+name+"\n"+"\n".join(body))
    return {"manifest":manifest,"body":"LOCK TABLE public.portfolio_db IN ACCESS EXCLUSIVE MODE NOWAIT;\n"+"\n".join(chunks)}
