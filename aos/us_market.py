import json
from datetime import date, datetime, timedelta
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


def capture_days(now):
    today = now.date()
    end = today if now.hour >= 17 else today - timedelta(days=1)
    cal = exchange_calendars.get_calendar("XNYS")
    return [d.date() for d in reversed(cal.sessions_in_range(today - timedelta(days=7), end))]


def observation(day, metric, source):
    if metric not in FACTORS:
        return [day.isoformat(), quote(source, SYMBOLS[metric], day)]
    header, *rows = source.splitlines()
    dated = [row for row in rows if date.fromisoformat(row.split(",", 1)[0]) <= day]
    stamp, val = macro.fred(metric, "\n".join([header, *dated]), (day + timedelta(days=1)).isoformat())
    if Decimal(val) <= 0:
        raise ValueError("Invalid factor")
    return [stamp, val]


def fetch(metric, oldest, newest):
    if metric in FACTORS:
        start = oldest - timedelta(days=13)
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={metric}&cosd={start}&coed={newest}"
    else:
        url = "https://query1.finance.yahoo.com/v8/finance/chart/" + encode(SYMBOLS[metric]) + "?interval=1d&range=1mo"
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 AOS-Research/1.0"})
    try:
        status, body, _ = _download(request, 524288, timeout=45 if metric in FACTORS else 15)
    except TimeoutError:
        if metric not in FACTORS:
            raise
        with writer() as conn:
            installed, = conn.execute("select to_regprocedure('aos_close.us_fred_cache(text)') is not null").fetchone()
            cached = conn.execute("select * from aos_close.us_fred_cache(%s)", (metric,)).fetchone() if installed else None
        if not cached:
            raise
        print("FRED_TIMEOUT_CACHE", metric)
        return cached
    if status != 200:
        print("SOURCE_HTTP", metric, status)
        raise ValueError("Source unavailable")
    source = body.decode("utf-8-sig") if metric in FACTORS else json.loads(body)
    return source, sha256(body).hexdigest()


def main():
    now = datetime.now(NY)
    days = capture_days(now)
    with writer() as conn:
        installed, = conn.execute("select to_regprocedure('aos_close.us_complete_days()') is not null").fetchone()
        if installed:
            complete = {row[0] for row in conn.execute("select * from aos_close.us_complete_days()")}
            days = [d for d in days if d not in complete]
        else:
            print("BACKFILL_NOT_INSTALLED")
            days = [d for d in days if d == now.date()]
    if not days:
        print("NO_CAPTURE_NEEDED", now.date())
        return
    batches = {day: {} for day in days}
    for key in (*SYMBOLS, *FACTORS):
        try:
            source, digest = fetch(key, days[-1], days[0])
        except (ValueError, OSError) as error:
            print("MISSING", key, type(error).__name__)
            continue
        for day, values in batches.items():
            try:
                values[key] = [*observation(day, key, source), digest]
            except (ValueError, KeyError, TypeError, OverflowError, OSError):
                print("MISSING", day, key)
    incomplete = False
    for day, values in batches.items():
        if not values:
            incomplete = True
            continue
        with writer() as conn:
            count, = conn.execute("select aos_close.us_store(%s,%s::jsonb,%s::jsonb)",
                                  (day, json.dumps(sessions(day)), json.dumps(values))).fetchone()
        print("US_CLOSE" if day == now.date() else "US_BACKFILL", day, count)
        incomplete |= count != len(SYMBOLS) + len(FACTORS)
    if incomplete:
        raise SystemExit("Incomplete US close")


if __name__ == "__main__":
    main()
