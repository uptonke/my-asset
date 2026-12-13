"""Separate calendar-aligned valuation replay of fixed illustrative strategies.
Date-only adjusted closes are NOT synchronized intraday prices or PIT vintages.
No change to existing training, execution or strategy path.
"""
import bisect
import csv
import hashlib
import io
import math
import re
from collections import Counter
from datetime import date,timedelta
import numpy as np
from econometrics_research_governance_v174 import FLAGS,digest
from econometrics_dsr_v179 import NAMES,COSTS,MIN_WEEKS,trial_audit,conditional_grid,moments

VERSION="ECON_1.7.12.1-1.7.12.11"
RATE_URL="https://www.cbc.gov.tw/public/data/OpenData/%E7%B6%93%E7%A0%94%E8%99%95/EG37D01.csv"
RATE_META="https://data.gov.tw/dataset/10808"
RATE_NAME="隔夜-加權平均-原始值(%)"
RATE_BASIS="TWD_INTERBANK_OVERNIGHT_RATE_PROXY_NOT_RISK_FREE"
MAX_RATE_AGE=14
# Explicit, source-verified missing mark, NOT a holiday carry or generic fill.
FX_OFFICIAL={"2025-04-18":{"value":32.608,"source":"https://www.cbc.gov.tw/tw/cp-2151-188471-bc29b-1.html",
             "basis":"CBC_TAIPEI_INTERBANK_CLOSE_TWD_PER_USD","date":"2025-04-18"}}
DAILY_RATE_URL="https://www.cbc.gov.tw/public/data/OpenData/WebF2.csv"
DAILY_RATE_META="https://data.gov.tw/dataset/6023"
HTML_RATE_URL="https://www.cbc.gov.tw/tw/lp-641-1-{page}-20.html"
MARK_POLICY="FRIDAY_LOCAL_CLOSE_LABEL_SATURDAY_0800_TAIPEI_PROXY"
# Official full closure ranges, separate from the shared calendar module.
CLOSURES=(
 ("2024-02-06","2024-02-14","https://www.cna.com.tw/news/afe/202312270183.aspx"),
 ("2025-01-23","2025-02-02","https://eshop.twse.com.tw/zh/news/detail/8a82e9e69471d3e8019495d573f70017"),
 ("2026-02-12","2026-02-22","https://eshop.twse.com.tw/zh/news/detail/8a82e9e69c3aecea019c513b97850026"),
)
def iso(v):
    d=date.fromisoformat(v)
    if d.isoformat()!=v:raise ValueError("DATE_DOMAIN")
    return d

def number(v):
    return type(v) in (float,int) and math.isfinite(v)

def expected(ticker,day):
    if ticker in ("BTC-USD","FX_USDTWD"):return day
    from performance_calendar import required_session
    market="XTAI" if ticker=="0050" else "XNYS"
    d=day
    if market=="XTAI":
        for start,end,_ in CLOSURES:
            if start<=d<=end:d=(iso(start)-timedelta(days=1)).isoformat()
    return str(required_session(market,d).date())

def mark(series,ticker,day,resolver=expected):
    d=resolver(ticker,day)
    if iso(d)>iso(day):raise ValueError("FUTURE_MARK")
    age=(iso(day)-iso(d)).days
    # FX must have an exact date-labeled mark; no equity-calendar assumption.
    if (ticker in ("BTC-USD","FX_USDTWD") and age!=0) or age>14:
        return None,{"required":d,"age_days":age,"status":"MARK_POLICY_BLOCK"}
    v=series.get(d)
    if ticker=="FX_USDTWD" and d==day and d not in series and d in FX_OFFICIAL:
        evidence=FX_OFFICIAL[d]
        return evidence["value"],{"required":d,"age_days":0,"status":"OFFICIAL_SAME_DATE_FX",
                                  "evidence":dict(evidence)}
    if not number(v) or v<=0:
        return None,{"required":d,"age_days":age,"status":"MISSING_EXPECTED_MARK"}
    return v,{"required":d,"age_days":age,"status":"EXACT_MARK" if age==0 else "CALENDAR_CARRY"}

def parse_rate_date(v):
    s=v.strip()
    # Strict Gregorian ISO, slash-separated Gregorian/ROC, or 8-digit Gregorian.
    m=re.fullmatch(r"(\d{2,4})[-/](\d{1,2})[-/](\d{1,2})",s)
    if not m and re.fullmatch(r"\d{8}",s):m=re.fullmatch(r"(\d{4})(\d{2})(\d{2})",s)
    if not m:raise ValueError("RATE_DATE_FORMAT")
    y,mo,d=map(int,m.groups())
    if y<1911:y+=1911
    return date(y,mo,d).isoformat()

def parse_rates(raw,*,daily=False):
    if not isinstance(raw,bytes) or not 0<len(raw)<=8_000_000:raise ValueError("RATE_SIZE")
    decoded=None
    for enc in ("utf-8-sig","cp950"):
        try:decoded=raw.decode(enc);break
        except UnicodeDecodeError:pass
    if decoded is None:raise ValueError("RATE_ENCODING")
    rows=list(csv.reader(io.StringIO(decoded)))
    # Match official dataset column, allow whitespace/fullwidth parentheses only.
    norm=lambda s:re.sub(r"\s+","",s).replace("（","(").replace("）",")")
    header=None
    for i,row in enumerate(rows[:15]):
        fields=[norm(x) for x in row]
        # Explicit schema alternatives for dataset 6023, not positional guesses.
        dnames=("日期","Date","標題(顯示資料日期)") if daily else ("日",)
        rnames=("利率","利率(%)","利率[%]","Interestrate[%]","Interestrate(%)") if daily else (RATE_NAME,)
        di=[j for j,x in enumerate(fields) if x in dnames]
        ri=[j for j,x in enumerate(fields) if x in rnames]
        if di and ri:
            if len(di)!=1 or len(ri)!=1:raise ValueError("RATE_HEADER")
            header=(i,di[0],ri[0]);break
    if header is None:raise ValueError("RATE_HEADER")
    i,di,ri=header;rates={};seen=set();missing=0
    for row in rows[i+1:]:
        if not row or not any(x.strip() for x in row):continue
        if len(row)<=max(di,ri):raise ValueError("RATE_ROW")
        d=parse_rate_date(row[di]);s=row[ri].strip()
        if d in seen:raise ValueError("RATE_DUPLICATE")
        seen.add(d)
        if s in ("","-","--","－","…","NA","N/A"):missing+=1;continue
        v=float(s)
        if not math.isfinite(v) or not 0<=v<=25:raise ValueError("RATE_DOMAIN")
        rates[d]=v
    if not rates:raise ValueError("RATE_EMPTY")
    return {"status":"AVAILABLE","source":DAILY_RATE_URL if daily else RATE_URL,"metadata":DAILY_RATE_META if daily else RATE_META,
            "basis":RATE_BASIS,"raw_sha256":hashlib.sha256(raw).hexdigest(),
            "first":min(rates),"last":max(rates),"observations":len(rates),"missing_observations":missing},rates

def fetch_bytes(url,*,limit=8_000_000):
    """Bounded official HTTPS only, allow at most two same-host redirects."""
    import requests
    from urllib.parse import urljoin,urlsplit
    for _ in range(3):
        parts=urlsplit(url)
        if parts.scheme!="https" or parts.netloc!="www.cbc.gov.tw":raise ValueError("RATE_REDIRECT_POLICY")
        with requests.get(url,timeout=(5,15),stream=True,allow_redirects=False,
                          headers={"User-Agent":"PortfolioResearch/1.0","Accept":"text/csv,text/html,*/*"}) as r:
            if r.status_code in (301,302,303,307,308):
                url=urljoin(url,r.headers.get("Location",""));continue
            if r.status_code!=200:raise ValueError("RATE_HTTP_"+str(r.status_code))
            raw=bytearray()
            for chunk in r.iter_content(65536):
                raw.extend(chunk)
                if len(raw)>limit:raise ValueError("RATE_SIZE")
            return bytes(raw)
    raise ValueError("RATE_REDIRECT_LIMIT")

def parse_html_rates(raw):
    from html.parser import HTMLParser
    class Tables(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True);self.tables=[];self.table=None;self.row=None;self.cell=None
        def handle_starttag(self,tag,attrs):
            if tag=="table":self.table=[];self.row=None;self.cell=None
            elif tag=="tr" and self.table is not None:self.row=[]
            elif tag in ("th","td") and self.row is not None:self.cell=[]
        def handle_data(self,data):
            if self.cell is not None:self.cell.append(data)
        def handle_endtag(self,tag):
            if tag in ("th","td") and self.cell is not None:
                self.row.append("".join(self.cell).strip());self.cell=None
            elif tag=="tr" and self.row is not None:
                self.table.append(self.row);self.row=None
            elif tag=="table" and self.table is not None:
                self.tables.append(self.table);self.table=None
    p=Tables();p.feed(raw.decode("utf-8-sig"))
    found=[]
    norm=lambda t:re.sub(r"\s+","",t).replace("（","(").replace("）",")")
    for table in p.tables:
        for i,row in enumerate(table):
            cols=[norm(x) for x in row]
            if "標題(顯示資料日期)" in cols and "利率" in cols:
                found.append((table[i+1:],cols.index("標題(顯示資料日期)"),cols.index("利率")))
    if len(found)!=1:raise ValueError("RATE_HTML_HEADER")
    rows,di,ri=found[0];out={}
    for row in rows:
        if len(row)<=max(di,ri):raise ValueError("RATE_HTML_ROW")
        d=parse_rate_date(row[di]);v=float(row[ri])
        if d in out or not 0<=v<=25 or not math.isfinite(v):raise ValueError("RATE_HTML_DOMAIN")
        out[d]=v
    if not out or list(out)!=sorted(out,reverse=True):raise ValueError("RATE_HTML_ORDER")
    return out

def required_starts(first,last):
    d=iso(first);d+=timedelta(days=(4-d.weekday())%7)
    out=[]
    while d+timedelta(days=7)<=iso(last):
        out.append(d.isoformat());d+=timedelta(days=7)
    return out

def coverage(rates,starts):
    return sum(rate_at(rates,d) is not None for d in starts)

def fetch_rates(first,last,*,download=fetch_bytes):
    """Fixed priority, coverage-only selection; never splice different series."""
    import time
    starts=required_starts(first,last)
    attempts=[];best=None
    def accept(meta,rates):
        nonlocal best
        n=coverage(rates,starts)
        attempts.append({"source":meta["source"],"status":"AVAILABLE","covered":n,"scheduled":len(starts)})
        if best is None or n>best[0]:best=(n,meta,rates)
        return n==len(starts) and bool(starts)
    def failed(url,exc):
        # Never expose a response body, traceback, credentials or arbitrary text.
        code=str(exc)
        if not re.fullmatch(r"RATE_[A-Z0-9_]+",code):code=type(exc).__name__
        attempts.append({"source":url,"status":"FAILED","reason":code})
    for url,daily in ((RATE_URL,False),(DAILY_RATE_URL,True)):
        try:
            meta,rates=parse_rates(download(url),daily=daily)
            if accept(meta,rates):break
        except Exception as exc:failed(url,exc)
    else:
        # Official historical daily page fallback. Strict descending pages,
        # no overlapping rows, bounded page/time budget.
        rates={};pages=[];deadline=time.monotonic()+150
        try:
            for page in range(1,81):
                if time.monotonic()>deadline:raise ValueError("RATE_HTML_TIME_LIMIT")
                url=HTML_RATE_URL.format(page=page)
                raw=download(url);part=parse_html_rates(raw)
                if rates and max(part)>=min(rates):raise ValueError("RATE_HTML_PAGE_OVERLAP")
                rates.update(part)
                pages.append({"page":page,"sha256":hashlib.sha256(raw).hexdigest()})
                if coverage(rates,starts)==len(starts) or (starts and min(rates)<=(iso(starts[0])-timedelta(days=MAX_RATE_AGE)).isoformat()):break
            if not rates:raise ValueError("RATE_EMPTY")
            accept({"status":"AVAILABLE","source":HTML_RATE_URL,"metadata":DAILY_RATE_META,
                    "basis":RATE_BASIS,"raw_sha256":digest(pages),"page_hashes":pages,
                    "first":min(rates),"last":max(rates),"observations":len(rates)},rates)
        except Exception as exc:failed(HTML_RATE_URL,exc)
    if best is None:
        return {"status":"SOURCE_UNAVAILABLE_OR_SCHEMA_MISMATCH","source":RATE_URL,
                "metadata":RATE_META,"basis":RATE_BASIS,"attempts":attempts,
                "scheduled_intervals":len(starts),"covered_intervals":0},{}
    n,meta,rates=best
    return {**meta,"status":"AVAILABLE" if n==len(starts) else "PARTIAL_COVERAGE",
            "attempts":attempts,"scheduled_intervals":len(starts),"covered_intervals":n},rates

def rate_at(rates,start):
    # Strictly earlier observation, no future rates. This is a historical
    # current-vintage proxy; publication timestamp is not certified.
    dates=sorted(rates);i=bisect.bisect_left(dates,start)-1
    if i<0:return None
    d=dates[i];age=(iso(start)-iso(d)).days
    if not 1<=age<=MAX_RATE_AGE:return None
    v=rates[d]
    if not number(v) or not 0<=v<=25:raise ValueError("RATE_DOMAIN")
    return {"rate_date":d,"age_days":age,"annual_percent":v,"weekly_proxy_return":v/100*7/365}

def raw_dict(s):
    return {str(k.date()):float(v) for k,v in s.items()}

def gap_audit(raw,common,resolver=expected):
    ds=sorted(common);out=[]
    for a,b in zip(ds,ds[1:]):
        if (iso(b)-iso(a)).days<=7:continue
        missing=[]
        for t in range(1,(iso(b)-iso(a)).days):
            d=(iso(a)+timedelta(days=t)).isoformat()
            closed=[];absent=[];unverified=[]
            for ticker,series in raw.items():
                if ticker=="FX_USDTWD":
                    if d not in series:unverified.append(ticker)
                elif resolver(ticker,d)!=d:closed.append(ticker)
                elif d not in series:absent.append(ticker)
            missing.append({"date":d,"calendar_closed":closed,"missing_open_session":absent,
                            "fx_missing_calendar_unverified":unverified})
        out.append({"previous_common_mark":a,"next_common_mark":b,"days":(iso(b)-iso(a)).days,
                    "intermediate_days":missing})
    return out

def weighted_value(weights,at,entry,names):
    w=np.asarray([weights[k] for k in names],float)
    p=np.asarray([at[k] for k in names],float)
    q=np.asarray([entry[k] for k in names],float)
    if not np.isfinite(w).all() or np.any(w<-1e-8) or not math.isclose(float(w.sum()),1.,abs_tol=1e-7):
        raise ValueError("WEIGHT_DOMAIN")
    if not np.isfinite(p).all() or not np.isfinite(q).all() or np.any(p<=0) or np.any(q<=0):raise ValueError("PRICE_DOMAIN")
    v=float(w@(p/q))
    if not math.isfinite(v) or v<=0:raise ValueError("NAV_DOMAIN")
    return v

def replay(scenario,common,marks,assets):
    """Same fold target and fees; as-of boundary on execution date is pretrade.
    Reconcile every legacy period before permitting the alternative valuations.
    """
    folds=scenario["folds"];pm=scenario["period_matrix"]
    if tuple(pm["candidate_names"])!=NAMES or not folds:raise ValueError("FOLD_FAMILY")
    ds=pm["dates"];net=np.asarray(pm["net_returns"],float)
    if net.shape!=(len(ds),len(NAMES)):raise ValueError("PERIOD_MATRIX")
    cumulative=np.ones(len(NAMES));states=[];offset=0
    prev_end=None
    for f in folds:
        e=f["execution_date"];end=f["test_end"]
        if prev_end is not None and e!=prev_end:raise ValueError("DISCONTINUOUS_FOLD_EXECUTION")
        if not f["train_end"]<e<f["test_start"]<=end or e not in common:raise ValueError("EXECUTION_IDENTITY")
        test=[d for d in ds if f["test_start"]<=d<=end]
        if not test or test!=ds[offset:offset+len(test)] or test[-1]!=end:raise ValueError("FOLD_COVERAGE")
        if sorted(d for d in common if e<d<=end)!=test:raise ValueError("COMMON_MARK_COVERAGE")
        pre=cumulative.copy();fee=np.array([f["methods"][k]["oneoff_cost_pct"]/100 for k in NAMES])
        if not np.isfinite(fee).all() or np.any(fee<0) or np.any(fee>=1):raise ValueError("FEE_DOMAIN")
        states.append((e,end,pre,fee,f["methods"]))
        for j,d in enumerate(test):
            val=pre*(1-fee)*np.array([weighted_value(f["methods"][k]["target_weights"],common[d],common[e],assets) for k in NAMES])
            prev=pre if j==0 else cumulative
            if not np.allclose(val/prev-1,net[offset+j],atol=1e-10,rtol=1e-8):raise ValueError("LEGACY_PERIOD_RECONCILIATION")
            cumulative=val
        offset+=len(test);prev_end=end
    if offset!=len(ds):raise ValueError("UNCOVERED_PERIOD")
    for i,k in enumerate(NAMES):
        if not math.isclose(float(cumulative[i]),scenario["aggregate"][k]["ending_nav_index"]/100,rel_tol=1e-9,abs_tol=1e-10):
            raise ValueError("LEGACY_NAV_RECONCILIATION")
    rows=[]
    for d,p in marks.items():
        if p is None:rows.append(None);continue
        if d==states[0][0]:rows.append([1.]*len(NAMES));continue
        eligible=[s for s in states if s[0]<d<=s[1]]
        if len(eligible)!=1:raise ValueError("WEEKLY_STATE_IDENTITY")
        e,end,pre,fee,methods=eligible[0]
        # Snapshot before same-date trade; next interval includes its fee.
        v=pre*(1-fee)*np.array([weighted_value(methods[k]["target_weights"],p,common[e],assets) for k in NAMES])
        rows.append(v.tolist())
    return rows

def build_alignment(source,raw,common,rate_meta,rates,*,resolver=expected):
    out={"version":VERSION,**FLAGS,"inference_permission":False,"status":"BLOCKED",
         "mark_policy":MARK_POLICY,"rate":rate_meta,"source_input_sha256":source.get("period_input_sha256"),
         "source_basis":"CURRENT_VINTAGE_DATE_LABELS_NOT_PIT","formal_risk_free_certified":False,
         "scenarios":[],"reason":None,"notes":["Same original strategy weights, trade dates and fees; no refitting or price fills on expected open sessions.",
          "Separate Friday local-close valuation proxy; 08:00 Taipei is a labeling convention, FX provider daily close timestamp not certified.",
          "Carry exchange closes only on calendar-closed dates, maximum 14 days; FX/BTC exact Friday marks. Only the documented same-date CBC FX fallback is permitted.",
          "CBC overnight unsecured interbank rate is a short-rate proxy, not a sovereign risk-free return; use strictly prior observation, simple ACT/365 for seven days.",
          "No price interpolation, no missing-return zero, no formal DSR/PBO permission."]}
    try:
        assets=[r["ticker"] for r in source["config"]["universe"]]
        if len(set(assets))!=len(assets) or set(raw)!=set(assets)|{"FX_USDTWD"}:raise ValueError("RAW_UNIVERSE")
        if tuple(s["cost_multiplier"] for s in source["scenarios"])!=COSTS:raise ValueError("SCENARIOS")
        first=source["scenarios"][0]["start"];last=source["scenarios"][0]["end"]
        if any((s["start"],s["end"])!=(first,last) for s in source["scenarios"]):raise ValueError("SAMPLE_ALIGNMENT")
        # Recompute the same original common input identity, with original column order.
        cd=sorted(common)
        fingerprint={"dates":cd,"columns":assets,"prices":[[common[d][a] for a in assets] for d in cd]}
        if digest(fingerprint)!=source["period_input_sha256"]:raise ValueError("COMMON_INPUT_DIGEST")
        # Verify common-price source arithmetic, not merely an independent date table.
        usd={r["ticker"] for r in source["config"]["universe"] if r["currency"]=="USD"}
        for d in cd:
            for a in assets:
                v=raw[a].get(d);fx=raw["FX_USDTWD"].get(d) if a in usd else 1.
                if not number(v) or not number(fx) or not math.isclose(v*fx,common[d][a],rel_tol=1e-12,abs_tol=1e-12):
                    raise ValueError("RAW_COMMON_PRICE_IDENTITY")
        out["raw_source_sha256"]=digest(raw)
        out["gap_audit"]=gap_audit(raw,[d for d in cd if first<=d<=last],resolver)
        d=iso(first);d+=timedelta(days=(4-d.weekday())%7)
        marks={};audit=[]
        while d<=iso(last):
            day=d.isoformat();local={};checks={}
            for a in [*assets,"FX_USDTWD"]:
                v,check=mark(raw[a],a,day,resolver);local[a]=v;checks[a]=check
            ok=all(v is not None for v in local.values())
            marks[day]={a:local[a]*(local["FX_USDTWD"] if a in usd else 1.) for a in assets} if ok else None
            audit.append({"friday":day,"cutoff_taipei":(d+timedelta(days=1)).isoformat()+"T08:00:00+08:00",
                          "status":"VALUATION_PROXY" if ok else "MISSING_MARK","marks":checks})
            d+=timedelta(days=7)
        out["valuation_audit"]=audit
        days=list(marks)
        # Preserve all dated rate observations in the eligible window so
        # latest-prior selection can be independently reconstructed.
        starts=days[:-1]
        if starts:
            lo=(iso(starts[0])-timedelta(days=MAX_RATE_AGE)).isoformat()
            rate_rows={d:v for d,v in sorted(rates.items()) if lo<=d<starts[-1]}
        else:rate_rows={}
        out["rate_observations"]=rate_rows
        out["rate_observations_sha256"]=digest(rate_rows)
        out["coverage_audit"]={"scheduled_marks":len(days),
             "valid_marks":sum(p is not None for p in marks.values()),
             "official_fx_marks":[r["friday"] for r in audit if r["marks"]["FX_USDTWD"]["status"]=="OFFICIAL_SAME_DATE_FX"],
             "scheduled_intervals":len(starts),"covered_rate_intervals":coverage(rate_rows,starts)}

        for s in source["scenarios"]:
            nav=replay(s,common,marks,assets)
            rows=[]
            for i in range(1,len(days)):
                r=rate_at(rate_rows,days[i-1]);a,b=nav[i-1:i+1]
                ret=(np.asarray(b)/np.asarray(a)-1).tolist() if a is not None and b is not None else None
                if ret is not None and (not all(number(v) and v>-1 for v in ret)):raise ValueError("RETURN_DOMAIN")
                excess=[v-r["weekly_proxy_return"] for v in ret] if ret is not None and r is not None else None
                rows.append({"friday":days[i],"start_friday":days[i-1],"rate":r,"net_returns":ret,"excess_return_proxy":excess})
            out["scenarios"].append({"cost_multiplier":s["cost_multiplier"],"candidate_names":list(NAMES),
                                     "legacy_period_reconciliation":"PASS","weekly_rows":rows})
        out["status"]="RESEARCH_ONLY"
        return out
    except (ValueError,KeyError,TypeError,ArithmeticError,IndexError):
        return {**out,"status":"BLOCKED","reason":"CALENDAR_OR_REPLAY_VALIDATION_FAILED","scenarios":[]}

def contiguous(rows,field):
    segments=[];curr=[]
    for r in rows:
        if r[field] is None:
            if curr:segments.append(curr);curr=[]
        else:
            if curr and iso(r["friday"])-iso(curr[-1]["friday"])!=timedelta(days=7):
                segments.append(curr);curr=[]
            curr.append(r)
    if curr:segments.append(curr)
    return segments

def revalidate(source,aligned):
    """Separate diagnostic; never overwrite v179/v1710 formal gates."""
    out={"version":VERSION,**FLAGS,"inference_permission":False,"formal_confirmation":False,
         "status":"BLOCKED","formal_dsr":None,"formal_pbo":None,"scenarios":[],
         "formal_blockers":["INCOMPLETE_HISTORICAL_SEARCH","UNKNOWN_INDEPENDENT_TRIAL_COUNT",
            "DATE_LABELS_NOT_SYNCHRONIZED_PIT","INTERBANK_RATE_NOT_RISK_FREE","CONTAMINATED_HOLDOUT"]}
    if not aligned:return {**out,"reason":"REGENERATE_OPTIMIZER_WITH_ALIGNMENT"}
    if aligned.get("status")!="RESEARCH_ONLY":return {**out,"reason":aligned.get("reason") or "ALIGNMENT_SOURCE_BLOCKED",
                                                     "rate":aligned.get("rate")}
    try:
        out["trial_audit"]=trial_audit(source)
        if aligned["version"]!=VERSION or aligned["source_input_sha256"]!=source["source_input_sha256"] or aligned["inference_permission"] is not False:
            raise ValueError("ALIGNED_SOURCE_IDENTITY")
        if tuple(s["cost_multiplier"] for s in aligned["scenarios"])!=COSTS:raise ValueError("COST_ALIGNMENT")
        rates=aligned["rate_observations"]
        if not isinstance(rates,dict) or digest(rates)!=aligned["rate_observations_sha256"] or any(iso(d).isoformat()!=d or not number(v) or not 0<=v<=25 for d,v in rates.items()):
            raise ValueError("RATE_OBSERVATION_IDENTITY")
        from econometrics_pbo_v1710 import cscv,PARTITIONS,PRIMARY
        template=None
        for s in aligned["scenarios"]:
            rows=s["weekly_rows"]
            if tuple(s["candidate_names"])!=NAMES or s["legacy_period_reconciliation"]!="PASS":raise ValueError("PATH_IDENTITY")
            for i,r in enumerate(rows):
                d=iso(r["friday"]);p=iso(r["start_friday"])
                if d.weekday()!=4 or d-p!=timedelta(days=7) or (i and rows[i-1]["friday"]!=r["start_friday"]):
                    raise ValueError("WEEK_IDENTITY")
                ret,ex,rate=r["net_returns"],r["excess_return_proxy"],r["rate"]
                if rate!=rate_at(rates,r["start_friday"]):raise ValueError("LATEST_PRIOR_RATE_IDENTITY")
                if ret is not None and (len(ret)!=len(NAMES) or not all(number(v) and v>-1 for v in ret)):raise ValueError("NET_RETURN")
                if rate is not None:
                    age=(p-iso(rate["rate_date"])).days;v=rate["annual_percent"]
                    if age!=rate["age_days"] or not 1<=age<=MAX_RATE_AGE or not number(v) or not 0<=v<=25 or not math.isclose(rate["weekly_proxy_return"],v/100*7/365,abs_tol=1e-14):
                        raise ValueError("RATE_IDENTITY")
                if ret is not None and rate is not None:
                    if ex is None or len(ex)!=len(NAMES) or not all(number(v) and v>-1 for v in ex) or not np.allclose(ex,np.asarray(ret)-rate["weekly_proxy_return"],atol=1e-13,rtol=0):
                        raise ValueError("EXCESS_IDENTITY")
                elif ex is not None:raise ValueError("EXCESS_WITHOUT_SOURCE")
            identity=[(r["friday"],r["start_friday"],r["rate"],r["net_returns"] is None) for r in rows]
            if template is None:template=identity
            elif identity!=template:raise ValueError("COST_WEEK_ALIGNMENT")
            net=contiguous(rows,"net_returns");excess=contiguous(rows,"excess_return_proxy")
            best=max(excess,key=len,default=[])
            r={"cost_multiplier":s["cost_multiplier"],"scheduled_weeks":len(rows),
               "valid_net_weeks":sum(map(len,net)),"valid_excess_weeks":sum(map(len,excess)),
               "longest_net_weeks":max(map(len,net),default=0),"longest_excess_weeks":len(best),
               "conditional_status":"BLOCKED_INSUFFICIENT_CONTIGUOUS_EXCESS_WEEKS","conditional_dsr_grid":[],
               "conditional_pbo":None,"partition_summaries":[]}
            if len(best)>=MIN_WEEKS:
                w=np.asarray([z["excess_return_proxy"] for z in best],float)
                dates=[(iso(z["friday"])-timedelta(days=4)).isoformat() for z in best]
                ms=[moments(w[:,i]) for i in range(len(NAMES))]
                if any(m is None for m in ms):r["conditional_status"]="BLOCKED_DEGENERATE_STRATEGY"
                else:
                    sigma=float(np.std([m["sharpe_zero_rate_proxy"] for m in ms],ddof=1))
                    if sigma>0:
                        grids=[]
                        for i,name in enumerate(NAMES):
                            g=conditional_grid(w[:,i],sigma)
                            for v in g:v["status"]="HYPOTHETICAL_IID_INTERBANK_EXCESS_PROXY"
                            grids.append({"method":name,"sensitivity":g})
                        r["conditional_dsr_grid"]=grids
                    for b in PARTITIONS:
                        p=cscv(w,dates,NAMES,b)
                        summary={k:v for k,v in p.items() if k not in ("splits","failed_splits")}
                        summary["full_split_result_sha256"]=digest(p)
                        summary["failed_split_count"]=len(p.get("failed_splits",[]))
                        r["partition_summaries"].append(summary)
                        if b==PRIMARY:r["conditional_pbo"]=p["conditional_pbo"]
                    r["conditional_status"]=("RETROSPECTIVE_PROXY_DIAGNOSTIC" if r["conditional_dsr_grid"] and r["conditional_pbo"] is not None
                                             else "PARTIAL_OR_BLOCKED_NUMERICAL_DIAGNOSTIC")
            out["scenarios"].append(r)
        return {**out,"status":"READINESS_DIAGNOSTIC","reason":None,"rate":aligned["rate"],
                "aligned_sha256":digest(aligned),"alignment":aligned,
                "notes":["Only fixed-family retrospective proxy diagnostics; no synchronized prices or sovereign risk-free series certified.",
                         "CSCV uses excess-return proxy Sharpe; negative-return statistics refer to excess return in this lane.",
                         "Full split details computed; compact summaries and full-result digests stored to bound archive size."]}
    except (ValueError,KeyError,TypeError,ArithmeticError,IndexError,np.linalg.LinAlgError):
        return {**out,"status":"BLOCKED","reason":"INVALID_ALIGNED_EVIDENCE","scenarios":[]}
