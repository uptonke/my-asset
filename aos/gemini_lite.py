import argparse
from getpass import getpass, GetPassWarning
from http.client import HTTPException, HTTPSConnection
import json
import os
import re
import sys
import warnings

from .dynamic_plan import validate_plan
from .gemini_planner_v110b import MAX_OUTPUT_TOKENS, prepare_public
from .provider_contract import VERSION, parse_json, validate_response
from .provider_probe_v110a import REQUIRED, _fixed_context
from .safe_function_calling import digest, exact, require

HOST = "yrccanqxzrcoknzabifz.supabase.co"
MODEL = "gemini-3.8-flash"
LIMIT = 32768


def binding(prepared):
    return {"version": "AOS_GEMINI_LITE_V1", "mode": "PUBLIC_SYNTHETIC_ONLY", "model": MODEL,
            "payload_sha256": prepared["payload_sha256"], "request_sha256": prepared["request_sha256"]}


def validate_packet(action, packet):
    prepared = prepare_public(MODEL, thinking_low=True)
    expected = binding(prepared)
    fields = " ".join(expected) + " provider_attempted "
    require(type(packet) is dict and all(packet.get(k) == v for k, v in expected.items()), "LITE_BINDING")
    if action == "prepare":
        require(exact(packet, fields + "enabled") and type(packet["enabled"]) is bool
                and packet["provider_attempted"] is False, "LITE_PREPARE")
        return packet
    require(action == "generate" and exact(packet, fields + "status plan plan_sha256 usage "
            "actual_billed_usd_micros execution_permission ledger_write_permission")
            and packet["status"] == "PUBLIC_PLAN_VALIDATED" and packet["provider_attempted"] is True
            and packet["actual_billed_usd_micros"] is None and packet["execution_permission"] is False
            and packet["ledger_write_permission"] is False and digest(packet["plan"]) == packet["plan_sha256"],
            "LITE_RESULT")
    request = prepared["request"]
    response = {"contract": VERSION, "request_id": request["request_id"],
                "requested_model": request["model"], "served_model": request["model"], "status": "OK",
                "output": {"kind": "structured", "value": packet["plan"]}, "tool_calls": [],
                "usage": packet["usage"], "cost": {"basis": "UNKNOWN", "usd_micros": None, "reference": None},
                "latency_ms": None, "error": None}
    validate_response(request, response)
    usage = response["usage"]
    counts = [usage[k] for k in ("input_tokens", "output_tokens", "reasoning_tokens")]
    known = sum(n for n in counts if n is not None)
    cached, total = usage["cached_input_tokens"], usage["total_tokens"]
    require((counts[1] is None or counts[1] <= MAX_OUTPUT_TOKENS)
            and (cached is None or counts[0] is None or cached <= counts[0])
            and (total is None or (known <= total if None in counts else known == total)), "LITE_USAGE")
    context, policy = _fixed_context()
    admission = validate_plan(json.dumps(packet["plan"]), context=context, policy=policy, required_evidence=REQUIRED)
    return {"response": response, "admission": admission}


def exchange(action, key, token):
    require(action in ("prepare", "generate") and re.fullmatch(r"sb_publishable_[\w-]+", key, re.ASCII)
            and re.fullmatch(r"[\w-]+\.[\w-]+\.[\w-]+", token, re.ASCII), "LITE_CREDENTIALS")
    body = {"action": action}
    if action == "generate":
        body["payload_sha256"] = prepare_public(MODEL, thinking_low=True)["payload_sha256"]
    conn = HTTPSConnection(HOST, timeout=50)
    try:
        conn.request("POST", "/functions/v1/aos-gemini-lite", body=json.dumps(body),
                     headers={"Authorization": "Bearer " + token, "apikey": key, "Content-Type": "application/json"})
        reply = conn.getresponse()
        require(reply.status == 200, "LITE_HTTP")
        raw = reply.read(LIMIT + 1)
        require(len(raw) <= LIMIT, "LITE_SIZE")
        return validate_packet(action, parse_json(raw.decode("utf-8")))
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Offline Gemini Lite public request preview")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--check", action="store_true", help="Verify owner and gateway without contacting Gemini")
    actions.add_argument("--generate", action="store_true", help="Send one separately authorized, billable request")
    args = parser.parse_args()
    expected = binding(prepare_public(MODEL, thinking_low=True))
    result = {**expected, "provider_attempted": False}
    if args.check or args.generate:
        key = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "")
        if not key or not sys.stdin.isatty():
            parser.error("Requires SUPABASE_PUBLISHABLE_KEY and an interactive terminal")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", GetPassWarning)
                token = getpass("Owner access token: ")
            result = exchange("generate" if args.generate else "prepare", key, token)
        except (ValueError, OSError, HTTPException, EOFError, GetPassWarning):
            raise SystemExit("Result unverified. Check provider usage before resubmitting." if args.generate
                             else "Owner or gateway check failed.") from None
        if args.generate:
            admission = result["admission"]
            result = {**expected, "provider_attempted": True, "status": admission["status"],
                      "plan_sha256": admission["plan_sha256"], "usage": result["response"]["usage"],
                      "actual_billed_usd_micros": None, "execution_permission": False}
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
