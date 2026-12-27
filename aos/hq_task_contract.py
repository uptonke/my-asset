from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from uuid import UUID, uuid4, uuid5

from .safe_function_calling import require

COMMAND = "AOS_HQ_TASK_COMMAND_V1"
EVENT = "AOS_HQ_TASK_EVENT_V1"
MODE = "SYNTHETIC"
SCOPE = "RESEARCH_ONLY"
TASKS = {
    "PORTFOLIO_REPORT": ("CIO", "HOLDINGS_ONLY"),
    "CONCENTRATION_REVIEW": ("CRO", "NO_LIMIT_CONFIGURED"),
    "EVIDENCE_REVIEW": ("AUDITOR", "SECOND_SOURCE_MISSING"),
}
STEPS = ("CHECK_EVIDENCE", "REVIEW_FINDINGS", "PREPARE_SUMMARY")
STOPS = {"FAILED": "PROCESSING_ERROR", "UNAVAILABLE": "SOURCE_UNAVAILABLE",
         "PARTIAL": "INCOMPLETE_COVERAGE", "CANCELLED": "REQUEST_CANCELLED",
         "INTERRUPTED": "WORKER_STOPPED"}
START = datetime(2026, 1, 2, 10, tzinfo=timezone.utc)


def wire(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


def identifier(value):
    require(type(value) is str and len(value) == 36, "INVALID_ID")
    uid = UUID(value)
    require(uid.version == 4 and str(uid) == value, "INVALID_ID")
    return value


def assignment(kind, request_id=None):
    require(type(kind) is str and kind in TASKS, "UNKNOWN_TASK")
    return dict(schema_version=COMMAND, mode=MODE, action="ASSIGN", task_kind=kind,
                request_id=identifier(str(uuid4()) if request_id is None else request_id))


def review_request(bundle, decision, reason, request_id=None):
    require((decision == "APPROVE" and reason is None) or
            (decision == "RETURN" and reason in ("CHECK_SOURCE", "CHECK_METHOD")), "INVALID_REVIEW")
    require(bundle["result"] is not None and bundle["events"].count("\n") == 5, "NOT_REVIEWABLE")
    uid = identifier(str(uuid4()) if request_id is None else request_id)
    require(uid != bundle["assignment"]["request_id"], "REUSED_ID")
    return dict(schema_version=COMMAND, mode=MODE, action="REVIEW", request_id=uid,
                task_id=bundle["task_id"], run_id=bundle["run_id"], expected_seq=5, scope=SCOPE,
                result_sha256=digest(bundle["result"]), log_sha256=bundle["pin"], decision=decision, reason=reason)


class SyntheticRun:
    def __init__(self, command):
        require(type(command) is dict and type(command.get("request_id")) is str, "INVALID_ASSIGNMENT")
        self.command = assignment(command.get("task_kind"), command["request_id"])
        require(command == self.command, "INVALID_ASSIGNMENT")
        self.actor, self.conclusion = TASKS[command["task_kind"]]
        seed = UUID(command["request_id"])
        self.ids = dict(task_id=str(uuid5(seed, command["task_kind"])), run_id=str(uuid5(seed, "run")))
        self.events = []
        self.result = self.evidence = None
        self._append("TASK_ACCEPTED", request_id=command["request_id"], task_kind=command["task_kind"])

    def _append(self, kind, **fields):
        at = START + timedelta(seconds=len(self.events))
        self.events.append(dict(schema_version=EVENT, mode=MODE, **self.ids, seq=len(self.events) + 1,
                                occurred_at=at.strftime("%Y-%m-%dT%H:%M:%SZ"), event_type=kind, **fields))

    def advance(self):
        require(self.events[-1]["event_type"] in ("TASK_ACCEPTED", "STEP_COMPLETED")
                and len(self.events) <= len(STEPS), "INVALID_STEP")
        self._append("STEP_COMPLETED", step=STEPS[len(self.events) - 1], actor=self.actor)

    def stop(self, status):
        require(status in STOPS and self.events[-1]["event_type"] in ("TASK_ACCEPTED", "STEP_COMPLETED")
                and (status != "PARTIAL" or len(self.events) > 1), "INVALID_STOP")
        self._append("TASK_STOPPED", status=status, reason_code=STOPS[status])

    def publish(self):
        require(len(self.events) == 4 and self.events[-1]["event_type"] == "STEP_COMPLETED", "INVALID_RESULT")
        self.evidence = wire(dict(schema_version="AOS_HQ_EVIDENCE_V1", **self.ids, mode=MODE,
                                  source_id="SYNTHETIC_HOLDINGS", market_date="2026-01-02",
                                  includes_cash=False, limit_configured=False, independent_sources=0))
        self.result = wire(dict(schema_version="AOS_HQ_RESULT_V1", **self.ids, mode=MODE,
                                conclusion=self.conclusion, evidence_sha256=digest(self.evidence),
                                unverified="LIVE_PRICES", cost_usd_micros=0, scope=SCOPE,
                                execution_permission=False, ledger_write_permission=False))
        self._append("RESULT_READY", result_sha256=digest(self.result))

    def review(self, command):
        require(self.events[-1]["event_type"] == "RESULT_READY" and type(command) is dict
                and type(command.get("expected_seq")) is int and type(command.get("request_id")) is str,
                "INVALID_REVIEW")
        expected = review_request(self.bundle(), command.get("decision"), command.get("reason"), command["request_id"])
        require(command == expected, "REVIEW_MISMATCH")
        self._append("REVIEW_RECORDED", actor="SIMULATED_OWNER",
                     **{k: expected[k] for k in ("request_id", "scope", "decision", "reason",
                                                 "result_sha256", "log_sha256", "expected_seq")})

    def bundle(self):
        events = "".join(wire(row) + "\n" for row in self.events)
        return dict(assignment=self.command.copy(), **self.ids, events=events, pin=digest(events),
                    result=self.result, evidence=self.evidence)


def examples():
    samples = {}
    names = ["accepted", "running", "pending", "approved", "returned", *map(str.lower, STOPS)]
    for i, name in enumerate(names, 1):
        request_id = f"00000000-0000-4000-8000-{i:012d}"
        run = SyntheticRun(assignment(tuple(TASKS)[(i - 1) % len(TASKS)], request_id))
        if name != "accepted":
            run.advance()
        if name.upper() in STOPS:
            run.stop(name.upper())
        elif name in ("pending", "approved", "returned"):
            run.advance()
            run.advance()
            run.publish()
            if name != "pending":
                action, reason = ("APPROVE", None) if name == "approved" else ("RETURN", "CHECK_SOURCE")
                run.review(review_request(run.bundle(), action, reason, f"10000000-0000-4000-8000-{i:012d}"))
        samples[name] = run.bundle()
    return samples


if __name__ == "__main__":
    print(wire(examples()))
