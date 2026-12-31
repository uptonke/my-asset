from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import partial
import json
import re

from . import tw_close

FRED = ("DGS2", "DGS10", "DTWEXBGS", "DCOILWTICO")
MONTHLY = {"EXPORT": "出口值", "CPI": "消費者物價指數", "IP": "工業生產指數", "UNEMP": "失業率"}
MOEA = "https://www.moea.gov.tw/Mns/dos/home/Home.aspx"


def fred(source, text, day):
    rows = text.splitlines()
    if not rows or rows[0] != "observation_date," + source:
        raise ValueError(source)
    today = date.fromisoformat(day)
    previous = None
    result = None
    for row in rows[1:]:
        stamp, value = row.split(",")
        observed = date.fromisoformat(stamp)
        if stamp != observed.isoformat() or observed >= today or (previous and observed <= previous):
            raise ValueError(source)
        previous = observed
        if value and today - observed <= timedelta(days=14):
            if not re.fullmatch(r"-?[0-9]{1,6}(?:\.[0-9]{1,6})?", value):
                raise ValueError(source)
            if source == "DTWEXBGS":
                tw_close.price(value)
            result = [stamp, value]
    if result is None:
        raise ValueError(source)
    return result


def chip(text, day):
    doc = json.loads(text, object_pairs_hook=tw_close.unique_fields)
    rows = tw_close.extract_rows(tw_close.INDEX, doc)
    if doc["date"] != day.replace("-", ""):
        raise ValueError("CHIP")
    value, = [r["收盤指數"] for r in rows if r["指數"] == "半導體類指數"]
    level = tw_close._strip_grouped_decimal(value)
    if Decimal(level) >= 1000000:
        raise ValueError("CHIP")
    return [day, level]


def monthly(source, text, day):
    rows = re.split(r'<div [^>]*class="divStatsIndexRow(?: divAltRow)?">', text)[1:]
    cells = [" ".join(re.sub("<[^>]+>", " ", row).split()) for row in rows]
    label = MONTHLY[source]
    row, = [cell for cell in cells if f" {label} " in cell]
    unit = {"EXPORT": "億美元", "UNEMP": "%"}.get(source, "")
    pattern = (rf"([0-9]{{3}})年([0-9]{{1,2}})月 {label} ([0-9]{{1,2}}/[0-9]{{1,2}}/[0-9]{{4}})發布 "
               rf"([0-9.,]+){unit}(?: |$)")
    match = re.match(pattern, row.replace("％", "%"))
    if not match:
        raise ValueError(source)
    year, month, stamp, value = match.groups()
    period = date(int(year)+1911, int(month), 1)
    released = datetime.strptime(stamp, "%m/%d/%Y").date()
    today = date.fromisoformat(day)
    if not today - timedelta(days=92) <= period < released.replace(day=1) <= released <= today:
        raise ValueError(source)
    result = [period.isoformat(), released.isoformat(), tw_close._strip_grouped_decimal(value)]
    if source == "UNEMP":
        if Decimal(result[2]) > 100:
            raise ValueError(source)
        return result
    rate, = re.findall(r"^(-?[0-9]{1,4}(?:\.[0-9]{1,4})?)[％%](?: |$)", row[match.end():])
    if Decimal(rate) < -100:
        raise ValueError(source)
    return result + [rate]


def parsers():
    return {**{k: partial(fred, k) for k in FRED}, "CHIP": chip,
            **{k: partial(monthly, k) for k in MONTHLY}}
