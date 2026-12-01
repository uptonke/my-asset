"""Read-only probe by default; optional verified archive output for review."""
import argparse
from pathlib import Path
import pandas as pd
from performance_market_data import FUND_CODES,fund_nav,apply_fund_archive
from performance_fund_recovery import recover,fetch_sitca

def refresh(earliest,output=None):
    sitca=None
    try:sitca=fetch_sitca()
    except Exception as exc:print("SITCA_UNAVAILABLE",str(exc)[:120])
    rows=[]
    for t,(fund_id,_) in FUND_CODES.items():
        try:
            ref=fund_nav(t)
            archive,status,error=apply_fund_archive(t,ref)
            merged,audit=recover(t,ref,earliest,sitca_content=sitca)
            overlap=archive.index.intersection(merged.index)
            if error or (len(overlap) and ((archive.loc[overlap]/merged.loc[overlap]-1).abs()>.005).any()):
                raise ValueError("Archive rejected or conflicts; preserve original file")
            px=archive.combine_first(merged).sort_index()
            print(t,status,len(px),px.index[0].date(),px.index[-1].date(),audit)
            # Retain original provenance on existing rows. New rows cite the
            # verified reference or accepted candidate explicitly.
            original=Path(__file__).resolve().parents[1]/"data/attribution/fund_nav_history.csv"
            old=pd.read_csv(original,dtype={"date":str}) if original.exists() else pd.DataFrame()
            old=old[old["ticker"]==t] if not old.empty else old
            old_dates=set(old["date"]) if not old.empty else set()
            rows.extend(old.to_dict("records"))
            for d,v in px.items():
                day=str(d.date())
                if day in old_dates:continue
                if d not in ref.index:
                    # Do not persist a merged observation without row-level
                    # source evidence. Historical candidate import remains
                    # explicit via import_fund_nav_archive.py.
                    continue
                rows.append({"ticker":t,"fund_id":fund_id,"currency":"TWD","date":day,"nav":float(v),
                             "source":"https://fglife.moneydj.com/w/wr/wr02.djhtm?a="+fund_id})
        except Exception as exc:
            print(t,"RECOVERY_FAILED",str(exc)[:180])
            if output:raise
    if output:
        dest=Path(output)
        if dest.exists():raise ValueError("Output must be a new review file")
        dest.parent.mkdir(parents=True,exist_ok=True)
        pd.DataFrame(rows).sort_values(["ticker","date"]).to_csv(dest,index=False)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start",default="2022-01-01")
    p.add_argument("--output",help="New review CSV; does not overwrite the tracked archive")
    a=p.parse_args()
    refresh(pd.Timestamp(a.start),a.output)
