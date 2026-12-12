"""Exact completed UTC spot candles, NAV-only. No USDT, futures, interpolation or trading."""
import math
import pandas as pd

PAIRS={"BTC-USD":("BTC-USD","XBTUSD","XXBTZUSD"),"ETH-USD":("ETH-USD","ETHUSD","XETHZUSD")}
DAY=86400
LOOKBACK=14
MIN_OVERLAP=5
VENUE_MAX_GAP=.005
REFERENCE_MAX_GAP=.01
POLICY="crypto_usd_spot_utc_v2412"

def utc_day(d):
    d=pd.Timestamp(d)
    if d.tzinfo is not None or d!=d.normalize():raise ValueError("UTC_DATE_INVALID")
    return int(d.tz_localize("UTC").timestamp())

def epoch(x):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or int(x)!=x or int(x)%DAY:
        raise ValueError("UTC_BUCKET_INVALID")
    return int(x)

def positive(x):
    if isinstance(x,bool):raise ValueError("CANDLE_INVALID")
    x=float(x)
    if not math.isfinite(x) or x<=0:raise ValueError("CANDLE_INVALID")
    return x

def parse_rows(rows,start,end,now,*,kraken=False):
    if not isinstance(rows,list) or not rows:raise ValueError("CANDLES_UNAVAILABLE")
    if len(rows)>720:raise ValueError("CANDLE_LIMIT")
    if kraken:
        # Kraken explicitly documents the final row as uncommitted.
        stamps=[epoch(r[0]) for r in rows if isinstance(r,list) and len(r)==8]
        if len(stamps)!=len(rows) or stamps!=sorted(set(stamps)):raise ValueError("KRAKEN_ROW_ORDER")
        rows=rows[:-1]
    out={}
    for row in rows:
        if not isinstance(row,list) or len(row) not in ((8,) if kraken else (5,6)):
            raise ValueError("CANDLE_SCHEMA")
        ts=epoch(row[0])
        if ts<start or ts>=end or ts+DAY>now:continue
        if kraken:
            o,h,l,c=map(positive,row[1:5])
            positive(row[6]);positive(row[7])
        else:
            l,h,o,c=map(positive,row[1:5])
            if len(row)==6:positive(row[5])
        if not l<=min(o,c)<=max(o,c)<=h or ts in out:raise ValueError("CANDLE_CONFLICT")
        out[ts]=c
    return pd.Series({pd.Timestamp(t,unit="s"):v for t,v in out.items()},dtype=float).sort_index()

def get_json(url,params):
    import requests
    response=requests.get(url,params=params,timeout=20,headers={"User-Agent":"NAV-Research/2.4.13","Accept":"application/json"})
    response.raise_for_status()
    return response.json()

def fetch_coinbase(symbol,start,end,now,*,request=get_json):
    product,_,_=PAIRS[symbol]
    root="https://api.exchange.coinbase.com/products/"+product
    identity=request(root,{})
    if not isinstance(identity,dict) or identity.get("id")!=product or identity.get("base_currency")!=product.split("-")[0] or identity.get("quote_currency")!="USD":
        raise ValueError("COINBASE_IDENTITY")
    rows=request(root+"/candles",{"start":pd.Timestamp(start,unit="s",tz="UTC").isoformat(),"end":pd.Timestamp(end,unit="s",tz="UTC").isoformat(),"granularity":DAY})
    return parse_rows(rows,start,end,now)

def fetch_kraken(symbol,start,end,now,*,request=get_json):
    _,pair,key=PAIRS[symbol]
    root="https://api.kraken.com/0/public/"
    identity=request(root+"AssetPairs",{"pair":pair})
    expected_base="XXBT" if symbol=="BTC-USD" else "XETH"
    if not isinstance(identity,dict) or identity.get("error")!=[] or set(identity.get("result",{}))!={key}:
        raise ValueError("KRAKEN_IDENTITY")
    meta=identity["result"][key]
    if meta.get("altname")!=pair or meta.get("base")!=expected_base or meta.get("quote")!="ZUSD":
        raise ValueError("KRAKEN_IDENTITY")
    data=request(root+"OHLC",{"pair":pair,"interval":1440,"since":start})
    if not isinstance(data,dict) or data.get("error")!=[] or set(data.get("result",{}))!={key,"last"}:
        raise ValueError("KRAKEN_IDENTITY")
    return parse_rows(data["result"][key],start,end,now,kraken=True)

def symmetric_gap(a,b):
    a=positive(a);b=positive(b)
    return abs(a-b)/((a+b)/2)

def verified_close(primary,cb,kr,expected):
    if expected not in cb.index or expected not in kr.index:
        raise ValueError("EXACT_SESSION_MISSING")
    if any(not p.index.is_unique or not p.index.is_monotonic_increasing for p in (primary,cb,kr)):
        raise ValueError("CANDLE_CONFLICT")
    overlap=primary.index.intersection(cb.index).intersection(kr.index)
    overlap=overlap[(overlap>=expected-pd.Timedelta(days=LOOKBACK))&(overlap<expected)]
    if len(overlap)<MIN_OVERLAP:raise ValueError("OVERLAP_INSUFFICIENT")
    venue=max(symmetric_gap(cb.loc[d],kr.loc[d]) for d in [*overlap,expected])
    ref=max(symmetric_gap(primary.loc[d],p.loc[d]) for d in overlap for p in (cb,kr))
    if venue>VENUE_MAX_GAP:raise ValueError("CROSS_VENUE_GAP")
    if ref>REFERENCE_MAX_GAP:raise ValueError("REFERENCE_GAP")
    return {"overlap_count":len(overlap),"venue_max_gap":venue,"reference_max_gap":ref,
            "target_gap":symmetric_gap(cb.loc[expected],kr.loc[expected]),
            "coinbase_close":float(cb.loc[expected]),"kraken_close":float(kr.loc[expected])}

def recover_crypto(symbol,primary,expected,*,coinbase=None,kraken=None,clock=None):
    coinbase=coinbase or fetch_coinbase;kraken=kraken or fetch_kraken
    receipt={"source":"Coinbase Exchange + Kraken spot USD","status":"UNRECOVERED","policy":POLICY}
    if symbol not in PAIRS:return None,{**receipt,"reason":"UNSUPPORTED_IDENTITY"}
    now=pd.Timestamp((clock or (lambda:pd.Timestamp.now(tz="UTC")))())
    if now.tzinfo is None:return None,{**receipt,"reason":"CLOCK_UNVERIFIED"}
    start=utc_day(expected-pd.Timedelta(days=LOOKBACK));end=utc_day(expected)+DAY
    if now.timestamp()<end:return None,{**receipt,"reason":"UTC_DAY_INCOMPLETE"}
    stage="COINBASE"
    try:
        cb=coinbase(symbol,start,end,int(now.timestamp()))
        stage="KRAKEN";kr=kraken(symbol,start,end,int(now.timestamp()))
        stage="CROSS_CHECK";evidence=verified_close(primary,cb,kr,expected)
        receipt.update(status="RECOVERED",overlap_count=evidence["overlap_count"],venue_max_gap=evidence["venue_max_gap"],reference_max_gap=evidence["reference_max_gap"],target_gap=evidence["target_gap"])
        proof={"version":"2.4.13","policy":POLICY,"source":"Coinbase Exchange spot USD","cross_check_source":"Kraken spot USD",
               "instrument_id":symbol,"currency":"USD","basis":"completed_utc_spot_close",
               "expected_session":str(expected.date()),"bucket_start_utc":utc_day(expected),"bucket_end_utc":end,
               "venue_limit":VENUE_MAX_GAP,"reference_limit":REFERENCE_MAX_GAP,**evidence}
        return proof,receipt
    except Exception as exc:
        allowed={"EXACT_SESSION_MISSING","CROSS_VENUE_GAP","REFERENCE_GAP","OVERLAP_INSUFFICIENT","CANDLE_CONFLICT","COINBASE_IDENTITY","KRAKEN_IDENTITY","UTC_BUCKET_INVALID","CANDLE_INVALID","CANDLE_SCHEMA","KRAKEN_ROW_ORDER","CANDLES_UNAVAILABLE","CANDLE_LIMIT"}
        reason=str(exc) if str(exc) in allowed else stage+"_UNAVAILABLE"
        return None,{**receipt,"reason":reason}

def validate_crypto_receipt(h,expected,stamp,price):
    """Validate stored source proof without network access; historical marks unchanged."""
    proof=h.get("quote_recovery")
    if not isinstance(proof,dict):raise ValueError("Crypto recovery receipt missing")
    start=utc_day(expected);end=start+DAY
    if (h.get("category")!="加密貨幣" or h.get("instrument_id") not in PAIRS
        or proof.get("version")!="2.4.13" or proof.get("policy")!=POLICY
        or proof.get("instrument_id")!=h["instrument_id"] or proof.get("currency")!="USD"
        or proof.get("basis")!="completed_utc_spot_close" or proof.get("source")!="Coinbase Exchange spot USD"
        or proof.get("cross_check_source")!="Kraken spot USD" or proof.get("expected_session")!=str(expected.date())
        or proof.get("bucket_start_utc")!=start or proof.get("bucket_end_utc")!=end or stamp.timestamp()<end
        or proof.get("venue_limit")!=VENUE_MAX_GAP or proof.get("reference_limit")!=REFERENCE_MAX_GAP
        or type(proof.get("overlap_count")) is not int or not MIN_OVERLAP<=proof["overlap_count"]<=LOOKBACK):
        raise ValueError("Crypto recovery provenance mismatch")
    cb=positive(proof["coinbase_close"]);kr=positive(proof["kraken_close"])
    target=symmetric_gap(cb,kr)
    if cb!=price or target>VENUE_MAX_GAP:raise ValueError("Crypto target close conflict")
    for field,limit in (("venue_max_gap",VENUE_MAX_GAP),("reference_max_gap",REFERENCE_MAX_GAP),("target_gap",VENUE_MAX_GAP)):
        x=proof.get(field)
        if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or not 0<=x<=limit:
            raise ValueError("Crypto recovery gap conflict")
    if abs(proof["target_gap"]-target)>1e-12 or proof["venue_max_gap"]+1e-12<target:raise ValueError("Crypto gap receipt mismatch")
