import json
from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from urllib.parse import quote as encode
from urllib.request import Request
from zoneinfo import ZoneInfo

import exchange_calendars

from . import macro
from .close_delivery import writer
from .public_monitor import _download

NY = ZoneInfo("America/New_York")
SYMBOLS = {"SPX": "^GSPC", "IXIC": "^IXIC", "VIX": "^VIX",
           **{k: k for k in "XLK XLE XLF XLV XLY XLP XLI XLU XLRE XLB XLC".split()}}
FACTORS = ("DGS2", "DGS10", "DTWEXBGS")


def sessions(day):
    cal = exchange_calendars.get_calendar("XNYS")
    return {d.date().isoformat(): [cal.session_open(d).strftime("%H:%M"), cal.session_close(d).strftime("%H:%M")]
            for d in cal.sessions_in_range(day, day + timedelta(days=42))}


def quote(doc, symbol, day):
    chart = doc["chart"]
    row, = chart["result"]
    if chart["error"] is not None or row["meta"]["symbol"] != symbol or row["meta"]["currency"] != "USD":
        raise ValueError("Identity")
    series, = row["indicators"]["quote"]
    value, = [price for stamp, price in zip(row["timestamp"], series["close"], strict=True)
              if datetime.fromtimestamp(stamp, NY).date() == day]
    if type(value) not in (float, int) or not 0 < value < 1e8:
        raise ValueError("Close")
    precision = row["meta"]["priceHint"]
    if type(precision) is not int or not 1 <= precision <= 6:
        raise ValueError("Precision")
    close = Decimal(str(value)).quantize(Decimal(1).scaleb(-precision))
    if close <= 0:
        raise ValueError("Close")
    return format(close, "f")


def observe(day, metric):
    if metric in FACTORS:
        url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + metric
    else:
        url = "https://query1.finance.yahoo.com/v8/finance/chart/" + encode(SYMBOLS[metric]) + "?interval=1d&range=1d"
    status, body, _ = _download(Request(url, headers={"User-Agent": "Mozilla/5.0 AOS-Research/1.0"}), 524288)
    if status != 200:
        raise ValueError("Source unavailable")
    if metric in FACTORS:
        stamp, val = macro.fred(metric, body.decode("utf-8-sig"), (day + timedelta(days=1)).isoformat())
        if Decimal(val) <= 0:
            raise ValueError("Invalid factor")
    else:
        stamp, val = day.isoformat(), quote(json.loads(body), SYMBOLS[metric], day)
    return [stamp, val, sha256(body).hexdigest()]


def main():
    now = datetime.now(NY)
    day = now.date()
    calendar = sessions(day)
    if day.isoformat() not in calendar:
        print("NO_SESSION", day)
        return
    if now.hour < 17:
        raise SystemExit("Before settlement window")
    values = {}
    for key in (*SYMBOLS, *FACTORS):
        try:
            values[key] = observe(day, key)
        except (ValueError, KeyError, TypeError, OSError, OverflowError):
            print("MISSING", key)
    with writer() as conn:
        count, = conn.execute("select aos_close.us_store(%s,%s::jsonb,%s::jsonb)",
                              (day, json.dumps(calendar), json.dumps(values))).fetchone()
    print("US_CLOSE", day, count)
    if count != len(SYMBOLS) + len(FACTORS):
        raise SystemExit("Incomplete US close")


if __name__ == "__main__":
    main()
