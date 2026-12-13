"""AOS 0.1.3 offline policy and conservative budget simulation.

No live permission, credentials, provider calls, storage, or billing authority.
One in-memory simulation, single writer; not a concurrent/durable quota system.
"""
from datetime import datetime, timedelta
from hashlib import sha256
import json
from .provider_contract import MAX_SAFE_INT, ContractError, validate_request, validate_response


def require(ok, code):
    if not ok:
        raise ContractError(code)


def uint(v):
    return type(v) is int and 0 <= v <= MAX_SAFE_INT


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                             allow_nan=False, separators=(",", ":")).encode()).hexdigest()


class BudgetSimulation:
    """Single owner-scope simulation; all amounts are integer USD micros.

    No configured models or spend by default. A positive synthetic allowlist
    does not grant permission to call a provider. Callers must not use this
    ephemeral state as production authorization or billing reconciliation.
    """
    def __init__(self, *, allowlist=(), per_call=0, per_day=0, per_month=0,
                 max_output_tokens=0):
        require(all(uint(v) for v in (per_call, per_day, per_month, max_output_tokens))
                and per_call <= per_day <= per_month and max_output_tokens <= 1000000,
                "BUDGET_POLICY")
        require(type(allowlist) in (tuple, list, frozenset), "BUDGET_ALLOWLIST")
        models = []
        for model in allowlist:
            require(type(model) is tuple and len(model) == 3, "BUDGET_ALLOWLIST")
            # Validate exact provider/id/version with the canonical contract.
            probe = {"contract": "AOS_PROVIDER_V010", "request_id": "policy-probe",
                     "model": dict(zip(("provider", "id", "version"), model)),
                     "messages": [{"role": "user", "content": "Synthetic policy probe"}],
                     "output_schema": None, "tools": [], "max_output_tokens": 1}
            validate_request(probe)
            models.append(model)
        require(len(set(models)) == len(models), "BUDGET_ALLOWLIST")
        self._models = frozenset(models)
        self._limits = (per_call, per_day, per_month, max_output_tokens)
        self._records = {}
        self._last_time = None
        self._overrun = False

    def _time(self, now):
        require(isinstance(now, datetime) and now.tzinfo is not None
                and now.utcoffset() == timedelta(0), "BUDGET_UTC_REQUIRED")
        require(self._last_time is None or now >= self._last_time, "BUDGET_TIME_REVERSED")
        self._last_time = now
        return now.date().isoformat()

    def _totals(self, day):
        # Unsettled reservations (including prior periods) continue to consume
        # headroom until a trusted reported settlement is supplied.
        daily = monthly = 0
        for r in self._records.values():
            amount = r["settled"] if r["settled"] is not None else r["reserved"]
            if r["settled"] is None or r["day"] == day:
                daily += amount
            if r["settled"] is None or r["day"][:7] == day[:7]:
                monthly += amount
        return daily, monthly

    def reserve(self, request, now, upper_bound_usd_micros):
        validate_request(request)
        day = self._time(now)
        m = request["model"]
        identity = (m["provider"], m["id"], m["version"])
        call, daily, monthly, tokens = self._limits
        require(identity in self._models, "MODEL_NOT_APPROVED")
        require(request["max_output_tokens"] <= tokens, "OUTPUT_TOKEN_POLICY")
        require(not self._overrun, "BUDGET_OVERRUN_BLOCKED")
        require(not any(r["uncertain"] for r in self._records.values()),
                "BUDGET_UNCERTAIN_BLOCKED")
        rid = request["request_id"]
        require(rid not in self._records, "BUDGET_DUPLICATE_REQUEST")
        require(uint(upper_bound_usd_micros) and 0 < upper_bound_usd_micros <= call,
                "BUDGET_PER_CALL")
        d, m = self._totals(day)
        require(d + upper_bound_usd_micros <= daily, "BUDGET_PER_DAY")
        require(m + upper_bound_usd_micros <= monthly, "BUDGET_PER_MONTH")
        self._records[rid] = {"day": day, "request": fingerprint(request),
                              "reserved": upper_bound_usd_micros,
                              "settled": None, "uncertain": False}
        return self.snapshot(now)

    def settle(self, request, response, now):
        """Settle only an independently supplied reported amount, not estimates.

        Unknown/estimated/uncertain billing retains the entire hold and blocks
        new reservations. Reported is not necessarily a final invoice; the
        caller is responsible for verifying amount, identity and billing status.
        """
        validate_response(request, response)
        self._time(now)
        r = self._records.get(request["request_id"])
        require(r is not None and r["request"] == fingerprint(request), "BUDGET_BINDING")
        require(r["settled"] is None, "BUDGET_ALREADY_SETTLED")
        c = response["cost"]
        uncertain = (response["error"] or {}).get("billing_uncertain") is True
        if c["basis"] != "REPORTED" or uncertain:
            r["uncertain"] = True
        else:
            r["settled"] = c["usd_micros"]
            r["uncertain"] = False
            if r["settled"] > r["reserved"]:
                # Retain actual overrun, even if total period limits still fit.
                self._overrun = True
        return self.snapshot(now)

    def snapshot(self, now):
        day = self._time(now)
        d, m = self._totals(day)
        return {"mode": "OFFLINE_SIMULATION", "utc_day": day,
                "day_committed_usd_micros": d, "month_committed_usd_micros": m,
                "outstanding": sum(r["settled"] is None for r in self._records.values()),
                "uncertain": sum(r["uncertain"] for r in self._records.values()),
                "overrun": self._overrun, "live_call_authorized": False,
                "promotion_authorized": False}
