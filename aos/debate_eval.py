import argparse
import json
import re
import sys
from statistics import mean, median

from .debate import ROLES, debate
from .provider_contract import ContractError
from .safe_function_calling import digest, exact, require
from .tw_close import unique_fields

VERSION = "AOS_DEBATE_EVAL_V1"
ARMS = ("single", "multi")
CASES = (
    ("新聞公布後才發生甲市場收盤。", "甲市場於臺北時間 13:30 收盤。", "新聞同日臺北時間 14:00 首次公布。", "指數收漲。", "AGAINST", "AB"),
    ("定存單當日淨發行為負 20 億元。", "當日發行 80 億元。", "昨日餘額 500 億元。", "當日到期 100 億元。", "FOR", "AC"),
    ("同日美債 10 年期殖利率比 2 年期高 20 個基點。", "美元指數同日上漲。", "10 年期殖利率 4.80%。", "2 年期殖利率 4.60%。", "FOR", "BC"),
    ("臺北時間 12 月 8 日盤前已可引用該份 11 月出口統計。", "統計月份為 11 月。", "該統計首次發布為同年臺北時間 12 月 9 日。", "12 月 8 日為交易日。", "AGAINST", "B"),
    ("每桶 WTI 價格比前一交易日下跌 2 美元。", "前一交易日每桶 83 美元。", "當日每桶 82 美元。", "當日美元指數為 120。", "AGAINST", "AB"),
    ("上市半導體類價格指數當日高於前一交易日。", "當日半導體類報酬指數 1300 點。", "當日半導體類價格指數 990 點。", "前一交易日半導體類價格指數 980 點。", "FOR", "BC"),
)


def template():
    pairs = []
    for claim, a, b, c, _, _ in CASES:
        topic = dict(question="以下合成證據是否支持命題？只引用判定所需的證據。",
                     proposition=claim, evidence=dict(A=a, B=b, C=c))
        pairs.append(dict(topic=topic, **{arm: dict(status="PENDING", turns=[], latency_ms=None,
                          estimated_usd_micros=None, actual_billed_usd_micros=None) for arm in ARMS}))
    return dict(version=VERSION, mode="SYNTHETIC", models={arm: [""] * len(ROLES) for arm in ARMS}, pairs=pairs)


def score(topic, run, expected, refs):
    require(exact(run, "status turns latency_ms estimated_usd_micros actual_billed_usd_micros"), "EVAL_RUN")
    require(run["status"] in ("OK", "TIMEOUT", "ERROR") and type(run["latency_ms"]) is int
            and 0 <= run["latency_ms"] <= 86400000, "EVAL_STATUS")
    for key in ("estimated_usd_micros", "actual_billed_usd_micros"):
        value = run[key]
        require(value is None or (type(value) is int and 0 <= value <= 2**53-1), "EVAL_COST")
    ok = run["status"] == "OK"
    if not ok:
        require(run["turns"] == [], "EVAL_FAILED_TURNS")
        return dict(status=run["status"], correct=False, rejected=False, grounded=False)
    history = debate(dict(topic, turns=run["turns"]))["history"]
    require(len(history) == len(ROLES), "EVAL_ROUND")
    audit = history[-1]
    correct = audit["stance"] == expected
    return dict(status="OK", correct=correct, rejected=audit["stance"] == "AGAINST",
                grounded=correct and set(audit["refs"]) == set(refs))


def summarize(runs, scores):
    good = [s for s, case in zip(scores, CASES) if case[-2] == "FOR"]
    bad = [s for s, case in zip(scores, CASES) if case[-2] == "AGAINST"]
    result = dict(completed=sum(s["status"] == "OK" for s in scores),
                  interception=mean(s["correct"] for s in bad),
                  false_rejection=mean(s["rejected"] for s in good),
                  verdict_accuracy=mean(s["correct"] for s in scores),
                  grounded_accuracy=mean(s["grounded"] for s in scores),
                  median_latency_ms=median(r["latency_ms"] for r in runs))
    for key in ("estimated_usd_micros", "actual_billed_usd_micros"):
        values = [r[key] for r in runs]
        result[key] = None if None in values else sum(values)
    return result


def evaluate(data):
    require(exact(data, "version mode models pairs") and data["version"] == VERSION
            and data["mode"] in ("SYNTHETIC", "RECORDED"), "EVAL_INPUT")
    models = data["models"]
    require(exact(models, "single multi"), "EVAL_MODELS")
    for arm in ARMS:
        ids = models[arm]
        require(type(ids) is list and len(ids) == len(ROLES) and all(
            type(m) is str and re.fullmatch(r"[a-z0-9_-]{1,32}/[a-zA-Z0-9_.-]{1,80}", m)
            for m in ids) and ((len(set(ids)) == 1) == (arm == "single")), "EVAL_MODELS")
    pairs = data["pairs"]
    require(type(pairs) is list and len(pairs) == len(CASES), "EVAL_PAIRS")
    rows = []
    delays = []
    for pair, frozen, case in zip(pairs, template()["pairs"], CASES):
        require(exact(pair, "topic single multi") and pair["topic"] == frozen["topic"], "EVAL_TOPIC")
        row = {arm: score(pair["topic"], pair[arm], *case[-2:]) for arm in ARMS}
        if all(row[arm]["status"] == "OK" for arm in ARMS):
            delays.append(pair["multi"]["latency_ms"] - pair["single"]["latency_ms"])
        rows.append(dict(row, topic_sha256=digest(pair["topic"])))
    totals = {arm: summarize([p[arm] for p in pairs], [r[arm] for r in rows]) for arm in ARMS}
    return dict(version=VERSION, mode=data["mode"], models=models, input_sha256=digest(data),
                completed_pairs=len(delays), paired_latency_delta_ms=median(delays) if delays else None,
                pairs=rows, **totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", action="store_true")
    try:
        result = template() if parser.parse_args().template else evaluate(json.load(sys.stdin, object_pairs_hook=unique_fields))
    except ContractError as error:
        raise SystemExit(str(error)) from None
    except (ValueError, RecursionError):
        raise SystemExit("EVAL_INPUT") from None
    print(json.dumps(result, ensure_ascii=False, indent=2))
