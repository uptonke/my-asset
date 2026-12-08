import sys, unittest
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from jensen_alpha import build_fixed_saturday_periods, calendar_week_jensen_hac, fixed_weekly_jensen, common_weekly_jensen

class WeeklyJensen(unittest.TestCase):
    def setUp(self):
        self.dates=pd.date_range("2026-04-11",periods=35,freq="7D")
        self.nav=[{"date":d.date().isoformat(),"assets":100+i+(i%3)} for i,d in enumerate(self.dates) if i!=3]
        self.nav += [{"date":"2026-05-01","assets":102},{"date":"2026-11-26","assets":130}]
    def test_panel(self):
        frame,meta=build_fixed_saturday_periods(self.nav,[])
        self.assertEqual(meta["expected"],34); self.assertEqual(meta["eligible"],32)
        self.assertEqual(meta["missing"],["2026-05-02","2026-05-09"])
        self.assertEqual(meta["extra"],2)
        self.assertTrue((frame.period_days==7).all())
        self.assertEqual(build_fixed_saturday_periods(self.nav+[self.nav[0]],[])[1]["status"],"DUPLICATE_NAV_DATE")
        self.assertEqual(build_fixed_saturday_periods(self.nav,[{"type":"deposit","date":"2026-04-12","totalCashFlow":"bad"}])[1]["status"],"INVALID_EXTERNAL_FLOW")
    def test_full_period_flow(self):
        frame,meta=build_fixed_saturday_periods(self.nav,[{"type":"deposit","date":"2026-11-26","totalCashFlow":2}])
        row=frame.loc[frame.date==pd.Timestamp("2026-11-28")].iloc[0]
        self.assertEqual(row.external_flow,2); self.assertAlmostEqual(row.weighted_external_flow,4/7)
    def test_hac(self):
        dates=self.dates[1:]; dates=dates.delete([2,3])
        x=np.sin(np.arange(len(dates))*.6)*.02
        y=.002+1.2*x+.003*np.cos(np.arange(len(dates))*.8)
        res=calendar_week_jensen_hac(dates,y,x,34)
        self.assertEqual(res["status"],"AVAILABLE_RESEARCH_ONLY")
        self.assertEqual(res["calendar_pairs"][0],30)
        self.assertEqual(res["primary_lag"],4)
        self.assertAlmostEqual(res["beta"],np.linalg.lstsq(np.column_stack([np.ones(len(x)),x]),y,rcond=None)[0][1])
        self.assertEqual(calendar_week_jensen_hac(dates,y,np.ones(len(x)),34)["reason"],"INVALID_OR_SINGULAR_DESIGN")
        self.assertEqual(calendar_week_jensen_hac(dates[:20],y[:20],x[:20],34)["reason"],"MINIMUM_26_WEEKS_AND_80PCT_COVERAGE")
        self.assertEqual(calendar_week_jensen_hac(list(dates[:-1])+[dates[0]],y,x,34)["reason"],"INVALID_WEEK_DATES")
    def test_contiguous_matches_statsmodels(self):
        import statsmodels.api as sm
        dates=self.dates[1:]
        x=np.sin(np.arange(len(dates))*.6)*.02; y=.002+1.2*x+.003*np.cos(np.arange(len(dates))*.8)
        out=calendar_week_jensen_hac(dates,y,x,len(dates))
        fit=sm.OLS(y,sm.add_constant(x)).fit(cov_type="HAC",cov_kwds={"maxlags":4,"use_correction":True})
        self.assertAlmostEqual(out["primary"]["alpha_se"],fit.bse[0]*5200,places=9)
    def test_common_dates(self):
        from unittest.mock import patch
        dates=[d.date().isoformat() for d in self.dates[1:]]
        rows={d:(.003+.01*np.sin(i*.6),.02*np.sin(i*.6)+.003*np.cos(i*.8)) for i,d in enumerate(dates)}
        keys=["SPY_PRICE","SPY_ADJ","TWII_PRICE","TW50_ADJ"]
        data={k:{d:(y,x*(1+.1*j)) for d,(y,x) in rows.items() if d!=dates[j]} for j,k in enumerate(keys)}
        with patch("jensen_alpha._aligned_weekly_rows",side_effect=lambda periods,series,rf,fx,currency:data[series]):
            out=common_weekly_jensen(pd.DataFrame(),{"status":"AVAILABLE_RESEARCH_ONLY","expected":34},{k:k for k in keys},None,None)
        self.assertEqual(out["n"],30)
        self.assertEqual(out["sample_dates"],dates[4:])
        self.assertTrue(all(z["n"]==30 for z in out["benchmarks"].values()))
        self.assertEqual(common_weekly_jensen(pd.DataFrame(),{"status":"AVAILABLE_RESEARCH_ONLY","expected":34},{},None,None)["reason"],"REQUIRED_SERIES_UNAVAILABLE")
    def test_stale_marks(self):
        periods,meta=build_fixed_saturday_periods(self.nav,[])
        stale=pd.Series([100.],index=pd.DatetimeIndex(["2025-01-01"]))
        out=fixed_weekly_jensen(periods,meta,stale,stale,stale,"USD")
        self.assertEqual(out["n"],0);self.assertEqual(out["status"],"UNAVAILABLE")

if __name__=="__main__":unittest.main()
