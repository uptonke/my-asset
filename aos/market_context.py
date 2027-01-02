import argparse
from datetime import date, datetime
from decimal import Decimal
import json
import os
from pathlib import Path
import re
from urllib.request import Request

from . import macro, tw_close, tw_history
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


def history_enabled():
    return os.getenv("AOS_TW_HISTORY_ENABLED") == "true" and os.getenv("AOS_MACRO_ENABLED") == "true"


def capture(root, day):
    extra = tw_history.urls(day) if history_enabled() else {}
    urls = URLS | extra
    for source in [*dict.fromkeys(map(feed, sources())), *extra]:
        try:
            url = urls[source].format(day=day.replace("-", "")) if source in urls else liquidity_url(source, day)
            status, body, _ = download(url)
            if status == 200:
                (root / source).write_bytes(body)
        except (OSError, ValueError):
            print(source, "UNAVAILABLE")


LABELS = {
    "BFI82U": "上市法人", "CBC": "央行匯率", "OMO": "央行定存單", "CNA_FX": "台北外匯成交額",
    "DGS2": "美債 2 年", "DGS10": "美債 10 年", "DTWEXBGS": "廣義美元", "DCOILWTICO": "WTI",
    "CHIP": "半導體類指數", "EXPORT": "出口", "CPI": "消費者物價", "IP": "工業生產", "UNEMP": "失業率",
}


def summary(day, slot, lines):
    report = [f"### 市場資料交付 · {day}（臺北）· {slot}", "", *lines, ""]
    if path := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as output:
            print("\n".join(report), file=output)
    else:
        print("\n".join(report))


def skipped(day, slot):
    enabled = [name for name in ("AOS_MACRO_ENABLED", "AOS_LIQUIDITY_ENABLED") if os.getenv(name) == "true"]
    if not enabled:
        summary(day, slot, ["市場資料未啟用。"])
        return
    message = "、".join(enabled) + " 已開啟，但市場資料全部跳過。請確認 AOS_MARKET_CONTEXT_ENABLED=true。"
    summary(day, slot, [message])
    print("::error title=市場資料開關不一致::" + message)
    raise RuntimeError("CONTEXT_SWITCH")


def receipt(day, slot, statuses):
    delivered = sum(s in ("PRESENT", "STORED") for s in statuses.values())
    missing = [key for key, s in statuses.items() if s not in ("PRESENT", "STORED", "CLOSED")]
    lines = [f"已確認入庫 {delivered}/{len(statuses)} 項（僅計已啟用來源）。入庫日不代表觀測日。"]
    if missing:
        timing = "等待 18:00 補試" if slot == "primary" else "補試後仍缺件"
        message = timing + " · " + "、".join(missing)
        lines.append(message)
        level = "warning" if slot == "primary" else "error"
        print(f"::{level} title=市場資料缺件::{message}")
    lines.extend(["", "| 指標 | 來源 | 交付狀態 |", "|---|---|---|"])
    states = {"PRESENT": "已存在", "STORED": "本次入庫", "CLOSED": "休市或週末",
              "INVALID": "驗證失敗", "MISSING": "未取得", "DISABLED": "未啟用"}
    for key, label in LABELS.items():
        state = states.get(statuses.get(key, "DISABLED"), "未確認")
        lines.append(f"| {label} | {key} | {state} |")
    summary(day, slot, lines)
    if missing and slot == "retry":
        raise RuntimeError("MISSING_CONTEXT " + ",".join(missing))


def store(root, day, slot):
    statuses = {}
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
            statuses[source] = "INVALID" if status == "MISSING" and path.exists() else status
    for source, status in statuses.items():
        print(day, source, status)
    if history_enabled():
        with writer() as conn:
            tw_history.store(conn, root, day)
    receipt(day, slot, statuses)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["capture", "store", "skipped"])
    parser.add_argument("slot", choices=["primary", "retry"])
    args = parser.parse_args()
    day = window(datetime.now(TAIPEI), args.slot)
    root = Path("market-" + day)
    if args.step == "skipped":
        skipped(day, args.slot)
    elif args.step == "capture":
        root.mkdir()
        capture(root, day)
    else:
        store(root, day, args.slot)
