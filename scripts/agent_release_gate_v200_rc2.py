"""RC2 release checklist evaluator. Offline, no credentials, no release side effects.
Evidence is a human-reviewed attestation, not independently authenticated by this tool.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

GATES=("ui","authorization","receipt_integrity","automation","duplicate_event",
       "provider_fault","database_fault","quantitative_governance","deployment","rollback")
SHA=re.compile(r"[0-9a-f]{40}")
def evaluate(manifest,head):
    if not isinstance(manifest,dict) or not SHA.fullmatch(head):
        raise ValueError("INVALID_MANIFEST_OR_COMMIT")
    if manifest.get("version")!="AGENT_2.0.0_RC2" or manifest.get("commit")!=head:
        raise ValueError("RELEASE_COMMIT_MISMATCH")
    if manifest.get("research_only") is not True or any(manifest.get(k) is not False for k in
       ("execution_permission","ranking_permission","ledger_write_permission","pit_permission","provider_permission")):
        raise ValueError("RELEASE_PERMISSION_MISMATCH")
    evidence=manifest.get("gates")
    if not isinstance(evidence,dict) or set(evidence)!=set(GATES):
        raise ValueError("RELEASE_GATE_SET_MISMATCH")
    states={}
    for gate in GATES:
        row=evidence[gate]
        if not isinstance(row,dict) or set(row)!={"status","reference","reviewed"}:
            raise ValueError("INVALID_GATE")
        status=row["status"]
        if status not in ("PASS","PENDING","FAIL"):
            raise ValueError("INVALID_GATE_STATUS")
        ref=row["reference"]
        if not isinstance(ref,str) or len(ref)>500 or type(row["reviewed"]) is not bool:
            raise ValueError("INVALID_GATE_EVIDENCE")
        if status=="PASS" and (not row["reviewed"] or not ref.strip()):
            status="PENDING"
        states[gate]=status
    result="BLOCKED" if "FAIL" in states.values() else "PENDING" if "PENDING" in states.values() else "READY_FOR_MANUAL_REVIEW"
    return {"version":"AGENT_2.0.0_RC2","commit":head,"status":result,"gates":states,
            "evidence_basis":"HUMAN_ATTESTATION_ONLY","release_authorized":False,
            "research_only":True,"execution_permission":False}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("manifest",type=Path)
    args=p.parse_args()
    head=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    try:
        report=evaluate(json.loads(args.manifest.read_text(encoding="utf-8")),head)
    except (ValueError,TypeError,OSError):
        print("RC2_INVALID_OR_MISMATCHED_MANIFEST")
        return 2
    print(json.dumps(report,sort_keys=True))
    return 0 if report["status"]=="READY_FOR_MANUAL_REVIEW" else 1

if __name__=="__main__":
    raise SystemExit(main())
