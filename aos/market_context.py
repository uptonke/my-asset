import argparse
from datetime import date, datetime
from decimal import Decimal
import json
import os
from pathlib import Path
import re
from urllib.request import Request

from . import macro, tw_close
from . import public_monitor as monitor
from .close_delivery import window, writer
from .tw_close import TAIPEI, _strip_grouped_int, unique_fields

URLS = {
    **{key: "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + key for key in macro.FRED},
    "MOEA": macro.MOEA,
    "CHIP": tw_close.URLS[tw_close.INDEX].replace("{ymd}", "{day}"),
    "BFI82U": "https://www.twse.com.tw/rwd/zh/fund/BFI82U?date={day}&response=json",
    "CBC": "https://www.cbc.gov.tw/tw/lp-645-1.html",
}


def institutions(text, day):
    doc = json.loads(text, object_pairs_hook=unique_fields)
    labels = ["自營商(自行買賣)", "自營商(避險)", "投信", "外資及陸資(不含外資自營商)", "外資自營商", "合計"]
    if (doc["stat"] != "OK" or doc["date"] != day.replace("-", "") or
            doc["fields"] != ["單位名稱", "買進金額", "賣出金額", "買賣差額"] or len(doc["data"]) != len(labels)):
        raise ValueError("BFI82U_SCHEMA")
    rows = {}
    for name, buy, sell, net in doc["data"]:
        b, s = int(_strip_grouped_int(buy)), int(_strip_grouped_int(sell))
        signed = ("-" if net.startswith("-") else "") + _strip_grouped_int(net.removeprefix("-"))
        if name not in labels or name in rows or str(b-s) != signed:
            raise ValueError("BFI82U_ROW")
        rows[name] = b, s, b-s
    own, hedge, trust, foreign, _, total = [rows[k] for k in labels]
    if tuple(map(sum, zip(own, hedge, trust, foreign))) != total:
        raise ValueError("BFI82U_TOTAL")
    return list(map(str, (foreign[2], trust[2], own[2]+hedge[2], total[2])))


def fx(text, day):
    pattern = (r'<tr>\s*<td data-th="標題\(日期\)"><span>' + day.replace("-", "/") +
               r'</span></td>\s*<td data-th="NTD/USD"><span>([1-9][0-9]{0,2}\.[0-9]{3})</span></td>\s*</tr>')
    rate, = re.findall(pattern, text)
    return [rate]


def omo(text, day):
    d = date.fromisoformat(day)
    month = f"{d.year-1911}年{d.month}月"
    number = r"[0-9]{1,3}(?:,[0-9]{3}){0,3}\.[0-9]{2}"
    amount, delta = f"({number})", f"(-?{number})"
    pattern = (rf"二、{month}本行定期存單到期與發行情形 單位\(億元\) {d.month}月{d.day}日 {d.month}月1日至{d.day}日 "
               rf"到期金額\(1\) {amount} {amount} 發行金額\(2\) {amount} {amount} "
               rf"增減比較\(2\)-\(1\) {delta} {delta} 三、截至{month}{d.day}日止，本行定期存單未到期餘額為{amount}億元，")
    content = " ".join(re.sub(r"<[^>]+>", " ", text).split())
    total, = re.findall("發行金額合計 " + amount + " ", content)
    row, = re.findall(pattern, content)
    if total != row[2]:
        raise ValueError("OMO_TOTAL")
    due, monthly_due, issued, monthly, net, cumulative, balance = [Decimal(v.replace(",", "")) for v in row]
    if issued - due != net or monthly - monthly_due != cumulative or monthly < issued or monthly_due < due:
        raise ValueError("OMO_NET")
    return list(map(str, (issued, due, net, monthly, monthly_due, cumulative, balance)))


def volume(text, day):
    stamp, = re.findall(r'"datePublished":"([0-9-]+)T1[6-9]:[0-5][0-9]:[0-5][0-9]\+08:00"', text)
    if stamp != day:
        raise ValueError("VOLUME_DAY")
    value, = re.findall(r'<meta name="description" content="台北外匯市場新台幣兌美元今天收盤收[0-9.]+元，'
                        r'(?:[升貶][0-9.]+分|持平)，成交金額([1-9][0-9]{0,2}(?:\.[0-9]{1,2})?)億美元。"', text)
    return [value]


def download(url):
    if url.startswith("https://www.cna.com.tw/") or url == macro.MOEA:
        url = Request(url, headers={"User-Agent": "AOS-MarketContext/1.0 (+https://github.com/uptonke/my-asset)"})
    return monitor._download(url, 524288)


def liquidity_url(source, day):
    d = date.fromisoformat(day)
    if source == "OMO":
        host = "https://www.cbc.gov.tw"
        listing = host + "/tw/lp-1163-1.html"
        pattern = (r'<a href="(/tw/cp-1163-[0-9]+-[a-z0-9]+-1\.html)" title="'
                   rf'{d.year-1911}年{d.month}月{d.day}日中央銀行公開市場操作資訊">')
    else:
        host = "https://www.cna.com.tw"
        listing = host + "/tag/32779/"
        pattern = (r'"name":"新台幣(?:[升貶][0-9.]+分|持平)　收[0-9.]+元","url":"https://www\.cna\.com\.tw'
                   rf'(/news/afe/{d:%Y%m%d}[0-9]{{4}}\.aspx)"')
    status, body, _ = download(listing)
    if status != 200:
        raise OSError("LISTING")
    path, = re.findall(pattern, body.decode())
    return host + path


def sources():
    parsers = {"BFI82U": institutions, "CBC": fx}
    if os.getenv("AOS_LIQUIDITY_ENABLED") == "true":
        parsers.update(OMO=omo, CNA_FX=volume)
    if os.getenv("AOS_MACRO_ENABLED") == "true":
        parsers.update(macro.parsers())
    return parsers


def feed(source):
    return "MOEA" if source in macro.MONTHLY else source


def capture(root, day):
    for source in dict.fromkeys(map(feed, sources())):
        try:
            url = URLS[source].format(day=day.replace("-", "")) if source in URLS else liquidity_url(source, day)
            status, body, _ = download(url)
            if status == 200:
                (root / source).write_bytes(body)
        except (OSError, ValueError):
            print(source, "UNAVAILABLE")


def store(root, day, slot):
    missing = []
    with writer() as conn:
        for source, parse in sources().items():
            path = root / feed(source)
            body = path.read_bytes() if path.exists() else b""
            try:
                values = parse(body.decode(), day)
            except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
                values, body = None, None
            status = conn.execute("select aos_close.context_store(%s,%s,%s,%s)",
                                  (day, source, values, body)).fetchone()[0]
            print(day, source, status)
            if status not in ("PRESENT", "STORED", "CLOSED"):
                missing.append(source)
    if missing and slot == "retry":
        raise RuntimeError("MISSING_CONTEXT " + ",".join(missing))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["capture", "store"])
    parser.add_argument("slot", choices=["primary", "retry"])
    args = parser.parse_args()
    day = window(datetime.now(TAIPEI), args.slot)
    root = Path("market-" + day)
    if args.step == "capture":
        root.mkdir()
        capture(root, day)
    else:
        store(root, day, args.slot)
