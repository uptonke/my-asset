"""Select observed ETF holdings vintages without future observation dates."""
from datetime import date, datetime, timezone
from pathlib import Path
import math
from enrich_xray_lookthrough import DEFAULT_HOLDINGS_DIR, SUPPORTED_FUNDS, load_snapshot

def select_snapshots(as_of, holdings_dir=DEFAULT_HOLDINGS_DIR, *, observed_by=None):
    if observed_by is not None:
        if not isinstance(observed_by,datetime) or observed_by.tzinfo is None:
            raise ValueError('Timezone-aware capture timestamp required')
        observed_by=observed_by.astimezone(timezone.utc)
    root=Path(holdings_dir)
    archive=root.parent/"archive"
    dirs=[]
    if archive.is_dir():
        for p in archive.iterdir():
            try:
                day=date.fromisoformat(p.name)
                if p.is_dir() and day<=as_of:dirs.append((day,p))
            except ValueError:continue
    dirs.sort(reverse=True)
    selected={};audit=[]
    for fund in SUPPORTED_FUNDS:
        best=None;chosen=None;rank=None;rejected=0
        def consider(path,observed=None):
            nonlocal best,chosen,rank,rejected
            if not path.is_file():return
            try:
                s=load_snapshot(path)
                d=date.fromisoformat(s["as_of"])
                ts=datetime.fromisoformat(s["fetched_at"].replace("Z","+00:00"))
                if ts.tzinfo is None:raise ValueError("Missing observation timezone")
                fetched=ts.astimezone(timezone.utc).date()
                if (d>fetched or fetched>as_of or d>as_of or (observed and fetched>observed)
                    or (observed_by is not None and ts.astimezone(timezone.utc)>observed_by)):
                    raise ValueError("Future or inconsistent vintage")
                if s.get("fund")!=fund or s.get("lookthrough_mode")!="EQUITY_LOOKTHROUGH":raise ValueError("Identity")
                if not s.get("source") or not s.get("source_quality"):raise ValueError("Missing provenance")
                w=[float(h["weight"]) for h in s["holdings"] if h.get("asset_class")=="equity"]
                if not w or any(not math.isfinite(x) or x<0 for x in w) or sum(w)>1.0000001:raise ValueError("Equity weights")
                score=(d, str(s["source_quality"]).startswith("OFFICIAL"),ts.astimezone(timezone.utc))
                if rank is None or score>rank:
                    best,rank,chosen=s,score,path
            except (OSError,ValueError,TypeError,KeyError,AttributeError):rejected+=1
        consider(root/(fund+".json"))
        for day,p in dirs:
            if rank is not None and day<rank[0]:break
            consider(p/(fund+".json"),day)
            for v in sorted(p.glob(fund+".*.json")):consider(v,day)
        if best is not None:
            selected[fund]=best
            audit.append({"ticker":fund,"status":"AVAILABLE","as_of":best["as_of"],"fetched_at":best["fetched_at"],
                          "selection":"LATEST" if chosen.parent==root else "ARCHIVE","path":str(chosen.relative_to(root.parent)),
                          "rejected_candidates":rejected})
        else:audit.append({"ticker":fund,"status":"NO_ELIGIBLE_VINTAGE","rejected_candidates":rejected})
    return selected,audit
