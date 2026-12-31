import argparse
from datetime import datetime
import json
from pathlib import Path
import re

from . import public_monitor as monitor
from .close_delivery import window, writer
from .tw_close import TAIPEI, _strip_grouped_int, unique_fields

URLS = {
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


def capture(root, day):
    for source, url in URLS.items():
        try:
            status, body, _ = monitor._download(url.format(day=day.replace("-", "")), 524288)
            if status == 200:
                (root / source).write_bytes(body)
        except OSError:
            print(source, "UNAVAILABLE")


def store(root, day, slot):
    missing = []
    with writer() as conn:
        for source, parse in (("BFI82U", institutions), ("CBC", fx)):
            path = root / source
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
