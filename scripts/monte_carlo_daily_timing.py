"""Offline MC 2.8.1 chronology guard. Call for each origin input, including FX.

Calendar eligibility, freshness, completeness and proof of durable storage
are separate gates. This function neither fetches nor archives data.
"""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

TAIPEI_TZ = ZoneInfo("Asia/Taipei")
CUTOFF_LOCAL_TIME = time(7, 30)
START_LOCAL_TIME = time(8, 0)
DAILY_HORIZON = timedelta(days=1)


def _instant(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("timezone-aware timestamp required")
    utc = value.astimezone(timezone.utc)
    if utc.astimezone(value.tzinfo).replace(tzinfo=None) != value.replace(tzinfo=None):
        raise ValueError("nonexistent local time")
    return utc


def taipei_window(origin_date):
    """Return the fixed Asia/Taipei daily cutoff, start and end instants."""
    if not isinstance(origin_date, date) or isinstance(origin_date, datetime):
        raise ValueError("origin_date must be a calendar date")
    cutoff = datetime.combine(origin_date, CUTOFF_LOCAL_TIME, tzinfo=TAIPEI_TZ)
    start = datetime.combine(origin_date, START_LOCAL_TIME, tzinfo=TAIPEI_TZ)
    end = datetime.combine(origin_date + DAILY_HORIZON, START_LOCAL_TIME, tzinfo=TAIPEI_TZ)
    return {"cutoff": cutoff, "start": start, "end": end}


def validate_timing(*, observed, acquired, recorded, cutoff, decision, archived, start, end):
    """Raise ValueError on unavailable input, late forecast or non-daily horizon."""
    observed, acquired, recorded, cutoff, decision, archived, start, end = map(
        _instant, (observed, acquired, recorded, cutoff, decision, archived, start, end)
    )
    if not observed <= acquired <= recorded <= cutoff:
        raise ValueError("input chronology or availability violation")
    if not cutoff <= decision <= archived < start:
        raise ValueError("forecast outside decision window")
    if end - start != DAILY_HORIZON:
        raise ValueError("expected a 24-hour target")


def validate_taipei_window(origin_date, *, observed, acquired, recorded, cutoff, decision, archived, start, end):
    """Enforce chronology against the fixed Asia/Taipei 07:30/08:00/next-08:00 window."""
    validate_timing(
        observed=observed,
        acquired=acquired,
        recorded=recorded,
        cutoff=cutoff,
        decision=decision,
        archived=archived,
        start=start,
        end=end,
    )
    expected = taipei_window(origin_date)
    if _instant(cutoff) != _instant(expected["cutoff"]):
        raise ValueError("cutoff must equal 07:30 Asia/Taipei")
    if _instant(start) != _instant(expected["start"]):
        raise ValueError("start must equal 08:00 Asia/Taipei")
    if _instant(end) != _instant(expected["end"]):
        raise ValueError("end must equal next 08:00 Asia/Taipei")


def validate_scoring_boundary(
    *,
    forecast_archived,
    forecast_input_snapshot_ids,
    start,
    end,
    start_snapshot_id,
    start_observed,
    start_acquired,
    start_recorded,
    end_snapshot_id,
    end_observed,
    end_acquired,
    end_recorded,
    outcome_recorded,
):
    """Require independent, complete boundary marks that never entered the forecast."""
    forecast_archived_utc = _instant(forecast_archived)
    start_utc = _instant(start)
    end_utc = _instant(end)
    if not forecast_archived_utc < start_utc:
        raise ValueError("forecast must be archived before target start")
    if end_utc - start_utc != DAILY_HORIZON:
        raise ValueError("expected a 24-hour scoring horizon")
    if not isinstance(start_snapshot_id, str) or not start_snapshot_id.strip():
        raise ValueError("missing start boundary snapshot identity")
    if not isinstance(end_snapshot_id, str) or not end_snapshot_id.strip():
        raise ValueError("missing end boundary snapshot identity")
    start_id = start_snapshot_id.strip()
    end_id = end_snapshot_id.strip()
    if start_id == end_id:
        raise ValueError("start and end boundary marks must be distinct snapshots")
    prior_ids = frozenset(
        s.strip() for s in (forecast_input_snapshot_ids or ()) if isinstance(s, str)
    )
    if start_id in prior_ids or end_id in prior_ids:
        raise ValueError("scoring boundary mark may not enter earlier forecast")

    start_obs_utc = _instant(start_observed)
    start_acq_utc = _instant(start_acquired)
    start_rec_utc = _instant(start_recorded)
    if not start_obs_utc <= start_acq_utc <= start_rec_utc:
        raise ValueError("start boundary chronology violation")
    if not start_obs_utc <= start_utc:
        raise ValueError("start boundary mark observed after target start")
    if not start_rec_utc > forecast_archived_utc:
        raise ValueError("start boundary mark recorded before forecast archive")

    end_obs_utc = _instant(end_observed)
    end_acq_utc = _instant(end_acquired)
    end_rec_utc = _instant(end_recorded)
    if not end_obs_utc <= end_acq_utc <= end_rec_utc:
        raise ValueError("end boundary chronology violation")
    if not end_obs_utc <= end_utc:
        raise ValueError("end boundary mark observed after target end")
    if not end_rec_utc > forecast_archived_utc:
        raise ValueError("end boundary mark recorded before forecast archive")

    outcome_rec_utc = _instant(outcome_recorded)
    if not outcome_rec_utc >= max(end_utc, start_rec_utc, end_rec_utc):
        raise ValueError("outcome must be recorded after target end and boundary marks")
