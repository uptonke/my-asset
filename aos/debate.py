import json
import re
import sys
from copy import deepcopy

from .provider_contract import ContractError
from .safe_function_calling import digest, exact, require


ROLES = ("CIO", "CRO", "AUDITOR")
ROUNDS = 3
INSTRUCTIONS = {
    "CIO": "就命題提出論據，續輪回應反例與稽核意見，說明是否修正。",
    "CRO": "檢視本輪 CIO 論據，提出反例、限制或同意的理由。",
    "AUDITOR": "對照本輪雙方引文與證據，指出推論缺口，無法判斷時保留意見。",
}


def _text(value, limit):
    return (type(value) is str and 0 < len(value) <= limit and value.strip()
            and value.isprintable())


def _next(n):
    role = ROLES[n % 3]
    targets = [] if not n else [n] if role == "CRO" else [n - 1, n]
    return dict(seq=n + 1, round=n // 3 + 1, role=role, reply_to=targets, instruction=INSTRUCTIONS[role])


def _chair(turns):
    if not turns or len(turns) % 3:
        return None
    latest = turns[-3:]
    positions = {turn["stance"] for turn in latest}
    if positions == {"FOR"} or positions == {"AGAINST"}:
        status = "CONSENSUS_" + latest[0]["stance"]
    elif {"FOR", "AGAINST"} <= positions:
        status = "DISAGREEMENT"
    else:
        status = "UNRESOLVED"
    return dict(status=status, positions={t["role"]: t["seq"] for t in latest},
                pending=[t["seq"] for t in latest if t["stance"] == "OPEN"],
                revisions=[t["seq"] for i, t in enumerate(turns)
                           if i >= 3 and t["stance"] != turns[i - 3]["stance"]])


def debate(case):
    require(exact(case, "question proposition evidence turns"), "DEBATE_INPUT")
    require(_text(case["question"], 500) and _text(case["proposition"], 500), "DEBATE_TOPIC")
    evidence = case["evidence"]
    require(type(evidence) is dict and len(evidence) <= 24 and all(
        type(key) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,40}", key) and _text(value, 1500)
        for key, value in evidence.items()), "DEBATE_EVIDENCE")
    turns = case["turns"]
    require(type(turns) is list and len(turns) <= ROUNDS * 3, "DEBATE_LIMIT")
    history = []
    for i, turn in enumerate(turns):
        slot = _next(i)
        require(exact(turn, "role reply_to stance text refs") and turn["role"] == slot["role"], "DEBATE_ROLE")
        targets = turn["reply_to"]
        require(targets == slot["reply_to"] and all(type(x) is int for x in targets), "DEBATE_REPLY")
        require(turn["stance"] in ("FOR", "AGAINST", "OPEN") and _text(turn["text"], 1200), "DEBATE_OPINION")
        refs = turn["refs"]
        require(type(refs) is list and len(refs) <= len(evidence)
                and all(type(ref) is str and ref in evidence for ref in refs)
                and len(set(refs)) == len(refs) and (refs or turn["stance"] == "OPEN"), "DEBATE_REFS")
        history.append(dict(deepcopy(turn), seq=i + 1, round=slot["round"]))
    result = dict(version="AOS_DEBATE_V1", mode="OFFLINE", question=case["question"],
                  proposition=case["proposition"], evidence=evidence.copy(), history=history,
                  next=_next(len(history)) if len(history) < ROUNDS * 3 else None,
                  chair=_chair(history), actual_provider_calls=0, execution_permission=False)
    return dict(result, sha256=digest(result))


def run_panel(topic, responders, *, rounds=ROUNDS):
    require(exact(topic, "question proposition evidence"), "DEBATE_INPUT")
    require(type(rounds) is int and 1 <= rounds <= ROUNDS, "DEBATE_LIMIT")
    require(type(responders) is dict and set(responders) == set(ROLES)
            and all(callable(fn) for fn in responders.values()), "DEBATE_PANEL")
    case = dict(deepcopy(topic), turns=[])
    state = debate(case)
    for _ in range(rounds * 3):
        role = state["next"]["role"]
        case["turns"].append(deepcopy(responders[role](state)))
        state = debate(case)
    return state


def main():
    try:
        result = debate(json.load(sys.stdin))
    except ContractError as error:
        raise SystemExit(str(error)) from None
    except (ValueError, RecursionError):
        raise SystemExit("DEBATE_INPUT") from None
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
