"""Optional durable archive, isolated from portfolio source records.
No backdating; only archive true current-vintage market observations.
"""
import hashlib
import json
import re
from datetime import datetime,timezone
import pandas as pd
from econometrics_panel import COLUMNS,validate_panel

ARCHIVE_COLUMNS=["asset_id","timestamp","raw_price","adjusted_price","fx_rate","price_date","fx_date",
                 "local_price_return","twd_price_return","local_total_return_proxy","twd_total_return_proxy",
                 "momentum_1m","momentum_3m","momentum_6m","momentum_12m","realized_vol_annual_26w",
                 "max_drawdown_52w","market_beta_52w","quality"]
MAX_BYTES=7_000_000

def canonical(payload):
    return json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf-8")

def archive_payload(panel):
    validate_panel(panel)
    assets=[{k:a.get(k) for k in ("asset_id","ticker","kind","provider_symbol","currency","bucket","source","fund","identity_status")}
            for a in panel["assets"] if a["kind"]!="portfolio"]
    ids={a["asset_id"] for a in assets}
    ix=[COLUMNS.index(k) for k in ARCHIVE_COLUMNS]
    payload={"version":"1.0.3","research_only":True,"execution_permission":False,"historical_universe_certified":False,
             "observed_at":panel["observed_at"],"frequency":panel["frequency"],"timestamps":panel["timestamps"],
             "columns":ARCHIVE_COLUMNS,"assets":assets,"rows":[[v[i] for i in ix] for v in panel["rows"] if v[0] in ids]}
    data=canonical(payload)
    if not payload["rows"] or len(data)>MAX_BYTES:raise ValueError("Archive empty or too large")
    return payload,hashlib.sha256(data).hexdigest()

def archive_status(report,client,*,allow_write=True):
    """Call only after a complete research report was built.
    Optional SQL installation is the activation switch. No writes otherwise.
    Do not print payload or DB exception details.
    """
    base={"version":"1.0.3","status":"NOT_ENABLED","execution_permission":False,
          "historical_universe_certified":False,"historical_pit_training_rows":0}
    if allow_write is not True:return {**base,"status":"NOT_ATTEMPTED","reason":"CONTROLLER_CAPTURE_NOT_AUTHORIZED"}
    if not isinstance(report,dict) or report.get("status")!="RESEARCH_ONLY" or not report.get("panel"):return {**base,"status":"INSUFFICIENT_DATA"}
    try:
        payload,digest=archive_payload(report["panel"])
        if not any(r[ARCHIVE_COLUMNS.index("raw_price")] is not None or r[ARCHIVE_COLUMNS.index("adjusted_price")] is not None for r in payload["rows"]):
            return {**base,"status":"INSUFFICIENT_DATA"}
        answer=client.rpc("archive_econometrics_market_vintage_v101",{"p_observed_at":payload["observed_at"],"p_sha256":digest,"p_payload":canonical(payload).decode("utf-8")}).execute().data
        if not isinstance(answer,dict) or answer.get("status") not in ("ARCHIVED","WEEK_ALREADY_ARCHIVED"):raise ValueError("Invalid archive response")
        stamp=pd.Timestamp(answer["recorded_at"]);obs=pd.Timestamp(answer["observed_at"])
        if stamp.tzinfo is None or obs.tzinfo is None or obs>stamp or not re.fullmatch("[a-f0-9]{64}",answer["payload_sha256"]):
            raise ValueError("Invalid archive receipt")
        if answer["status"]=="ARCHIVED" and answer["payload_sha256"]!=digest:raise ValueError("Archive receipt mismatch")
        if type(answer["vintage_count"]) is not int or answer["vintage_count"]<1:raise ValueError("Invalid archive count")
        return {**base,**{k:answer[k] for k in ("status","vintage_week","observed_at","recorded_at","payload_sha256","vintage_count")}}
    except Exception as exc:
        # The PostgREST missing-function error is expected before explicit migration.
        return {**base,"status":"NOT_ENABLED" if getattr(exc,"code",None) in ("PGRST202","42883") else "ARCHIVE_FAILED"}

def as_of_vintage(records,cutoff):
    """Read-only future research helper. A vintage must actually have been
    recorded by cutoff. No admission to the certified universe/training lane.
    """
    t=pd.Timestamp(cutoff)
    if t.tzinfo is None:raise ValueError("Timezone-aware archive cutoff required")
    eligible=[]
    for r in records:
        stamp=pd.Timestamp(r["recorded_at"]);obs=pd.Timestamp(r["observed_at"])
        if stamp.tzinfo is None or obs.tzinfo is None or obs>stamp:raise ValueError("Invalid archive timestamps")
        if stamp>t:continue
        raw=r["payload"]
        if not isinstance(raw,str):raise ValueError("Archive payload must be canonical text")
        payload=json.loads(raw)
        if (hashlib.sha256(raw.encode("utf-8")).hexdigest()!=r["payload_sha256"] or
            pd.Timestamp(payload["observed_at"])!=obs or payload.get("historical_universe_certified") is not False or
            payload.get("version")!="1.0.3" or payload.get("execution_permission") is not False):
            raise ValueError("Invalid archive integrity")
        eligible.append((stamp,r))
    return max(eligible,key=lambda z:z[0])[1] if eligible else None
