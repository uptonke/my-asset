from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
import json
import re

from . import tw_close


def urls(day):
    today = date.fromisoformat(day)
    months = {(today-timedelta(days=i)).strftime("%Y%m01") for i in range(1, 91)}
    return {
        **{"TWSE-"+month: "https://www.twse.com.tw/rwd/zh/TAIEX/MI_5MINS_HIST?date="+month+"&response=json"
           for month in sorted(months)},
        **{f"CBC-{page}": f"https://www.cbc.gov.tw/tw/lp-645-1-{page}-20.html" for page in range(2, 5)},
    }


def closes(text, month):
    doc = json.loads(text, object_pairs_hook=tw_close.unique_fields)
    if doc == {"stat": "很抱歉，沒有符合條件的資料!", "total": 0}:
        return
    if (doc["stat"] != "OK" or doc["date"] != month or
            doc["fields"] != ["日期", "開盤指數", "最高指數", "最低指數", "收盤指數"] or
            doc["title"].strip() != f"{int(month[:4])-1911}年{month[4:6]}月 發行量加權股價指數歷史資料"):
        raise ValueError("TWSE_MONTH")
    for stamp, opening, high, low, closing in doc["data"]:
        year, m, d = stamp.split("/")
        observed = date(int(year)+1911, int(m), int(d))
        if observed.strftime("%Y%m01") != month:
            raise ValueError("TWSE_DATE")
        o, h, l, c = map(tw_close._strip_grouped_decimal, (opening, high, low, closing))
        if not all(Decimal(l) <= Decimal(v) <= Decimal(h) for v in (o, c)):
            raise ValueError("TWSE_RANGE")
        yield observed.isoformat(), c


def parse(name, text, day):
    today = date.fromisoformat(day)
    if name.startswith("TWSE-"):
        rows = closes(text, name[5:])
    elif name.startswith("CBC"):
        pattern = (r'<tr>\s*<td data-th="標題\(日期\)"><span>([0-9]{4}/[0-9]{2}/[0-9]{2})</span></td>'
                   r'\s*<td data-th="NTD/USD"><span>([1-9][0-9]{0,2}\.[0-9]{3})</span></td>\s*</tr>')
        rows = ((stamp.replace("/", "-"), value) for stamp, value in reversed(re.findall(pattern, text)))
    else:
        lines = text.splitlines()
        if not lines or lines[0] != "observation_date,"+name:
            raise ValueError("FRED_HEADER")
        rows = (line.split(",") for line in lines[1:])
    series = {}
    previous = None
    for stamp, value in rows:
        observed = date.fromisoformat(stamp)
        if stamp != observed.isoformat() or observed > today or (previous and observed <= previous):
            raise ValueError("HISTORY_DATE")
        previous = observed
        if not value or not 1 <= (today-observed).days <= 90:
            continue
        if not name.startswith("TWSE-") and not re.fullmatch(r"-?[0-9]{1,6}(?:\.[0-9]{1,6})?", value):
            raise ValueError("HISTORY_VALUE")
        if name != "DCOILWTICO" or Decimal(value) > 0:
            series[stamp] = value
    return series


def store(conn, root, day):
    for name in [*urls(day), "CBC", "DGS2", "DGS10", "DCOILWTICO"]:
        path = root / name
        if not path.exists():
            print(day, name, "MISSING")
            continue
        body = path.read_bytes()
        try:
            series = parse(name, body.decode(), day)
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
            print(day, name, "INVALID")
            continue
        if not series:
            print(day, name, "EMPTY")
            continue
        count = conn.execute("select aos_close.tw_history_store(%s,%s,%s::jsonb,%s)",
                             (day, name.split("-")[0], json.dumps(series), sha256(body).hexdigest())).fetchone()[0]
        print(day, name, "RECOVERED", count)
