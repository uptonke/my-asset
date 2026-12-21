"""Offline MC 2.8.1 chronology guard. Call for each origin input, including FX.

Calendar eligibility, freshness, completeness and proof of durable storage
are separate gates. This function neither fetches nor archives data.
"""
from datetime import datetime, timedelta, timezone


def _instant(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("timezone-aware timestamp required")
    utc = value.astimezone(timezone.utc)
    if utc.astimezone(value.tzinfo).replace(tzinfo=None) != value.replace(tzinfo=None):
        raise ValueError("nonexistent local time")
    return utc


def validate_timing(*, observed, acquired, recorded, cutoff, decision, archived, start, end):
    """Raise ValueError on unavailable input, late forecast or non-daily horizon."""
    observed, acquired, recorded, cutoff, decision, archived, start, end = map(
        _instant, (observed, acquired, recorded, cutoff, decision, archived, start, end)
    )
    if not observed <= acquired <= recorded <= cutoff:
        raise ValueError("input chronology or availability violation")
    if not cutoff <= decision <= archived < start:
        raise ValueError("forecast outside decision window")
    if end - start != timedelta(days=1):
        raise ValueError("expected a 24-hour target")
