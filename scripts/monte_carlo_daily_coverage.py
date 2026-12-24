"""Offline MC 2.8.2 daily training coverage policy comparison & xcals adapter.

Compares three explicit, non-silent coverage policies on identical inputs:
  - CALENDAR_730_STRICT: ADR 0014 baseline (730 calendar days, >=500 strict 1-day rows).
  - CALENDAR_1095_STRICT: 3-year window (1095 calendar days, >=500 strict 1-day rows).
  - COMMON_OPEN_SESSION_500: consecutive common open sessions (>=500 rows, allows
    scheduled closures only with explicit calendar_span_days tagging; NEVER bridges
    missing open sessions or carried-forward closure marks).

RESEARCH_ONLY. No live fetching, DB writes, scheduling or weekly protocol changes.
"""
from collections import Counter
from datetime import date, datetime, time, timedelta
from typing import Mapping, Sequence
from zoneinfo import ZoneInfo

from monte_carlo_daily_contract import (
    LOOKBACK_CALENDAR_DAYS,
    MIN_COMPLETE_DAYS,
    ExchangeCalendar,
    MarketMark,
    audit_training_coverage,
    _nonempty_str,
    _valid_currency,
    _valid_positive,
)
from monte_carlo_daily_timing import _instant

CALENDAR_730_STRICT = "CALENDAR_730_STRICT"
CALENDAR_1095_STRICT = "CALENDAR_1095_STRICT"
COMMON_OPEN_SESSION_500 = "COMMON_OPEN_SESSION_500"


def _audit_common_open_sessions(
    origin_date: date,
    *,
    instruments: Sequence[str],
    calendars: Mapping[str, ExchangeCalendar],
    marks: Sequence[MarketMark],
    lookback_days: int = 1095,
    min_complete_days: int = MIN_COMPLETE_DAYS,
    as_of_cutoff: datetime | None = None,
) -> dict:
    """Count consecutive common-open-session pairs without bridging missing gaps."""
    inst_set = tuple(dict.fromkeys(instruments))
    window_start = origin_date - timedelta(days=lookback_days - 1)
    dates = [window_start + timedelta(days=i) for i in range(lookback_days)]
    date_set = set(dates)
    cutoff_utc = _instant(as_of_cutoff) if as_of_cutoff is not None else None

    indexed: dict[tuple[str, date], MarketMark] = {}
    for mark in marks:
        if mark.instrument not in inst_set or mark.local_session not in date_set:
            continue
        key = (mark.instrument, mark.local_session)
        if key in indexed:
            raise ValueError(f"duplicate mark for {mark.instrument} on {mark.local_session}")
        indexed[key] = mark

    span_counts: Counter[str] = Counter()
    complete_dates: list[str] = []
    exclusion_by_reason: Counter[str] = Counter()
    gap_breaks = 0
    prev_valid_date: date | None = None

    for d in dates:
        all_open = all(calendars[inst].is_open_session(d) for inst in inst_set)
        if not all_open:
            # Scheduled closure only: preserves prev_valid_date so Fri->Mon can be explicitly tagged.
            exclusion_by_reason["SCHEDULED_CLOSURE"] += 1
            continue

        day_ok = True
        for inst in inst_set:
            cal = calendars[inst]
            mark = indexed.get((inst, d))
            if mark is None:
                exclusion_by_reason["MISSING_OPEN_SESSION"] += 1
                day_ok = False
                continue
            if mark.is_carried_forward:
                exclusion_by_reason["CARRIED_MARK_EXCLUDED"] += 1
                day_ok = False
                continue
            if not _valid_positive(mark.price):
                exclusion_by_reason["INVALID_PRICE"] += 1
                day_ok = False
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
                exclusion_by_reason["METADATA_MISMATCH"] += 1
                day_ok = False
                continue
            try:
                obs_u = _instant(mark.observed)
                acq_u = _instant(mark.acquired)
                rec_u = _instant(mark.recorded)
                if not obs_u <= acq_u <= rec_u:
                    exclusion_by_reason["INVALID_TIMING"] += 1
                    day_ok = False
                    continue
                if cutoff_utc is not None and (obs_u > cutoff_utc or rec_u > cutoff_utc):
                    exclusion_by_reason["LATE_REVISION"] += 1
                    day_ok = False
                    continue
            except ValueError:
                exclusion_by_reason["INVALID_TIMING"] += 1
                day_ok = False
                continue

        if not day_ok:
            # Break the sequence so missing open sessions / carries are NEVER bridged!
            prev_valid_date = None
            gap_breaks += 1
            continue

        if prev_valid_date is not None:
            span = (d - prev_valid_date).days
            span_counts[str(span)] += 1
            complete_dates.append(d.isoformat())
        prev_valid_date = d

    complete_days = len(complete_dates)
    training_eligible = complete_days >= min_complete_days
    return {
        "policy": COMMON_OPEN_SESSION_500,
        "origin_date": origin_date.isoformat(),
        "window_start": window_start.isoformat(),
        "window_end": origin_date.isoformat(),
        "lookback_calendar_days": lookback_days,
        "min_complete_days": min_complete_days,
        "complete_days": complete_days,
        "complete_dates": complete_dates,
        "training_eligible": training_eligible,
        "status": "FEASIBLE" if training_eligible else "BLOCKED_INSUFFICIENT_COVERAGE",
        "calendar_span_counts": dict(sorted(span_counts.items(), key=lambda kv: int(kv[0]))),
        "excluded_gap_breaks": gap_breaks,
        "exclusion_counts_by_reason": dict(sorted(exclusion_by_reason.items())),
        "threshold_relaxed": False,
        "gap_bridging_allowed": False,
        "closure_span_allowed": True,
        "variance_scaling_note": (
            "Pairs spanning weekends/holidays (calendar_span_days > 1) are NOT uniform "
            "24-hour variance intervals; treat volatility estimates as session-interval proxies."
        ),
        "research_only": True,
        "execution_permission": False,
        "trade_signal_enabled": False,
    }


def compare_coverage_policies(
    origin_date: date,
    *,
    instruments: Sequence[str],
    calendars: Mapping[str, ExchangeCalendar],
    marks: Sequence[MarketMark],
    min_complete_days: int = MIN_COMPLETE_DAYS,
    as_of_cutoff: datetime | None = None,
) -> dict:
    """Compare ADR 0014 baseline, 1095-day strict, and common-open-session policies."""
    p730 = audit_training_coverage(
        origin_date,
        instruments=instruments,
        calendars=calendars,
        marks=marks,
        lookback_days=LOOKBACK_CALENDAR_DAYS,
        min_complete_days=min_complete_days,
        as_of_cutoff=as_of_cutoff,
    )
    p1095 = audit_training_coverage(
        origin_date,
        instruments=instruments,
        calendars=calendars,
        marks=marks,
        lookback_days=1095,
        min_complete_days=min_complete_days,
        as_of_cutoff=as_of_cutoff,
    )
    psess = _audit_common_open_sessions(
        origin_date,
        instruments=instruments,
        calendars=calendars,
        marks=marks,
        lookback_days=1095,
        min_complete_days=min_complete_days,
        as_of_cutoff=as_of_cutoff,
    )
    return {
        "origin_date": origin_date.isoformat(),
        "instruments": list(dict.fromkeys(instruments)),
        "policies": {
            CALENDAR_730_STRICT: {"policy": CALENDAR_730_STRICT, **p730},
            CALENDAR_1095_STRICT: {"policy": CALENDAR_1095_STRICT, **p1095},
            COMMON_OPEN_SESSION_500: psess,
        },
        "research_only": True,
        "execution_permission": False,
        "trade_signal_enabled": False,
    }


def load_exchange_calendar(
    calendar_id: str,
    start_date: date,
    end_date: date,
    *,
    version_tag: str | None = None,
) -> ExchangeCalendar:
    """Optional adapter building an ExchangeCalendar from exchange_calendars + closure overrides."""
    if calendar_id not in ("XTAI", "XNYS"):
        raise ValueError(f"unsupported exchange calendar: {calendar_id}")
    if end_date < start_date:
        raise ValueError("end_date must be >= start_date")

    import exchange_calendars as xcals
    import pandas as pd
    from performance_calendar import CLOSURE_OVERRIDES

    xcal = xcals.get_calendar(calendar_id)
    tz = ZoneInfo(str(xcal.tz))
    sessions = xcal.sessions_in_range(pd.Timestamp(start_date), pd.Timestamp(end_date))
    session_dates = {s.date() for s in sessions}

    overrides = frozenset(
        ts.date()
        for ts in CLOSURE_OVERRIDES.get(calendar_id, ())
        if start_date <= ts.date() <= end_date
    )

    close_times: dict[date, time] = {}
    for s in sessions:
        d = s.date()
        if d in overrides:
            continue
        local_close = xcal.session_close(s).to_pydatetime().astimezone(tz)
        close_times[d] = time(local_close.hour, local_close.minute, local_close.second)

    if not close_times:
        raise ValueError(f"no open sessions found for {calendar_id} in [{start_date}, {end_date}]")

    regular_close = Counter(close_times.values()).most_common(1)[0][0]
    early_closes = {d: t for d, t in close_times.items() if t != regular_close}

    holidays = set()
    curr = start_date
    while curr <= end_date:
        if curr.weekday() < 5 and curr not in session_dates and curr not in overrides:
            holidays.add(curr)
        curr += timedelta(days=1)

    return ExchangeCalendar(
        calendar_id=calendar_id,
        calendar_version=version_tag or f"xcals-{xcals.__version__}:{calendar_id}:{start_date.isoformat()}:{end_date.isoformat()}",
        tz_name=str(xcal.tz),
        regular_close=regular_close,
        holidays=frozenset(holidays),
        closure_overrides=overrides,
        early_closes=early_closes,
    )
