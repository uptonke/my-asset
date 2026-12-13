"""DB 1.3.5: private, read-only budget calculator. No network or persistence.
Input is explicit organization Usage readings in decimal bytes; never infer
metered traffic from edge-log content lengths or upload this input publicly.
"""
import argparse
from datetime import datetime
import json
import math
import sys

EGRESS_LIMIT = 5_000_000_000
DB_LIMIT = 500_000_000
STORAGE_LIMIT = 1_000_000_000


def byte_count(value):
    if type(value) is not int or value < 0:
        raise ValueError("INVALID_BYTE_COUNT")
    return value


def timestamp(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.utcoffset() is None:
        raise ValueError("TIMEZONE_REQUIRED")
    return t


def severity(used, limit):
    byte_count(used)
    if used >= limit: return "LIMIT_REACHED"
    if used >= .95 * limit: return "CRITICAL"
    if used >= .85 * limit: return "HIGH"
    if used >= .70 * limit: return "WATCH"
    return "NORMAL"


def budget(current, previous, start, end):
    now = timestamp(current["at"])
    if not start <= now < end:
        raise ValueError("READING_OUTSIDE_CYCLE")
    remaining_days = (end-now).total_seconds()/86400
    result = {}
    for key in ("uncached_bytes", "cached_bytes"):
        used = byte_count(current[key])
        headroom = max(0, EGRESS_LIMIT-used)
        out = {"used_bytes":used,"limit_bytes":EGRESS_LIMIT,
               "remaining_bytes":headroom,"status":severity(used,EGRESS_LIMIT),
               "remaining_days":remaining_days,"daily_budget_bytes":headroom/remaining_days,
               "observed_daily_bytes":None,"projected_cycle_bytes":None,
               "forecast_status":"INSUFFICIENT_METERED_HISTORY"}
        if previous is not None:
            prior_time = timestamp(previous["at"])
            prior = byte_count(previous[key])
            if not start <= prior_time < now or prior > used:
                raise ValueError("INCOMPARABLE_METERED_READINGS")
            days = (now-prior_time).total_seconds()/86400
            if days >= 1:
                rate = (used-prior)/days
                projected = used+rate*remaining_days
                out.update(observed_daily_bytes=rate,projected_cycle_bytes=projected,
                           forecast_status="ABOVE_LIMIT" if projected>=EGRESS_LIMIT else "WITHIN_LIMIT",
                           days_until_limit=headroom/rate if rate>0 else None)
        result[key]=out
    return result


def edge_summary(window):
    start,end=timestamp(window["start"]),timestamp(window["end"])
    if not 0 < (end-start).total_seconds() <= 86400:
        raise ValueError("INVALID_LOG_WINDOW")
    requests=byte_count(window["requests"])
    known=byte_count(window["size_observed"])
    observed=byte_count(window["observed_bytes"])
    if known>requests or (known==0 and observed!=0):
        raise ValueError("INVALID_LOG_COUNTS")
    return {"requests":requests,"size_observed":known,"observed_bytes":observed,
            "coverage_pct":100*known/requests if requests else None,
            "scope":"OBSERVED_HEADER_SUBSET_NOT_BILLED_EGRESS"}


def compare_edge(before,after):
    a,b=edge_summary(before),edge_summary(after)
    s1,e1=timestamp(before["start"]),timestamp(before["end"])
    s2,e2=timestamp(after["start"]),timestamp(after["end"])
    if e1-s1 != e2-s2 or e1>s2:
        return {"before":a,"after":b,"comparison":"NONCOMPARABLE_WINDOWS"}
    return {"before":a,"after":b,"comparison":"REQUEST_COUNT_DESCRIPTIVE_ONLY",
            "request_change_pct":100*(b["requests"]/a["requests"]-1) if a["requests"] else None}


def evaluate(data):
    if data.get("scope")!="ORGANIZATION_FREE_PLAN" or not data.get("same_organization_confirmed") is True:
        raise ValueError("METER_SCOPE_UNCONFIRMED")
    start,end=timestamp(data["cycle_start"]),timestamp(data["cycle_end"])
    if not start<end:
        raise ValueError("INVALID_CYCLE")
    out={"egress":budget(data["current"],data.get("previous"),start,end),
         "scope":"ORG_METERED_EGRESS_SEPARATE_QUOTAS",
         "forecast":"CONSTANT_RECENT_RATE_SCENARIO_NOT_GUARANTEE"}
    if "database_bytes" in data:
        used=byte_count(data["database_bytes"])
        out["database"]={"used_bytes":used,"limit_bytes":DB_LIMIT,"status":severity(used,DB_LIMIT),
                         "scope":"PROJECT_POINT_IN_TIME_NOT_BILLING_AVERAGE"}
    if "organization_storage_bytes" in data:
        used=byte_count(data["organization_storage_bytes"])
        out["storage"]={"used_bytes":used,"limit_bytes":STORAGE_LIMIT,
                        "status":severity(used,STORAGE_LIMIT),"scope":"ORG_STORAGE_POINT_IN_TIME"}
    if "edge_before" in data and "edge_after" in data:
        out["edge"]=compare_edge(data["edge_before"],data["edge_after"])
    return out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",help="PRIVATE local JSON file, not repository or artifact")
    args=parser.parse_args()
    try:
        with open(args.input,encoding="utf-8") as f:
            result=evaluate(json.load(f))
        print(json.dumps(result,indent=2,allow_nan=False))
        return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
        print("DB_EGRESS_BUDGET_INPUT_INVALID",file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
