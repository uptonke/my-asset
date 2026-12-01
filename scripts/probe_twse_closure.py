"""Public read-only end-to-end quote check for 00981A closure."""
import pandas as pd
from performance_market_data import yahoo_chart
from performance_twse_recovery import fetch_month,recover_closures
from performance_coverage import quote
from performance_calendar import required_session

d=pd.Timestamp("2026-10-23")
start=pd.Timestamp("2026-10-01")
print("EXPECTED_SESSION",required_session("XTAI",d).date())
official=fetch_month("00981A",start)
print("TWSE_MONTH",len(official),"EXPECTED_CLOSE",official.loc[required_session("XTAI",d)],"CLOSED_ROW",d in official.index)
px,events,currency=yahoo_chart("00981A.TW",start)
if currency!="TWD":raise ValueError("Currency mismatch")
print("PROVIDER_ROWS",px.loc["2026-10-19":"2026-10-27"].to_dict())
fixed,_,audit=recover_closures("00981A",px,None,start)
print("RECOVERY",audit)
print("MARK_OK",quote(fixed,d,7,"00981A","verified",calendar="XTAI"))
