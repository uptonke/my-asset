"""AOS 0.2.2 offline synthetic dispatcher and shared safety envelope.

Only the fixed local V021 replay worker can run. No live providers, DB,
arbitrary commands, dynamic imports, retries or production authority.
"""
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
import json
import re
from pathlib import Path
import shutil
import subprocess

from .provider_contract import ContractError, parse_json, validate_response
from .quant_tool_registry import catalog, offline_definitions, validate_proposal

VERSION = "AOS_SAFE_CALL_V022"
WORKER = Path(__file__).with_name("quant_replay_worker_v022.mjs")
MAX_MANIFEST_BYTES = 262144
CALL_TIMEOUT_MS = 10000
SHA = re.compile(r"[0-9a-f]{64}")
SCOPE = re.compile(r"fixture-[a-z0-9-]{1,64}")
UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?Z")
FALSE_FLAGS = ("source_verified", "owner_authenticated", "recompute_performed",
               "live_call_authorized", "provider_permission", "execution_permission",
               "ledger_write_permission", "model_promotion_enabled", "formal_inference_permission")


def require(ok, code):
    if not ok:
        raise ContractError(code)


def exact(x, fields):
    return type(x) is dict and set(x) == set(fields.split())


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def instant(s):
    require(type(s) is str and UTC.fullmatch(s), "SAFETY_TIME")
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        raise ContractError("SAFETY_TIME") from None


def uint(x, maximum):
    return type(x) is int and 0 <= x <= maximum


@dataclass(frozen=True)
class Policy:
    """Trusted fixture caller configuration; default denies all operations."""
    approved_names: tuple = ()
    max_calls: int = 0
    max_rows: int = 0
    max_worker_ms: int = 0
    max_manifest_bytes_total: int = 0
    max_provider_usd_micros: int = 0

    def __post_init__(self):
        require(type(self.approved_names) is tuple, "POLICY_NAMES")
        offline_definitions(self.approved_names)
        require(uint(self.max_calls, 32) and uint(self.max_rows, 320)
                and uint(self.max_worker_ms, 320000)
                and uint(self.max_manifest_bytes_total, 32 * MAX_MANIFEST_BYTES)
                and type(self.max_provider_usd_micros) is int
                and self.max_provider_usd_micros == 0, "POLICY_LIMIT")


@dataclass(frozen=True)
class ReplayContext:
    """Independent fixture context, not provider-supplied arguments."""
    raw_manifest: str
    expected_sha256: str
    expected_owner_scope: str
    anchor_date: str
    decision_at: str
    now: str

    def __post_init__(self):
        require(type(self.raw_manifest) is str and len(self.raw_manifest) <= MAX_MANIFEST_BYTES,
                "CONTEXT_SIZE")
        try:
            raw = self.raw_manifest.encode("utf-8")
        except UnicodeError:
            raise ContractError("CONTEXT_ENCODING") from None
        require(len(raw) <= MAX_MANIFEST_BYTES and type(self.expected_sha256) is str
                and SHA.fullmatch(self.expected_sha256)
                and sha256(raw).hexdigest() == self.expected_sha256, "CONTEXT_DIGEST")
        require(type(self.expected_owner_scope) is str and SCOPE.fullmatch(self.expected_owner_scope),
                "CONTEXT_SCOPE")
        decision, now = instant(self.decision_at), instant(self.now)
        m = parse_json(self.raw_manifest)
        require(type(m) is dict and m.get("version") == "AOS_SYNTHETIC_MANIFEST_V021"
                and m.get("mode") == "SYNTHETIC_ONLY"
                and m.get("owner_scope") == self.expected_owner_scope
                and m.get("anchor") == self.anchor_date, "CONTEXT_BINDING")
        capture = instant(m.get("captured_at"))
        require(type(self.anchor_date) is str and re.fullmatch(r"\d{4}-\d{2}-\d{2}", self.anchor_date)
                and self.anchor_date <= capture.date().isoformat()
                and capture <= decision <= now, "CONTEXT_ASOF")

    @property
    def manifest_bytes(self):
        return len(self.raw_manifest.encode("utf-8"))


def validate_call(name, arguments, context, policy):
    require(type(context) is ReplayContext and type(policy) is Policy, "SAFETY_CONTEXT")
    proposal = validate_proposal(name, arguments, approved_names=policy.approved_names,
                                 now=instant(context.now))
    require(arguments["anchor_date"] == context.anchor_date
            and arguments["decision_at"] == context.decision_at
            and arguments["source_manifest_sha256"] == context.expected_sha256,
            "CALL_CONTEXT_MISMATCH")
    return proposal


def resources(calls, context):
    return {"calls": len(calls), "rows": sum(len(c["arguments"]["metric_ids"]) for c in calls),
            "worker_ms_reserved": len(calls) * CALL_TIMEOUT_MS,
            "manifest_bytes_reserved": len(calls) * context.manifest_bytes,
            "provider_usd_micros": 0}


def check_resources(used, policy):
    require(used["calls"] <= policy.max_calls and used["rows"] <= policy.max_rows
            and used["worker_ms_reserved"] <= policy.max_worker_ms
            and used["manifest_bytes_reserved"] <= policy.max_manifest_bytes_total
            and used["provider_usd_micros"] == 0, "SAFETY_BUDGET")


def _worker(name, args, context, policy):
    node = shutil.which("node")
    require(node is not None, "WORKER_UNAVAILABLE")
    packet = {"name": name, "arguments": args, "manifest": context.raw_manifest,
              "context": {"approved_names": list(policy.approved_names),
                          "expected_manifest_sha256": context.expected_sha256,
                          "expected_owner_scope": context.expected_owner_scope,
                          "now": context.now}}
    try:
        # Fixed argv and fixed script. Do not inherit provider/DB secrets or
        # NODE_OPTIONS. No shell, no user-defined path, no output logging.
        p = subprocess.run([str(Path(node).resolve()), str(WORKER)], input=json.dumps(packet),
                           text=True, encoding="utf-8", capture_output=True, check=False,
                           timeout=CALL_TIMEOUT_MS / 1000, cwd=WORKER.parent, env={})
    except subprocess.TimeoutExpired:
        raise ContractError("WORKER_TIMEOUT") from None
    except (OSError, UnicodeError):
        raise ContractError("WORKER_UNAVAILABLE") from None
    require(p.returncode == 0 and not p.stderr, "WORKER_BLOCKED")
    return parse_json(p.stdout)


def validate_output(out, name, args, context):
    """Strict projected-result boundary; source eligibility is NOT upgraded."""
    require(exact(out, "version mode tool tool_version anchor_date decision_at source_manifest_sha256 "
                  "status rows manifest_integrity_verified research_only " + " ".join(FALSE_FLAGS)),
            "RESULT_FIELDS")
    require(out["version"] == "AOS_QUANT_REPLAY_V021" and out["mode"] == "SYNTHETIC_REPLAY"
            and out["tool"] == name and out["tool_version"] == args["tool_version"]
            and out["anchor_date"] == context.anchor_date and out["decision_at"] == context.decision_at
            and out["source_manifest_sha256"] == context.expected_sha256
            and out["manifest_integrity_verified"] is True and out["research_only"] is True
            and all(out[k] is False for k in FALSE_FLAGS), "RESULT_AUTHORITY")
    rows = out["rows"]
    ids = args["metric_ids"]
    require(type(rows) is list and len(rows) == len(ids), "RESULT_ROWS")
    metadata = {m["id"]: m for t in catalog()["tools"] if t["name"] == name for m in t["metrics"]}
    manifest = parse_json(context.raw_manifest)
    n = 0
    for row, mid in zip(rows, ids):
        require(exact(row, "id module unit value status reason basis quality dependency_family source"),
                "RESULT_ROW_FIELDS")
        m = metadata[mid]
        require(row["id"] == mid and all(row[k] == m[k] for k in ("module", "unit", "basis"))
                and row["dependency_family"] == m["family"], "RESULT_ROW_BINDING")
        require(row["status"] in ("CANDIDATE_ONLY", "BLOCKED", "UNAVAILABLE")
                and type(row["reason"]) is str and re.fullmatch(r"[A-Z_]{1,64}", row["reason"]),
                "RESULT_ROW_STATUS")
        if row["status"] == "CANDIDATE_ONLY":
            n += 1
            p = manifest["provenance"].get(mid)
            f = manifest["registry"].get(mid)
            a = manifest["available_at"].get(mid)
            require(type(p) is dict and type(f) is dict and type(row["value"]) in (int, float)
                    and f.get("unit") == m["unit"] and row["value"] == f.get("value")
                    and type(f.get("value")) in (int, float) and row["quality"] == m["quality"]
                    and row["reason"] == "PROMOTION_NOT_IMPLEMENTED", "RESULT_VALUE")
            expected = {k: p.get(k) for k in ("as_of", "generated_at", "source_version",
                        "source_sha256", "sample_start", "sample_end", "sample_weeks", "statistical_n")}
            expected["available_at"] = a
            require(row["source"] == expected and p.get("source_version") == m["version"]
                    and p.get("as_of") == context.anchor_date and type(a) is str
                    and instant(p["generated_at"]) <= instant(a) <= instant(manifest["captured_at"])
                    <= instant(context.decision_at)
                    and instant(context.decision_at)-instant(p["generated_at"]) <= timedelta(days=7),
                    "RESULT_SOURCE")
        else:
            require(row["value"] is None and row["source"] is None and row["quality"] is None,
                    "RESULT_BLOCKED_VALUE")
    require(out["status"] == ("CANDIDATE_ONLY" if n == len(rows) else "PARTIAL" if n else "NO_CANDIDATE"),
            "RESULT_STATUS")
    return deepcopy(out)


class SafeDispatcher:
    """Single-writer in-memory fixture session. Batch preflight is all-or-none.

    Attempts and conservative reserved budgets are never refunded. Every call
    ID is single-use across this session. This is not durable quota enforcement.
    """
    def __init__(self, context, policy):
        require(type(context) is ReplayContext and type(policy) is Policy, "SAFETY_CONTEXT")
        self._context, self._policy = context, policy
        self._seen = set()
        self._used = resources([], context)

    def dispatch(self, request, response, *, expected_request_sha256):
        validate_response(request, response)
        require(type(expected_request_sha256) is str and digest(request) == expected_request_sha256,
                "REQUEST_DIGEST")
        require(response["status"] == "TOOL_CALLS", "DISPATCH_STATUS")
        declared = offline_definitions(self._policy.approved_names)
        require(all(t in declared for t in request["tools"]), "REQUEST_TOOL_DRIFT")
        calls = response["tool_calls"]
        for c in calls:
            require(c["id"] not in self._seen, "DUPLICATE_CALL")
            validate_call(c["name"], c["arguments"], self._context, self._policy)
        delta = resources(calls, self._context)
        total = {k: self._used[k] + v for k,v in delta.items()}
        check_resources(total, self._policy)
        self._used = total
        self._seen.update(c["id"] for c in calls)
        results = []
        for c in calls:
            result, error = None, None
            try:
                result = validate_output(_worker(c["name"], c["arguments"], self._context, self._policy),
                                         c["name"], c["arguments"], self._context)
            except ContractError:
                error = "REPLAY_BLOCKED"
            # Local receipt; no payload/error text logged or persisted.
            receipt = {"version": VERSION, "request_sha256": expected_request_sha256,
                       "call_sha256": digest(c), "result_sha256": digest(result) if result is not None else None,
                       "status": "REPLAYED" if error is None else "BLOCKED", "error": error,
                       "source_verified": False, "execution_permission": False}
            results.append({"call_id": c["id"], "result": result, "receipt": receipt})
        return {"version": VERSION, "mode": "SYNTHETIC_ONLY", "results": results,
                "resources_reserved": dict(self._used), "provider_permission": False,
                "execution_permission": False, "ledger_write_permission": False,
                "model_promotion_enabled": False}
