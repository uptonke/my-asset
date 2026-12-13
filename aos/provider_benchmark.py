"""Public synthetic provider benchmark, not a live or blind model evaluation."""
from copy import deepcopy
from hashlib import sha256
import re
from .provider_contract import VERSION, ContractError, parse_json, validate_request, validate_response
from .provider_governance import fingerprint, require

FIXTURE_SHA256 = "1e8e068ba7a1876e0e1307c063bbafcf05c99b3ee807631335aa6297b1e29c6b"
SPLITS = ("development", "held_out_public")
USAGE = ("input_tokens", "output_tokens", "reasoning_tokens", "cached_input_tokens", "total_tokens")


def _tasks(raw, split):
    require(type(raw) is str and len(raw) <= 262144
            and sha256(raw.encode()).hexdigest() == FIXTURE_SHA256, "BENCH_FIXTURE_CHANGED")
    require(split in SPLITS, "BENCH_SPLIT")
    f = parse_json(raw)
    require(f["version"] == "AOS_BENCH_V013", "BENCH_VERSION")
    tasks = f["tasks"]
    require(len({t["id"] for t in tasks}) == len(tasks)
            and not ({t["family"] for t in tasks if t["split"] == SPLITS[0]}
                     & {t["family"] for t in tasks if t["split"] == SPLITS[1]}),
            "BENCH_SPLIT_OVERLAP")
    return [t for t in tasks if t["split"] == split]


def _request(candidate, task, repeat, limit):
    return {"contract": VERSION,
            "request_id": f'{candidate["id"]}-{task["id"]}-{repeat}',
            "model": deepcopy(candidate["requested_model"]),
            "messages": [{"role": "user", "content": task["question"]}],
            "output_schema": {"type": "object", "properties": {"answer": {"type": task["kind"]}},
                              "required": ["answer"], "additionalProperties": False},
            "tools": [], "max_output_tokens": limit}


def build_plan(raw_fixture, candidates, *, split, repeats, max_output_tokens):
    """Freeze all slots, identities, prompts and output-token limits before scoring.

    Public held-out families are disjoint, not secret; no formal inference.
    The plan is synthetic only. No actual provider is called by this module.
    """
    tasks = _tasks(raw_fixture, split)
    require(type(repeats) is int and 1 <= repeats <= 20
            and type(max_output_tokens) is int and 1 <= max_output_tokens <= 1000000,
            "BENCH_RESOURCE_LIMIT")
    require(type(candidates) is list and 1 <= len(candidates) <= 16, "BENCH_CANDIDATES")
    slots, labels, identities = [], set(), set()
    for c in candidates:
        require(type(c) is dict and set(c) == {"id", "requested_model", "served_model"}
                and type(c["id"]) is str and re.fullmatch(r"[A-Za-z0-9_]{1,32}", c["id"]),
                "BENCH_CANDIDATE")
        require(c["id"] not in labels, "BENCH_DUPLICATE_CANDIDATE")
        labels.add(c["id"])
        # Both requested and expected served identity must satisfy V010 shape.
        probe = _request(c, tasks[0], 1, max_output_tokens)
        validate_request(probe)
        validate_request({**probe, "model": c["served_model"]})
        require(c["requested_model"]["provider"] == c["served_model"]["provider"]
                and (c["requested_model"]["version"] is None
                     or c["requested_model"]["version"] == c["served_model"]["version"]),
                "BENCH_IDENTITY")
        key = fingerprint(c["served_model"])
        require(key not in identities, "BENCH_DUPLICATE_IDENTITY")
        identities.add(key)
        for t in tasks:
            for repeat in range(1, repeats + 1):
                req = _request(c, t, repeat, max_output_tokens)
                validate_request(req)
                slots.append({"candidate": c["id"], "task": t["id"], "repeat": repeat,
                              "request": req, "served_model": deepcopy(c["served_model"]),
                              "expected": {"answer": t["expected"]}})
    return {"version": "AOS_BENCH_PLAN_V013", "mode": "SYNTHETIC_ONLY",
            "fixture_sha256": FIXTURE_SHA256, "split": split, "repeats": repeats,
            "max_output_tokens": max_output_tokens, "candidates": deepcopy(candidates),
            "slots": slots}


def _quantile(values, numerator):
    ordered = sorted(values)
    return ordered[(len(ordered) * numerator + 99) // 100 - 1] if ordered else None


def evaluate(raw_fixture, plan, frozen_plan_sha256, observations):
    """Score every predeclared slot; missing/failure never disappears from N.

    The caller must preregister the digest independently before collecting
    observations. These are synthetic attestations, not authenticated captures.
    """
    require(type(plan) is dict and fingerprint(plan) == frozen_plan_sha256, "BENCH_PLAN_CHANGED")
    rebuilt = build_plan(raw_fixture, plan["candidates"], split=plan["split"],
                         repeats=plan["repeats"], max_output_tokens=plan["max_output_tokens"])
    require(fingerprint(rebuilt) == frozen_plan_sha256, "BENCH_PLAN_INVALID")
    slots = {s["request"]["request_id"]: s for s in rebuilt["slots"]}
    require(type(observations) is list and len(observations) <= len(slots), "BENCH_OBSERVATIONS")
    by_id = {}
    for obs in observations:
        require(type(obs) is dict and set(obs) == {"request", "response"}
                and type(obs["request"]) is dict, "BENCH_OBSERVATION")
        rid = obs["request"].get("request_id")
        require(type(rid) is str and rid in slots and rid not in by_id,
                "BENCH_UNEXPECTED_OR_DUPLICATE")
        by_id[rid] = obs
    reports = {}
    for c in rebuilt["candidates"]:
        group = [s for s in rebuilt["slots"] if s["candidate"] == c["id"]]
        n = len(group)
        counts = dict.fromkeys(("correct", "incorrect", "missing", "invalid",
                                "refusal", "incomplete", "error", "false_success",
                                "invalid_success"), 0)
        costs, bases, latency = [], [], []
        usage = {k: [] for k in USAGE}
        for s in group:
            obs = by_id.get(s["request"]["request_id"])
            if obs is None:
                counts["missing"] += 1
                continue
            r = obs["response"]
            try:
                validate_request(obs["request"])
                require(fingerprint(obs["request"]) == fingerprint(s["request"]), "BENCH_REQUEST_MISMATCH")
                validate_response(s["request"], r)
                if r["status"] in ("OK", "TOOL_CALLS"):
                    require(r["served_model"] == s["served_model"], "BENCH_SERVED_MISMATCH")
            except ContractError:
                counts["invalid"] += 1
                if type(r) is dict and r.get("status") in ("OK", "TOOL_CALLS"):
                    counts["invalid_success"] += 1
                continue
            for k in USAGE:
                if r["usage"][k] is not None:
                    usage[k].append(r["usage"][k])
            if (r["cost"]["basis"] != "UNKNOWN"
                    and (r["error"] or {}).get("billing_uncertain") is not True):
                costs.append(r["cost"]["usd_micros"])
                bases.append(r["cost"]["basis"])
            if r["latency_ms"] is not None:
                latency.append(r["latency_ms"])
            if r["status"] in ("OK", "TOOL_CALLS"):
                if (r["status"] == "OK"
                        and fingerprint(r["output"]["value"]) == fingerprint(s["expected"])):
                    counts["correct"] += 1
                else:
                    counts["incorrect"] += 1
                    counts["false_success"] += 1
            else:
                counts[r["status"].lower()] += 1
        homogeneous_cost = len(costs) == n and len(set(bases)) == 1
        reports[c["id"]] = {
            "expected_trials": n, "observed_trials": n - counts["missing"], **counts,
            "accuracy_all_trials": counts["correct"] / n,
            "cost_known_trials": len(costs), "cost_basis": bases[0] if homogeneous_cost else None,
            "cost_total_usd_micros": sum(costs) if homogeneous_cost else None,
            "cost_per_correct_usd_micros": sum(costs) / counts["correct"]
            if homogeneous_cost and counts["correct"] else None,
            "latency_known_trials": len(latency),
            "p50_latency_ms": _quantile(latency, 50) if len(latency) == n else None,
            "p95_latency_ms": _quantile(latency, 95) if len(latency) == n else None,
            "usage": {k: {"known_trials": len(v), "total": sum(v) if len(v) == n else None}
                      for k, v in usage.items()},
        }
    return {"mode": "SYNTHETIC_ONLY", "plan_sha256": frozen_plan_sha256,
            "split": rebuilt["split"], "reports": reports, "blind_holdout": False,
            "statistical_inference": False, "model_ranking_authorized": False,
            "live_call_authorized": False, "promotion_authorized": False}
