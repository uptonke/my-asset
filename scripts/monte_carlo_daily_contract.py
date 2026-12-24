"""Offline MC 2.8.1 daily risk data contract (RESEARCH_ONLY, stdlib-only).

Implements calendar eligibility, mark intake validation, point-in-time origin
projection, frozen exposure and TWD return/loss identities, and the 730-day /
500-complete-day non-bridged training coverage audit. Does not fetch, archive,
schedule, write databases or change weekly MC 2.6.16 / 2.7.12 protocols.
"""
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
import math
import re
from typing import Mapping, Sequence
from zoneinfo import ZoneInfo

from monte_carlo_daily_timing import _instant, taipei_window, validate_taipei_window

ADJUSTED_TOTAL_RETURN_PROXY = "ADJUSTED_TOTAL_RETURN_PROXY"
FX_SPOT_CLOSE_PROXY = "FX_SPOT_CLOSE_PROXY"
CRYPTO_CALENDAR = "CRYPTO_24X7"
SUPPORTED_EXPOSURE_BASIS = "VALID_AUTOMATED_CAPTURE"
LOOKBACK_CALENDAR_DAYS = 730
MIN_COMPLETE_DAYS = 500
WEIGHT_TOL = 1e-10
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False)


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _valid_positive(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0.0
    )


def _valid_nonneg(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0.0
    )


def _valid_finite(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


def _valid_currency(value):
    return isinstance(value, str) and bool(_CURRENCY_RE.fullmatch(value))


@dataclass(frozen=True)
class SessionInfo:
    session_date: date
    close_utc: datetime
    is_early_close: bool = False


@dataclass(frozen=True)
class ExchangeCalendar:
    """Explicit offline calendar with DST, holidays, overrides and early closes."""

    calendar_id: str
    calendar_version: str
    tz_name: str
    regular_close: time | None = None
    holidays: frozenset[date] = frozenset()
    closure_overrides: frozenset[date] = frozenset()
    early_closes: Mapping[date, time] = field(default_factory=dict)
    is_24x7: bool = False

    def __post_init__(self):
        if not _nonempty_str(self.calendar_id) or not _nonempty_str(self.calendar_version):
            raise ValueError("calendar_id and calendar_version are required")
        # Validate IANA timezone eagerly.
        ZoneInfo(self.tz_name)
        if not self.is_24x7 and self.regular_close is None:
            raise ValueError("regular_close required for non-24x7 calendars")

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.tz_name)

    def session_status(self, session_date: date) -> str:
        if not isinstance(session_date, date) or isinstance(session_date, datetime):
            raise ValueError("session_date must be a calendar date")
        if self.is_24x7:
            return "OPEN"
        if session_date in self.closure_overrides:
            return "CLOSURE_OVERRIDE"
        if session_date in self.holidays:
            return "HOLIDAY"
        if session_date.weekday() >= 5:
            return "WEEKEND"
        if session_date in self.early_closes:
            return "EARLY_CLOSE"
        return "OPEN"

    def is_open_session(self, session_date: date) -> bool:
        return self.session_status(session_date) in ("OPEN", "EARLY_CLOSE")

    def session_close_utc(self, session_date: date) -> datetime:
        if self.is_24x7:
            next_day = session_date + timedelta(days=1)
            return datetime.combine(next_day, time(0, 0), tzinfo=timezone.utc)
        status = self.session_status(session_date)
        if status not in ("OPEN", "EARLY_CLOSE"):
            raise ValueError(f"no close time for closed session {session_date} ({status})")
        close_time = self.early_closes.get(session_date, self.regular_close)
        local_dt = datetime.combine(session_date, close_time, tzinfo=self.tz)
        return _instant(local_dt)

    def expected_latest_completed_session(self, as_of_cutoff: datetime, max_lookback_days: int = 31) -> SessionInfo:
        cutoff_utc = _instant(as_of_cutoff)
        local_date = cutoff_utc.astimezone(self.tz).date()
        for offset in range(max_lookback_days + 1):
            candidate = local_date - timedelta(days=offset)
            status = self.session_status(candidate)
            if status not in ("OPEN", "EARLY_CLOSE"):
                continue
            close_utc = self.session_close_utc(candidate)
            if close_utc <= cutoff_utc:
                return SessionInfo(
                    session_date=candidate,
                    close_utc=close_utc,
                    is_early_close=(status == "EARLY_CLOSE"),
                )
        raise ValueError(f"no completed session found within {max_lookback_days} days of {cutoff_utc.isoformat()}")


@dataclass(frozen=True)
class MarketMark:
    instrument: str
    vendor: str
    currency: str
    adjustment_basis: str
    snapshot_id: str
    exchange_zone: str
    calendar_id: str
    calendar_version: str
    local_session: date
    price: float
    observed: datetime
    acquired: datetime
    recorded: datetime
    is_carried_forward: bool = False
    is_revision: bool = False
    prior_session: date | None = None
    revision_recorded: datetime | None = None

    def to_canonical_dict(self):
        return {
            "instrument": self.instrument,
            "vendor": self.vendor,
            "currency": self.currency,
            "adjustment_basis": self.adjustment_basis,
            "snapshot_id": self.snapshot_id,
            "exchange_zone": self.exchange_zone,
            "calendar_id": self.calendar_id,
            "calendar_version": self.calendar_version,
            "local_session": self.local_session.isoformat(),
            "price": float(self.price),
            "observed_utc": _instant(self.observed).isoformat(),
            "acquired_utc": _instant(self.acquired).isoformat(),
            "recorded_utc": _instant(self.recorded).isoformat(),
            "is_carried_forward": bool(self.is_carried_forward),
            "is_revision": bool(self.is_revision),
            "prior_session": self.prior_session.isoformat() if self.prior_session is not None else None,
        }


@dataclass(frozen=True)
class Holding:
    instrument: str
    currency: str
    weight: float
    vendor: str
    adjustment_basis: str
    snapshot_id: str
    calendar_id: str
    calendar_version: str


@dataclass(frozen=True)
class ExposureSnapshot:
    origin_date: date
    snapshot_id: str
    holdings: tuple[Holding, ...]
    cash_twd_weight: float
    exposure_basis: str


def _classify_mark(
    mark: MarketMark,
    cal: ExchangeCalendar,
    *,
    expected_session: date,
    nominal_prior_date: date,
    cutoff: datetime,
    decision: datetime | None = None,
    archived: datetime | None = None,
    origin_date: date | None = None,
    allow_closure_carry: bool = False,
) -> tuple[str, bool]:
    """Return (status_code, training_eligible) for a single instrument mark."""
    if not _valid_positive(mark.price):
        return ("INVALID_PRICE", False)
    if (
        not _nonempty_str(mark.vendor)
        or not _nonempty_str(mark.snapshot_id)
        or not _valid_currency(mark.currency)
        or not _nonempty_str(mark.adjustment_basis)
        or mark.exchange_zone != cal.tz_name
        or mark.calendar_id != cal.calendar_id
        or mark.calendar_version != cal.calendar_version
    ):
        return ("METADATA_MISMATCH", False)
    try:
        cutoff_utc = _instant(cutoff)
        if mark.revision_recorded is not None and _instant(mark.revision_recorded) > cutoff_utc:
            return ("LATE_REVISION", False)
        if mark.is_revision:
            rev_time = mark.revision_recorded if mark.revision_recorded is not None else mark.recorded
            if _instant(rev_time) > cutoff_utc:
                return ("LATE_REVISION", False)
        if origin_date is not None and decision is not None and archived is not None:
            win = taipei_window(origin_date)
            validate_taipei_window(
                origin_date,
                observed=mark.observed,
                acquired=mark.acquired,
                recorded=mark.recorded,
                cutoff=win["cutoff"],
                decision=decision,
                archived=archived,
                start=win["start"],
                end=win["end"],
            )
        else:
            obs_u = _instant(mark.observed)
            acq_u = _instant(mark.acquired)
            rec_u = _instant(mark.recorded)
            if not obs_u <= acq_u <= rec_u <= cutoff_utc:
                return ("INVALID_TIMING", False)
    except ValueError:
        return ("INVALID_TIMING", False)

    nominal_status = cal.session_status(nominal_prior_date)
    if mark.is_carried_forward:
        if nominal_status in ("OPEN", "EARLY_CLOSE"):
            return ("INVALID_CARRY_ON_OPEN_SESSION", False)
        if not allow_closure_carry:
            return ("CARRIED_MARK_DISALLOWED", False)
        if mark.local_session < expected_session:
            return ("STALE_INPUT", False)
        if mark.local_session > expected_session:
            return ("FUTURE_SESSION", False)
        return ("SCHEDULED_CLOSURE_CARRIED", False)

    if mark.local_session < expected_session:
        return ("STALE_INPUT", False)
    if mark.local_session > expected_session:
        return ("FUTURE_SESSION", False)
    return ("VALID_OPEN", True)


def validate_origin_marks(
    origin_date: date,
    *,
    marks: Sequence[MarketMark],
    calendars: Mapping[str, ExchangeCalendar],
    decision: datetime,
    archived: datetime,
    allow_closure_carry: bool = False,
) -> dict:
    """Validate candidate marks for one Asia/Taipei daily origin (fail-closed)."""
    if not calendars:
        raise ValueError("calendars must not be empty")
    win = taipei_window(origin_date)
    cutoff = win["cutoff"]
    nominal_prior = origin_date - timedelta(days=1)

    by_instrument: dict[str, MarketMark] = {}
    for mark in marks:
        if mark.instrument in by_instrument:
            raise ValueError(f"duplicate mark for instrument {mark.instrument}")
        by_instrument[mark.instrument] = mark

    statuses: dict[str, str] = {}
    training_eligible: dict[str, bool] = {}
    expected_sessions: dict[str, str] = {}
    ready_for_forecast = True

    for instrument, cal in sorted(calendars.items()):
        expected = cal.expected_latest_completed_session(cutoff)
        expected_sessions[instrument] = expected.session_date.isoformat()
        mark = by_instrument.get(instrument)
        if mark is None:
            nominal_status = cal.session_status(nominal_prior)
            if nominal_status not in ("OPEN", "EARLY_CLOSE"):
                statuses[instrument] = "SCHEDULED_CLOSURE"
            else:
                statuses[instrument] = "MISSING_OPEN_SESSION"
            training_eligible[instrument] = False
            ready_for_forecast = False
            continue
        status, eligible = _classify_mark(
            mark,
            cal,
            expected_session=expected.session_date,
            nominal_prior_date=nominal_prior,
            cutoff=cutoff,
            decision=decision,
            archived=archived,
            origin_date=origin_date,
            allow_closure_carry=allow_closure_carry,
        )
        statuses[instrument] = status
        training_eligible[instrument] = eligible
        if status != "VALID_OPEN":
            ready_for_forecast = False

    return {
        "origin_date": origin_date.isoformat(),
        "cutoff_utc": _instant(cutoff).isoformat(),
        "start_utc": _instant(win["start"]).isoformat(),
        "end_utc": _instant(win["end"]).isoformat(),
        "expected_sessions": expected_sessions,
        "statuses": statuses,
        "training_eligible": training_eligible,
        "ready_for_forecast": ready_for_forecast,
        "research_only": True,
        "execution_permission": False,
        "trade_signal_enabled": False,
    }


def project_origin_inputs(
    origin_date: date,
    *,
    marks: Sequence[MarketMark],
    calendars: Mapping[str, ExchangeCalendar],
) -> dict:
    """Project strictly pre-cutoff inputs for an origin so future edits cannot leak."""
    win = taipei_window(origin_date)
    cutoff_utc = _instant(win["cutoff"])
    selected: dict[str, dict] = {}
    seen_snapshots: set[str] = set()

    for instrument in sorted(calendars):
        cal = calendars[instrument]
        expected = cal.expected_latest_completed_session(cutoff_utc).session_date
        candidates = []
        for mark in marks:
            if mark.instrument != instrument:
                continue
            try:
                obs_u = _instant(mark.observed)
                acq_u = _instant(mark.acquired)
                rec_u = _instant(mark.recorded)
                rev_u = _instant(mark.revision_recorded) if mark.revision_recorded is not None else None
            except ValueError:
                continue
            if not (obs_u <= acq_u <= rec_u <= cutoff_utc):
                continue
            if mark.local_session > expected:
                continue
            if rev_u is not None and rev_u > cutoff_utc:
                continue
            if mark.is_revision:
                rev_time = rev_u if rev_u is not None else rec_u
                if rev_time > cutoff_utc:
                    continue
            if mark.is_carried_forward:
                continue
            if mark.local_session != expected:
                continue
            if not _valid_positive(mark.price):
                raise ValueError(f"invalid pre-cutoff price for {instrument}")
            if (
                not _nonempty_str(mark.vendor)
                or not _nonempty_str(mark.snapshot_id)
                or not _valid_currency(mark.currency)
                or not _nonempty_str(mark.adjustment_basis)
                or mark.exchange_zone != cal.tz_name
                or mark.calendar_id != cal.calendar_id
                or mark.calendar_version != cal.calendar_version
            ):
                raise ValueError(f"metadata mismatch for {instrument}")
            candidates.append(mark)
        if len(candidates) > 1:
            raise ValueError(f"duplicate pre-cutoff marks for {instrument}")
        if len(candidates) == 1:
            chosen = candidates[0]
            if chosen.snapshot_id in seen_snapshots:
                raise ValueError(f"duplicate snapshot_id {chosen.snapshot_id}")
            seen_snapshots.add(chosen.snapshot_id)
            selected[instrument] = chosen.to_canonical_dict()

    payload = {
        "origin_date": origin_date.isoformat(),
        "cutoff_utc": cutoff_utc.isoformat(),
        "selected": selected,
    }
    return {
        **payload,
        "input_sha256": _digest(_encode(payload)),
        "research_only": True,
    }


def validate_exposure(exposure: ExposureSnapshot | None) -> None:
    """Validate frozen holdings, explicit TWD cash and source identities."""
    if exposure is None or not isinstance(exposure, ExposureSnapshot):
        raise ValueError("missing exposure snapshot blocks origin")
    if exposure.exposure_basis != SUPPORTED_EXPOSURE_BASIS:
        raise ValueError(f"unsupported exposure_basis: {exposure.exposure_basis}")
    if not _nonempty_str(exposure.snapshot_id):
        raise ValueError("exposure snapshot_id is required")
    if not _valid_nonneg(exposure.cash_twd_weight):
        raise ValueError("cash_twd_weight must be finite and non-negative")
    if not exposure.holdings:
        raise ValueError("holdings must not be empty")

    seen: set[str] = set()
    weight_sum = exposure.cash_twd_weight
    for h in exposure.holdings:
        if not _nonempty_str(h.instrument) or h.instrument in seen:
            raise ValueError(f"invalid or duplicate holding instrument: {h.instrument}")
        seen.add(h.instrument)
        if not _valid_currency(h.currency):
            raise ValueError(f"unsupported currency for {h.instrument}: {h.currency}")
        if not _valid_positive(h.weight):
            raise ValueError(f"holding weight must be finite and > 0 for {h.instrument}")
        if (
            not _nonempty_str(h.vendor)
            or not _nonempty_str(h.snapshot_id)
            or not _nonempty_str(h.adjustment_basis)
            or not _nonempty_str(h.calendar_id)
            or not _nonempty_str(h.calendar_version)
        ):
            raise ValueError(f"missing source identity for holding {h.instrument}")
        weight_sum += h.weight

    if not math.isclose(weight_sum, 1.0, rel_tol=0.0, abs_tol=WEIGHT_TOL):
        raise ValueError(f"weights plus cash must sum to 1.0, got {weight_sum}")


def compute_twd_return(
    *,
    p0: float,
    p1: float,
    f0: float,
    f1: float,
    currency: str,
    basis0: str = ADJUSTED_TOTAL_RETURN_PROXY,
    basis1: str = ADJUSTED_TOTAL_RETURN_PROXY,
) -> float:
    """Simple TWD return (P1 * F1) / (P0 * F0) - 1, where F is TWD per 1 local unit."""
    if not _valid_currency(currency):
        raise ValueError(f"unsupported currency: {currency}")
    if basis0 != basis1 or not _nonempty_str(basis0):
        raise ValueError("adjustment_basis mismatch across return interval")
    if not (_valid_positive(p0) and _valid_positive(p1)):
        raise ValueError("prices P0 and P1 must be finite and > 0")
    if not (_valid_positive(f0) and _valid_positive(f1)):
        raise ValueError("FX rates F0 and F1 must be finite and > 0")
    if currency == "TWD" and (f0 != 1.0 or f1 != 1.0):
        raise ValueError("TWD asset requires exact FX identity F=1.0")
    return (float(p1) * float(f1)) / (float(p0) * float(f0)) - 1.0


def compute_portfolio_loss(
    exposure: ExposureSnapshot,
    *,
    asset_returns: Mapping[str, float],
) -> dict:
    """Hypothetical fixed-exposure fractional loss = -sum(w_i * r_i); cash earns zero."""
    validate_exposure(exposure)
    portfolio_return = 0.0
    contributions: dict[str, float] = {}
    for h in exposure.holdings:
        if h.instrument not in asset_returns:
            raise ValueError(f"missing return for holding {h.instrument}")
        r_i = asset_returns[h.instrument]
        if not _valid_finite(r_i):
            raise ValueError(f"non-finite return for holding {h.instrument}")
        c_i = float(h.weight) * float(r_i)
        contributions[h.instrument] = c_i
        portfolio_return += c_i

    return {
        "origin_date": exposure.origin_date.isoformat(),
        "exposure_snapshot_id": exposure.snapshot_id,
        "contributions": contributions,
        "cash_twd_weight": float(exposure.cash_twd_weight),
        "cash_contribution": 0.0,
        "portfolio_return": portfolio_return,
        "fractional_loss": -portfolio_return,
        "metric_scope": "HYPOTHETICAL_FIXED_EXPOSURE_RESEARCH_ONLY",
        "research_only": True,
        "nav_effect": False,
        "ledger_effect": False,
        "trade_signal_enabled": False,
        "execution_permission": False,
    }


def audit_training_coverage(
    origin_date: date,
    *,
    instruments: Sequence[str],
    calendars: Mapping[str, ExchangeCalendar],
    marks: Sequence[MarketMark],
    lookback_days: int = LOOKBACK_CALENDAR_DAYS,
    min_complete_days: int = MIN_COMPLETE_DAYS,
    as_of_cutoff: datetime | None = None,
) -> dict:
    """Audit shared, non-bridged one-day training rows over the calendar lookback window.

    Never bridges weekends, holidays, carried-forward closure marks or missing gaps,
    and never relaxes min_complete_days.
    """
    if not instruments:
        raise ValueError("instruments must not be empty")
    if lookback_days < 2:
        raise ValueError("lookback_days must be >= 2")
    if min_complete_days < 1:
        raise ValueError("min_complete_days must be >= 1")
    for inst in instruments:
        if inst not in calendars:
            raise ValueError(f"missing calendar for {inst}")

    inst_set = tuple(dict.fromkeys(instruments))
    window_start = origin_date - timedelta(days=lookback_days - 1)
    dates = [window_start + timedelta(days=i) for i in range(lookback_days)]
    date_set = set(dates)

    # Index marks by (instrument, local_session); reject duplicate session marks.
    indexed: dict[tuple[str, date], MarketMark] = {}
    for mark in marks:
        if mark.instrument not in inst_set or mark.local_session not in date_set:
            continue
        key = (mark.instrument, mark.local_session)
        if key in indexed:
            raise ValueError(f"duplicate mark for {mark.instrument} on {mark.local_session}")
        indexed[key] = mark

    day_statuses: dict[date, dict[str, str]] = {}
    exclusion_by_reason: Counter[str] = Counter()
    exclusion_by_instrument: Counter[str] = Counter()
    cutoff_utc = _instant(as_of_cutoff) if as_of_cutoff is not None else None

    for d in dates:
        statuses_d: dict[str, str] = {}
        for inst in inst_set:
            cal = calendars[inst]
            session_state = cal.session_status(d)
            mark = indexed.get((inst, d))
            if session_state not in ("OPEN", "EARLY_CLOSE"):
                statuses_d[inst] = "CARRIED_MARK_EXCLUDED" if (mark and mark.is_carried_forward) else "SCHEDULED_CLOSURE"
                continue
            if mark is None:
                statuses_d[inst] = "MISSING_OPEN_SESSION"
                continue
            if mark.is_carried_forward:
                statuses_d[inst] = "CARRIED_MARK_EXCLUDED"
                continue
            if not _valid_positive(mark.price):
                statuses_d[inst] = "INVALID_PRICE"
                continue
            if (
                not _nonempty_str(mark.vendor)
                or not _nonempty_str(mark.snapshot_id)
                or not _valid_currency(mark.currency)
                or not _nonempty_str(mark.adjustment_basis)
                or mark.exchange_zone != cal.tz_name
                or mark.calendar_id != cal.calendar_id
                or mark.calendar_version != cal.calendar_version
            ):
                statuses_d[inst] = "METADATA_MISMATCH"
                continue
            try:
                obs_u = _instant(mark.observed)
                acq_u = _instant(mark.acquired)
                rec_u = _instant(mark.recorded)
                if not obs_u <= acq_u <= rec_u:
                    statuses_d[inst] = "INVALID_TIMING"
                    continue
                if cutoff_utc is not None and (obs_u > cutoff_utc or rec_u > cutoff_utc):
                    statuses_d[inst] = "LATE_REVISION"
                    continue
            except ValueError:
                statuses_d[inst] = "INVALID_TIMING"
                continue
            statuses_d[inst] = "VALID_OPEN"
        day_statuses[d] = statuses_d

    daily_ledger = []
    complete_dates = []
    for idx, d in enumerate(dates):
        curr = day_statuses[d]
        reasons: list[str] = []
        for inst, st in curr.items():
            if st != "VALID_OPEN":
                reasons.append(st)
                exclusion_by_instrument[inst] += 1
        if idx == 0:
            reasons.append("WINDOW_START_NO_PRIOR")
        else:
            prev = day_statuses[dates[idx - 1]]
            if any(st != "VALID_OPEN" for st in prev.values()):
                reasons.append("NO_BRIDGE_PRIOR_DAY_EXCLUDED")
        unique_reasons = sorted(set(reasons))
        complete = not unique_reasons
        if complete:
            complete_dates.append(d.isoformat())
        else:
            for r in unique_reasons:
                exclusion_by_reason[r] += 1
        daily_ledger.append(
            {
                "date": d.isoformat(),
                "complete": complete,
                "excluded_reasons": unique_reasons,
                "by_instrument": dict(curr),
            }
        )

    complete_days = len(complete_dates)
    training_eligible = complete_days >= min_complete_days
    return {
        "origin_date": origin_date.isoformat(),
        "window_start": window_start.isoformat(),
        "window_end": origin_date.isoformat(),
        "lookback_calendar_days": lookback_days,
        "min_complete_days": min_complete_days,
        "complete_days": complete_days,
        "complete_dates": complete_dates,
        "training_eligible": training_eligible,
        "status": "FEASIBLE" if training_eligible else "BLOCKED_INSUFFICIENT_COVERAGE",
        "daily_ledger": daily_ledger,
        "exclusion_counts_by_reason": dict(sorted(exclusion_by_reason.items())),
        "exclusion_counts_by_instrument": dict(sorted(exclusion_by_instrument.items())),
        "threshold_relaxed": False,
        "gap_bridging_allowed": False,
        "research_only": True,
        "execution_permission": False,
        "trade_signal_enabled": False,
    }
