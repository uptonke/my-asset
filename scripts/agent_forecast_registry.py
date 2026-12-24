#!/usr/bin/env python3
"""Offline forecast.v1 registry and as-of replay engine (research only).

Maintains a fail-closed, append-only local record flow:
UNIVERSE (frozen candidate set) -> EVENT -> FORECAST -> DECISION -> OUTCOME.

Preserves AGENT read-only and research-only boundaries:
- performance_quality is always NOT_MEASURED (no ranking or OOS claim here).
- Never imputes probabilities for ABSTAIN, NO_DATA, ERROR, or derived MISSING.
- Preserves probabilities on REJECT decisions so rejected forecasts stay scorable.
- Zero network, provider, scheduler, database, or ledger writes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

CONTRACT = "forecast.v1"
PERFORMANCE_QUALITY = "NOT_MEASURED"

FORECAST_STATUSES = frozenset({"FORECAST", "ABSTAIN", "NO_DATA", "ERROR"})
DECISION_ACTIONS = frozenset({"INCLUDE", "REJECT", "DEFER"})
OUTCOME_RESOLUTIONS = frozenset({"PENDING", "RESOLVED", "UNRESOLVED"})

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,100}$")
CODE_RE = re.compile(r"^[A-Z0-9_]{1,64}$")
CURRENCY_RE = re.compile(r"^[A-Z]{3,5}$")

RECORD_TYPE_ORDER = {
    "UNIVERSE": 0,
    "EVENT": 1,
    "FORECAST": 2,
    "DECISION": 3,
    "OUTCOME": 4,
}

PERMISSIONS: Dict[str, Any] = {
    "research_only": True,
    "execution_permission": False,
    "ranking_permission": False,
    "ledger_write_permission": False,
    "pit_permission": False,
    "provider_permission": False,
    "automatic_retry_permission": False,
}

UNIVERSE_KEYS = frozenset({
    "contract",
    "record_type",
    "universe_id",
    "protocol_hash",
    "frozen_at",
    "event_ids",
    "expected_model_versions",
    "universe_hash",
})
EVENT_KEYS = frozenset({
    "contract",
    "record_type",
    "event_id",
    "universe_id",
    "asset_id",
    "event_definition",
    "currency",
    "calendar",
    "cutoff",
    "horizon",
    "target_at",
    "source_id",
    "protocol_hash",
})
FORECAST_REQUIRED_KEYS = frozenset({
    "contract",
    "record_type",
    "forecast_id",
    "event_id",
    "model_version",
    "input_hash",
    "available_at",
    "issued_at",
    "status",
    "p",
    "reason_code",
})
FORECAST_OPTIONAL_KEYS = frozenset({"protocol_hash"})
DECISION_REQUIRED_KEYS = frozenset({
    "contract",
    "record_type",
    "decision_id",
    "forecast_id",
    "policy_version",
    "action",
    "reason_code",
    "decided_at",
    "cost_model",
    "benchmark_id",
})
DECISION_OPTIONAL_KEYS = frozenset({
    "conditional_payoff_assumptions",
    "conditional_payoff_source",
})
OUTCOME_REQUIRED_KEYS = frozenset({
    "contract",
    "record_type",
    "event_id",
    "outcome_version",
    "observed_at",
    "source_hash",
    "resolution",
    "y",
})
OUTCOME_OPTIONAL_KEYS = frozenset({
    "supersedes",
    "revision_reason",
    "reason_code",
    "base_index",
    "target_index",
})


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha256_hex(obj: Any) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def _parse_iso_utc(value: Any, label: str) -> Tuple[datetime, str]:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"TIMESTAMP_INVALID:{label}")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"TIMESTAMP_INVALID:{label}") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"TIMEZONE_REQUIRED:{label}")
    utc = dt.astimezone(timezone.utc)
    iso = utc.isoformat().replace("+00:00", "Z")
    return utc, iso


def _is_finite_number(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _check_finite_json(value: Any, label: str) -> Any:
    if value is None or isinstance(value, (str, bool)):
        return value
    if type(value) in (int, float):
        if not math.isfinite(value):
            raise ValueError(f"NON_FINITE_VALUE:{label}")
        return value
    if isinstance(value, list):
        return [_check_finite_json(item, label) for item in value]
    if isinstance(value, dict):
        out: Dict[str, Any] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise ValueError(f"INVALID_KEY:{label}")
            out[k] = _check_finite_json(v, label)
        return out
    raise ValueError(f"INVALID_VALUE_TYPE:{label}")


def _require_keys(record: Dict[str, Any], required: frozenset[str], optional: frozenset[str] = frozenset()) -> None:
    keys = set(record.keys())
    missing = required - keys
    extra = keys - (required | optional)
    if missing:
        raise ValueError(f"MISSING_FIELDS:{','.join(sorted(missing))}")
    if extra:
        raise ValueError(f"UNEXPECTED_FIELDS:{','.join(sorted(extra))}")


def _require_id(value: Any, label: str) -> str:
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise ValueError(f"ID_INVALID:{label}")
    return value


def _require_code(value: Any, label: str) -> str:
    if not isinstance(value, str) or not CODE_RE.fullmatch(value):
        raise ValueError(f"CODE_INVALID:{label}")
    return value


def _require_sha256(value: Any, label: str) -> str:
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise ValueError(f"HASH_INVALID:{label}")
    return value


def _require_non_empty_str(value: Any, label: str, max_len: int = 240) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > max_len:
        raise ValueError(f"STRING_INVALID:{label}")
    if any(ord(ch) < 32 for ch in value):
        raise ValueError(f"CONTROL_CHAR_INVALID:{label}")
    return value


def _require_unique_id_list(value: Any, label: str) -> List[str]:
    if not isinstance(value, list) or not value:
        raise ValueError(f"LIST_INVALID:{label}")
    out = [_require_id(item, label) for item in value]
    if len(set(out)) != len(out):
        raise ValueError(f"LIST_DUPLICATE:{label}")
    return sorted(out)


def compute_universe_hash(
    *,
    universe_id: str,
    protocol_hash: str,
    frozen_at: str,
    event_ids: List[str],
    expected_model_versions: List[str],
) -> str:
    _, frozen_utc = _parse_iso_utc(frozen_at, "frozen_at")
    return sha256_hex({
        "contract": CONTRACT,
        "universe_id": universe_id,
        "protocol_hash": protocol_hash,
        "frozen_at": frozen_utc,
        "event_ids": sorted(event_ids),
        "expected_model_versions": sorted(expected_model_versions),
    })


def settle_total_return_binary(
    base_index: Optional[float],
    target_index: Optional[float],
    *,
    observed_at: str,
    target_at: str,
    currency_match: bool = True,
    delisted: bool = False,
) -> Dict[str, Any]:
    """Deterministic helper for strict-positive total return index events.

    Returns PENDING before expiry, UNRESOLVED for missing/non-finite quotes or
    delisting without terminal value, and RESOLVED with y=1 iff target > base.
    """
    if not currency_match:
        raise ValueError("CURRENCY_MISMATCH")
    obs_dt, obs_iso = _parse_iso_utc(observed_at, "observed_at")
    tgt_dt, _ = _parse_iso_utc(target_at, "target_at")
    if base_index is not None:
        if not _is_finite_number(base_index) or base_index <= 0:
            raise ValueError("BASE_INDEX_INVALID")
    if obs_dt < tgt_dt:
        return {"resolution": "PENDING", "y": None, "observed_at": obs_iso, "reason_code": "AWAITING_TARGET"}
    if delisted:
        return {"resolution": "UNRESOLVED", "y": None, "observed_at": obs_iso, "reason_code": "DELISTED"}
    if base_index is None or target_index is None or not _is_finite_number(target_index) or target_index < 0:
        return {"resolution": "UNRESOLVED", "y": None, "observed_at": obs_iso, "reason_code": "MISSING_QUOTE"}
    y = 1 if target_index > base_index else 0
    return {"resolution": "RESOLVED", "y": y, "observed_at": obs_iso, "reason_code": "SETTLED"}


def _no_duplicate_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    obj: Dict[str, Any] = {}
    for key, val in pairs:
        if key in obj:
            raise ValueError("DUPLICATE_JSON_KEY")
        obj[key] = val
    return obj


def _reject_constant(token: str) -> Any:
    raise ValueError(f"NON_STANDARD_JSON_CONSTANT:{token}")


def load_jsonl(path: Path | str) -> List[Dict[str, Any]]:
    p = Path(path)
    records: List[Dict[str, Any]] = []
    for line_no, raw in enumerate(p.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw, object_pairs_hook=_no_duplicate_keys, parse_constant=_reject_constant)
        except ValueError as exc:
            raise ValueError(f"JSONL_PARSE_ERROR:line={line_no}:{exc}") from exc
        if not isinstance(obj, dict):
            raise ValueError(f"JSONL_RECORD_NOT_OBJECT:line={line_no}")
        records.append(obj)
    return records


class ForecastRegistry:
    """In-memory, append-only offline validator and as-of replay engine for forecast.v1."""

    def __init__(self) -> None:
        self.universes: Dict[str, Dict[str, Any]] = {}
        self.universe_times: Dict[str, datetime] = {}

        self.events: Dict[str, Dict[str, Any]] = {}
        self.event_times: Dict[str, Tuple[datetime, datetime]] = {}  # (cutoff, target_at)

        self.forecasts_by_id: Dict[str, Dict[str, Any]] = {}
        self.forecasts_by_slot: Dict[Tuple[str, str, str], Dict[str, Any]] = {}  # (event_id, model_version, protocol_hash)
        self.forecast_times: Dict[str, Tuple[datetime, datetime]] = {}  # (available_at, issued_at)

        self.decisions_by_id: Dict[str, Dict[str, Any]] = {}
        self.decisions_by_slot: Dict[Tuple[str, str], Dict[str, Any]] = {}  # (forecast_id, policy_version)
        self.decision_times: Dict[str, datetime] = {}

        self.outcomes_by_event: Dict[str, Dict[int, Dict[str, Any]]] = {}
        self.outcome_times: Dict[Tuple[str, int], datetime] = {}

        self.duplicates_ignored: int = 0

    def ingest_all(self, records: Iterable[Dict[str, Any]]) -> List[str]:
        return [self.ingest(rec) for rec in records]

    def ingest(self, record: Dict[str, Any]) -> str:
        if not isinstance(record, dict):
            raise ValueError("RECORD_NOT_OBJECT")
        if record.get("contract") != CONTRACT:
            raise ValueError("CONTRACT_UNSUPPORTED")
        rtype = record.get("record_type")
        if rtype == "UNIVERSE":
            return self._ingest_universe(record)
        if rtype == "EVENT":
            return self._ingest_event(record)
        if rtype == "FORECAST":
            return self._ingest_forecast(record)
        if rtype == "DECISION":
            return self._ingest_decision(record)
        if rtype == "OUTCOME":
            return self._ingest_outcome(record)
        raise ValueError("RECORD_TYPE_INVALID")

    def _ingest_universe(self, record: Dict[str, Any]) -> str:
        _require_keys(record, UNIVERSE_KEYS)
        universe_id = _require_id(record["universe_id"], "universe_id")
        protocol_hash = _require_sha256(record["protocol_hash"], "protocol_hash")
        frozen_dt, frozen_iso = _parse_iso_utc(record["frozen_at"], "frozen_at")
        event_ids = _require_unique_id_list(record["event_ids"], "event_ids")
        models = _require_unique_id_list(record["expected_model_versions"], "expected_model_versions")
        provided_hash = _require_sha256(record["universe_hash"], "universe_hash")
        expected_hash = compute_universe_hash(
            universe_id=universe_id,
            protocol_hash=protocol_hash,
            frozen_at=frozen_iso,
            event_ids=event_ids,
            expected_model_versions=models,
        )
        if provided_hash != expected_hash:
            raise ValueError("UNIVERSE_HASH_MISMATCH")

        normalized = {
            "contract": CONTRACT,
            "record_type": "UNIVERSE",
            "universe_id": universe_id,
            "protocol_hash": protocol_hash,
            "frozen_at": frozen_iso,
            "event_ids": event_ids,
            "expected_model_versions": models,
            "universe_hash": expected_hash,
        }
        existing = self.universes.get(universe_id)
        if existing is not None:
            if existing == normalized:
                self.duplicates_ignored += 1
                return "DUPLICATE_IGNORED"
            raise ValueError("UNIVERSE_CONFLICT")
        self.universes[universe_id] = normalized
        self.universe_times[universe_id] = frozen_dt
        return "ACCEPTED"

    def _ingest_event(self, record: Dict[str, Any]) -> str:
        _require_keys(record, EVENT_KEYS)
        event_id = _require_id(record["event_id"], "event_id")
        universe_id = _require_id(record["universe_id"], "universe_id")
        asset_id = _require_id(record["asset_id"], "asset_id")
        protocol_hash = _require_sha256(record["protocol_hash"], "protocol_hash")

        universe = self.universes.get(universe_id)
        if universe is None:
            raise ValueError("UNIVERSE_NOT_FROZEN")
        if protocol_hash != universe["protocol_hash"]:
            raise ValueError("EVENT_PROTOCOL_MISMATCH")
        if event_id not in universe["event_ids"]:
            raise ValueError("EVENT_NOT_IN_FROZEN_UNIVERSE")

        ev_def = record["event_definition"]
        if isinstance(ev_def, str):
            ev_def = _require_non_empty_str(ev_def, "event_definition", max_len=512)
        elif isinstance(ev_def, dict) and ev_def:
            ev_def = _check_finite_json(ev_def, "event_definition")
        else:
            raise ValueError("EVENT_DEFINITION_INVALID")

        currency = record["currency"]
        if not isinstance(currency, str) or not CURRENCY_RE.fullmatch(currency):
            raise ValueError("CURRENCY_INVALID")
        calendar = _require_id(record["calendar"], "calendar")
        horizon = _require_non_empty_str(record["horizon"], "horizon", max_len=64)
        source_id = _require_id(record["source_id"], "source_id")
        cutoff_dt, cutoff_iso = _parse_iso_utc(record["cutoff"], "cutoff")
        target_dt, target_iso = _parse_iso_utc(record["target_at"], "target_at")

        if self.universe_times[universe_id] > cutoff_dt:
            raise ValueError("UNIVERSE_FROZEN_AFTER_CUTOFF")
        if not (cutoff_dt < target_dt):
            raise ValueError("EVENT_TIME_INVALID")

        normalized = {
            "contract": CONTRACT,
            "record_type": "EVENT",
            "event_id": event_id,
            "universe_id": universe_id,
            "asset_id": asset_id,
            "event_definition": ev_def,
            "currency": currency,
            "calendar": calendar,
            "cutoff": cutoff_iso,
            "horizon": horizon,
            "target_at": target_iso,
            "source_id": source_id,
            "protocol_hash": protocol_hash,
        }
        existing = self.events.get(event_id)
        if existing is not None:
            if existing == normalized:
                self.duplicates_ignored += 1
                return "DUPLICATE_IGNORED"
            raise ValueError("EVENT_CONFLICT")
        self.events[event_id] = normalized
        self.event_times[event_id] = (cutoff_dt, target_dt)
        return "ACCEPTED"

    def _ingest_forecast(self, record: Dict[str, Any]) -> str:
        _require_keys(record, FORECAST_REQUIRED_KEYS, FORECAST_OPTIONAL_KEYS)
        forecast_id = _require_id(record["forecast_id"], "forecast_id")
        event_id = _require_id(record["event_id"], "event_id")
        model_version = _require_id(record["model_version"], "model_version")
        input_hash = _require_sha256(record["input_hash"], "input_hash")
        avail_dt, avail_iso = _parse_iso_utc(record["available_at"], "available_at")
        issued_dt, issued_iso = _parse_iso_utc(record["issued_at"], "issued_at")
        status = record["status"]
        p_raw = record["p"]
        reason_code = _require_code(record["reason_code"], "reason_code")

        if status not in FORECAST_STATUSES:
            raise ValueError("FORECAST_STATUS_INVALID")
        if status == "FORECAST":
            if not _is_finite_number(p_raw) or not (0.0 <= float(p_raw) <= 1.0):
                raise ValueError("PROBABILITY_INVALID")
            p_val: Optional[float] = float(p_raw)
        else:
            if p_raw is not None:
                raise ValueError("PROBABILITY_MUST_BE_NULL")
            p_val = None

        event = self.events.get(event_id)
        if event is None:
            if not self.universes:
                raise ValueError("UNIVERSE_NOT_FROZEN")
            raise ValueError("EVENT_NOT_FOUND")
        universe_id = event["universe_id"]
        universe = self.universes.get(universe_id)
        if universe is None:
            raise ValueError("UNIVERSE_NOT_FROZEN")
        if model_version not in universe["expected_model_versions"]:
            raise ValueError("MODEL_NOT_IN_FROZEN_UNIVERSE")

        protocol_hash = event["protocol_hash"]
        if "protocol_hash" in record:
            provided_proto = _require_sha256(record["protocol_hash"], "protocol_hash")
            if provided_proto != protocol_hash:
                raise ValueError("FORECAST_PROTOCOL_MISMATCH")

        cutoff_dt, target_dt = self.event_times[event_id]
        frozen_dt = self.universe_times[universe_id]
        if frozen_dt > issued_dt:
            raise ValueError("UNIVERSE_FROZEN_AFTER_FORECAST")
        if not (avail_dt <= issued_dt <= cutoff_dt < target_dt):
            raise ValueError("FORECAST_TIME_INVALID")

        normalized = {
            "contract": CONTRACT,
            "record_type": "FORECAST",
            "forecast_id": forecast_id,
            "event_id": event_id,
            "model_version": model_version,
            "protocol_hash": protocol_hash,
            "input_hash": input_hash,
            "available_at": avail_iso,
            "issued_at": issued_iso,
            "status": status,
            "p": p_val,
            "reason_code": reason_code,
        }
        slot_key = (event_id, model_version, protocol_hash)
        by_id = self.forecasts_by_id.get(forecast_id)
        by_slot = self.forecasts_by_slot.get(slot_key)
        if by_id is not None or by_slot is not None:
            if by_id == normalized and by_slot == normalized:
                self.duplicates_ignored += 1
                return "DUPLICATE_IGNORED"
            raise ValueError("FORECAST_CONFLICT")

        self.forecasts_by_id[forecast_id] = normalized
        self.forecasts_by_slot[slot_key] = normalized
        self.forecast_times[forecast_id] = (avail_dt, issued_dt)
        return "ACCEPTED"

    def _ingest_decision(self, record: Dict[str, Any]) -> str:
        _require_keys(record, DECISION_REQUIRED_KEYS, DECISION_OPTIONAL_KEYS)
        decision_id = _require_id(record["decision_id"], "decision_id")
        forecast_id = _require_id(record["forecast_id"], "forecast_id")
        policy_version = _require_id(record["policy_version"], "policy_version")
        action = record["action"]
        reason_code = _require_code(record["reason_code"], "reason_code")
        decided_dt, decided_iso = _parse_iso_utc(record["decided_at"], "decided_at")
        benchmark_id = _require_id(record["benchmark_id"], "benchmark_id")

        if action not in DECISION_ACTIONS:
            raise ValueError("DECISION_ACTION_INVALID")

        cost_model = record["cost_model"]
        if isinstance(cost_model, str):
            cost_model = _require_id(cost_model, "cost_model")
        elif isinstance(cost_model, dict) and cost_model:
            cost_model = _check_finite_json(cost_model, "cost_model")
        else:
            raise ValueError("COST_MODEL_INVALID")

        forecast = self.forecasts_by_id.get(forecast_id)
        if forecast is None:
            raise ValueError("FORECAST_NOT_FOUND")
        event_id = forecast["event_id"]
        _, issued_dt = self.forecast_times[forecast_id]
        cutoff_dt, _ = self.event_times[event_id]
        if not (issued_dt <= decided_dt <= cutoff_dt):
            raise ValueError("DECISION_TIME_INVALID")

        normalized: Dict[str, Any] = {
            "contract": CONTRACT,
            "record_type": "DECISION",
            "decision_id": decision_id,
            "forecast_id": forecast_id,
            "policy_version": policy_version,
            "action": action,
            "reason_code": reason_code,
            "decided_at": decided_iso,
            "cost_model": cost_model,
            "benchmark_id": benchmark_id,
        }
        if "conditional_payoff_assumptions" in record and record["conditional_payoff_assumptions"] is not None:
            assumptions = record["conditional_payoff_assumptions"]
            if not isinstance(assumptions, dict):
                raise ValueError("PAYOFF_ASSUMPTIONS_INVALID")
            normalized["conditional_payoff_assumptions"] = _check_finite_json(
                assumptions, "conditional_payoff_assumptions"
            )
        if "conditional_payoff_source" in record and record["conditional_payoff_source"] is not None:
            normalized["conditional_payoff_source"] = _require_non_empty_str(
                record["conditional_payoff_source"], "conditional_payoff_source"
            )

        slot_key = (forecast_id, policy_version)
        by_id = self.decisions_by_id.get(decision_id)
        by_slot = self.decisions_by_slot.get(slot_key)
        if by_id is not None or by_slot is not None:
            if by_id == normalized and by_slot == normalized:
                self.duplicates_ignored += 1
                return "DUPLICATE_IGNORED"
            raise ValueError("DECISION_CONFLICT")

        self.decisions_by_id[decision_id] = normalized
        self.decisions_by_slot[slot_key] = normalized
        self.decision_times[decision_id] = decided_dt
        return "ACCEPTED"

    def _ingest_outcome(self, record: Dict[str, Any]) -> str:
        _require_keys(record, OUTCOME_REQUIRED_KEYS, OUTCOME_OPTIONAL_KEYS)
        event_id = _require_id(record["event_id"], "event_id")
        event = self.events.get(event_id)
        if event is None:
            raise ValueError("EVENT_NOT_FOUND")

        version = record["outcome_version"]
        if type(version) is not int or version < 1:
            raise ValueError("OUTCOME_VERSION_INVALID")

        obs_dt, obs_iso = _parse_iso_utc(record["observed_at"], "observed_at")
        source_hash = _require_sha256(record["source_hash"], "source_hash")
        resolution = record["resolution"]
        y_raw = record["y"]

        if resolution not in OUTCOME_RESOLUTIONS:
            raise ValueError("OUTCOME_RESOLUTION_INVALID")
        if resolution == "RESOLVED":
            if type(y_raw) is not int or y_raw not in (0, 1):
                raise ValueError("OUTCOME_Y_INVALID")
            y_val: Optional[int] = y_raw
        else:
            if y_raw is not None:
                raise ValueError("OUTCOME_Y_MUST_BE_NULL")
            y_val = None

        cutoff_dt, target_dt = self.event_times[event_id]
        if resolution == "PENDING":
            if obs_dt < cutoff_dt:
                raise ValueError("OUTCOME_TIME_INVALID")
        else:
            if obs_dt < target_dt:
                raise ValueError("OUTCOME_TIME_INVALID")

        supersedes = record.get("supersedes")
        revision_reason = record.get("revision_reason")
        if version == 1:
            if supersedes is not None or revision_reason is not None:
                raise ValueError("OUTCOME_REVISION_INVALID")
        else:
            if type(supersedes) is not int or supersedes != version - 1:
                raise ValueError("OUTCOME_REVISION_INVALID")
            revision_reason = _require_non_empty_str(revision_reason, "revision_reason")

        base_idx = record.get("base_index")
        target_idx = record.get("target_index")
        if base_idx is not None:
            if not _is_finite_number(base_idx) or float(base_idx) <= 0:
                raise ValueError("BASE_INDEX_INVALID")
            base_idx = float(base_idx)
        if target_idx is not None:
            if not _is_finite_number(target_idx) or float(target_idx) < 0:
                raise ValueError("TARGET_INDEX_INVALID")
            target_idx = float(target_idx)

        ev_def = event["event_definition"]
        if (
            resolution == "RESOLVED"
            and isinstance(ev_def, dict)
            and ev_def.get("rule") == "TOTAL_RETURN_GT_ZERO"
        ):
            if "target_index" in record and target_idx is None:
                raise ValueError("OUTCOME_VALUE_MISMATCH")
            if base_idx is not None and target_idx is not None:
                expected_y = 1 if target_idx > base_idx else 0
                if y_val != expected_y:
                    raise ValueError("OUTCOME_VALUE_MISMATCH")

        normalized: Dict[str, Any] = {
            "contract": CONTRACT,
            "record_type": "OUTCOME",
            "event_id": event_id,
            "outcome_version": version,
            "observed_at": obs_iso,
            "source_hash": source_hash,
            "resolution": resolution,
            "y": y_val,
        }
        if supersedes is not None:
            normalized["supersedes"] = supersedes
        if revision_reason is not None:
            normalized["revision_reason"] = revision_reason
        if "reason_code" in record and record["reason_code"] is not None:
            normalized["reason_code"] = _require_code(record["reason_code"], "reason_code")
        if "base_index" in record:
            normalized["base_index"] = base_idx
        if "target_index" in record:
            normalized["target_index"] = target_idx

        versions = self.outcomes_by_event.setdefault(event_id, {})
        existing = versions.get(version)
        if existing is not None:
            if existing == normalized:
                self.duplicates_ignored += 1
                return "DUPLICATE_IGNORED"
            raise ValueError("OUTCOME_CONFLICT")

        if version > 1:
            if supersedes not in versions:
                raise ValueError("OUTCOME_REVISION_INVALID")
            prior_dt = self.outcome_times[(event_id, supersedes)]
            if obs_dt < prior_dt:
                raise ValueError("OUTCOME_REVISION_TIME_INVALID")

        versions[version] = normalized
        self.outcome_times[(event_id, version)] = obs_dt
        return "ACCEPTED"

    def replay_as_of(self, as_of: str) -> Dict[str, Any]:
        as_of_dt, as_of_iso = _parse_iso_utc(as_of, "as_of")

        visible_universes = [
            self.universes[uid]
            for uid in sorted(self.universes)
            if self.universe_times[uid] <= as_of_dt
        ]
        visible_universe_ids = {u["universe_id"] for u in visible_universes}

        visible_events = [
            self.events[eid]
            for eid in sorted(self.events)
            if self.events[eid]["universe_id"] in visible_universe_ids
        ]

        decisions_by_fc: Dict[str, List[Dict[str, Any]]] = {}
        for did, dec in self.decisions_by_id.items():
            fc_id = dec["forecast_id"]
            if self.decision_times[did] <= as_of_dt and self.forecast_times[fc_id][1] <= as_of_dt:
                decisions_by_fc.setdefault(fc_id, []).append(dec)
        for fc_decs in decisions_by_fc.values():
            fc_decs.sort(key=lambda d: (self.decision_times[d["decision_id"]], d["decision_id"]))

        forecast_counts = {k: 0 for k in ("FORECAST", "ABSTAIN", "NO_DATA", "ERROR", "MISSING")}
        decision_counts = {k: 0 for k in ("INCLUDE", "REJECT", "DEFER", "NO_DECISION")}
        resolution_counts = {k: 0 for k in ("PENDING", "RESOLVED", "UNRESOLVED")}
        scorable_rejected = 0
        scorable_resolved = 0

        event_views: List[Dict[str, Any]] = []
        stream_items: List[Tuple[Tuple[datetime, int, str], Dict[str, Any]]] = []

        for u in visible_universes:
            stream_items.append(((self.universe_times[u["universe_id"]], RECORD_TYPE_ORDER["UNIVERSE"], u["universe_id"]), u))

        for ev in visible_events:
            eid = ev["event_id"]
            uid = ev["universe_id"]
            uni = self.universes[uid]
            stream_items.append(((self.universe_times[uid], RECORD_TYPE_ORDER["EVENT"], eid), ev))

            # Effective outcome as of as_of: highest outcome_version with observed_at <= as_of
            versions = self.outcomes_by_event.get(eid, {})
            visible_outcomes = [
                (ver, rec)
                for ver, rec in versions.items()
                if self.outcome_times[(eid, ver)] <= as_of_dt
            ]
            for ver, rec in sorted(visible_outcomes):
                stream_items.append(((self.outcome_times[(eid, ver)], RECORD_TYPE_ORDER["OUTCOME"], f"{eid}:{ver}"), rec))

            if visible_outcomes:
                _, eff_outcome = max(visible_outcomes, key=lambda pair: pair[0])
                outcome_view = dict(eff_outcome)
            else:
                outcome_view = {
                    "event_id": eid,
                    "outcome_version": None,
                    "observed_at": None,
                    "source_hash": None,
                    "resolution": "PENDING",
                    "y": None,
                }
            resolution_counts[outcome_view["resolution"]] += 1

            fc_views: Dict[str, Dict[str, Any]] = {}
            for model in uni["expected_model_versions"]:
                slot = (eid, model, ev["protocol_hash"])
                fc = self.forecasts_by_slot.get(slot)
                if fc is not None and self.forecast_times[fc["forecast_id"]][1] <= as_of_dt:
                    fc_id = fc["forecast_id"]
                    stream_items.append(((self.forecast_times[fc_id][1], RECORD_TYPE_ORDER["FORECAST"], fc_id), fc))
                    forecast_counts[fc["status"]] += 1

                    fc_decs = decisions_by_fc.get(fc_id, [])
                    for dec in fc_decs:
                        stream_items.append(((self.decision_times[dec["decision_id"]], RECORD_TYPE_ORDER["DECISION"], dec["decision_id"]), dec))
                    if fc_decs:
                        dec_view = fc_decs[-1]
                        decision_counts[dec_view["action"]] += 1
                    else:
                        dec_view = None
                        decision_counts["NO_DECISION"] += 1

                    scorable = fc["status"] == "FORECAST"
                    if scorable and dec_view is not None and dec_view["action"] == "REJECT":
                        scorable_rejected += 1
                    if scorable and outcome_view["resolution"] == "RESOLVED":
                        scorable_resolved += 1

                    fc_views[model] = {
                        "forecast_id": fc_id,
                        "status": fc["status"],
                        "p": fc["p"],
                        "reason_code": fc["reason_code"],
                        "available_at": fc["available_at"],
                        "issued_at": fc["issued_at"],
                        "input_hash": fc["input_hash"],
                        "decision": dec_view,
                        "scorable": scorable,
                    }
                else:
                    forecast_counts["MISSING"] += 1
                    decision_counts["NO_DECISION"] += 1
                    fc_views[model] = {
                        "forecast_id": None,
                        "status": "MISSING",
                        "p": None,
                        "reason_code": "MISSING_REPLY",
                        "available_at": None,
                        "issued_at": None,
                        "input_hash": None,
                        "decision": None,
                        "scorable": False,
                    }

            event_views.append({
                "event_id": eid,
                "universe_id": uid,
                "asset_id": ev["asset_id"],
                "currency": ev["currency"],
                "calendar": ev["calendar"],
                "cutoff": ev["cutoff"],
                "horizon": ev["horizon"],
                "target_at": ev["target_at"],
                "source_id": ev["source_id"],
                "protocol_hash": ev["protocol_hash"],
                "forecasts": fc_views,
                "outcome": outcome_view,
            })

        stream_items.sort(key=lambda item: item[0])
        event_stream = [item[1] for item in stream_items]

        snapshot: Dict[str, Any] = {
            "contract": CONTRACT,
            "as_of": as_of_iso,
            "frozen_universe": visible_universes,
            "events": event_views,
            "event_stream": event_stream,
            "status_counts": {
                "forecast": forecast_counts,
                "decision": decision_counts,
                "resolution": resolution_counts,
                "scorable_rejected_forecasts": scorable_rejected,
                "scorable_resolved_forecasts": scorable_resolved,
                "duplicates_ignored": self.duplicates_ignored,
            },
            "performance_quality": PERFORMANCE_QUALITY,
            **PERMISSIONS,
        }
        snapshot["reproducible_digest"] = sha256_hex(snapshot)
        return snapshot


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Offline forecast.v1 registry validator and as-of replay")
    parser.add_argument("--input", required=True, help="Path to forecast.v1 JSONL fixture/log")
    parser.add_argument("--as-of", required=True, help="Timezone-aware ISO 8601 replay cutoff timestamp")
    parser.add_argument("--out", help="Optional output path for deterministic JSON summary")
    args = parser.parse_args(argv)

    try:
        reg = ForecastRegistry()
        reg.ingest_all(load_jsonl(args.input))
        replay = reg.replay_as_of(args.as_of)
    except (OSError, ValueError) as exc:
        print(f"FORECAST_REGISTRY_BLOCKED {exc}", file=sys.stderr)
        return 1

    rendered = json.dumps(replay, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
