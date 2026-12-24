import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from monte_carlo_daily_timing import (
    taipei_window,
    validate_scoring_boundary,
    validate_taipei_window,
    validate_timing,
)


class DailyTimingTests(unittest.TestCase):
    def setUp(self):
        self.times = dict(
            observed="2026-03-09T16:00:00-04:00",
            acquired="2026-03-10T04:01:00+08:00",
            recorded="2026-03-10T04:02:00+08:00",
            cutoff="2026-03-10T07:30:00+08:00",
            decision="2026-03-10T07:40:00+08:00",
            archived="2026-03-10T07:59:59+08:00",
            start="2026-03-10T08:00:00+08:00",
            end="2026-03-11T08:00:00+08:00",
        )
        self.times = {k: datetime.fromisoformat(v) for k, v in self.times.items()}

    def test_cross_midnight_and_inclusive_cutoff(self):
        validate_timing(**self.times)
        validate_timing(**dict(self.times, recorded=self.times["cutoff"]))

    def test_every_inversion_and_missing_or_naive_time(self):
        for key, value in self.times.items():
            for invalid in (None, value.replace(tzinfo=None)):
                with self.subTest(key=key, invalid=invalid), self.assertRaises(ValueError):
                    validate_timing(**dict(self.times, **{key: invalid}))
        for left, right in zip(self.times, list(self.times)[1:]):
            with self.subTest(left=left), self.assertRaises(ValueError):
                validate_timing(**dict(self.times, **{left: self.times[right] + timedelta(seconds=1)}))

    def test_archive_at_start_and_wrong_horizon(self):
        for key in ("archived", "end"):
            with self.assertRaises(ValueError):
                validate_timing(**dict(self.times, **{key: self.times["start"]}))
        with self.assertRaises(ValueError):
            validate_timing(**dict(self.times, end=self.times["end"] + timedelta(seconds=1)))

    def test_nonexistent_spring_time(self):
        gap = datetime(2026, 3, 8, 2, 30, tzinfo=ZoneInfo("America/New_York"))
        with self.assertRaises(ValueError):
            validate_timing(**dict(self.times, observed=gap))

    def test_fall_back_order_uses_instants(self):
        ny = ZoneInfo("America/New_York")
        first = datetime(2025, 11, 2, 1, 50, tzinfo=ny, fold=0)
        second = datetime(2025, 11, 2, 1, 10, tzinfo=ny, fold=1)
        validate_timing(**dict(self.times, observed=first, acquired=second))
        with self.assertRaises(ValueError):
            validate_timing(**dict(self.times, observed=second, acquired=first))

    def test_taipei_window_and_strict_clock_enforcement(self):
        origin = datetime(2026, 3, 10).date()
        win = taipei_window(origin)
        self.assertEqual(win["cutoff"], datetime.fromisoformat("2026-03-10T07:30:00+08:00"))
        self.assertEqual(win["start"], datetime.fromisoformat("2026-03-10T08:00:00+08:00"))
        self.assertEqual(win["end"], datetime.fromisoformat("2026-03-11T08:00:00+08:00"))
        # Equivalent UTC instants pass.
        utc_times = {k: v.astimezone(ZoneInfo("UTC")) for k, v in self.times.items()}
        validate_taipei_window(origin, **utc_times)
        # Shifted cutoff / start / end fail even when internally chronological.
        for key in ("cutoff", "start", "end"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_taipei_window(
                    origin, **dict(self.times, **{key: self.times[key] + timedelta(seconds=1)})
                )
        # Late archive at 08:00:00 fails (must archive strictly before start).
        with self.assertRaises(ValueError):
            validate_taipei_window(
                origin, **dict(self.times, archived=self.times["start"])
            )

    def test_scoring_boundary_independence_and_completeness(self):
        base = dict(
            forecast_archived=datetime.fromisoformat("2026-03-10T07:55:00+08:00"),
            forecast_input_snapshot_ids=("in-1", "fx-in-1"),
            start=datetime.fromisoformat("2026-03-10T08:00:00+08:00"),
            end=datetime.fromisoformat("2026-03-11T08:00:00+08:00"),
            start_snapshot_id="score-start-1",
            start_observed=datetime.fromisoformat("2026-03-10T07:59:00+08:00"),
            start_acquired=datetime.fromisoformat("2026-03-10T08:00:05+08:00"),
            start_recorded=datetime.fromisoformat("2026-03-10T08:00:06+08:00"),
            end_snapshot_id="score-end-1",
            end_observed=datetime.fromisoformat("2026-03-11T07:59:30+08:00"),
            end_acquired=datetime.fromisoformat("2026-03-11T08:00:04+08:00"),
            end_recorded=datetime.fromisoformat("2026-03-11T08:00:05+08:00"),
            outcome_recorded=datetime.fromisoformat("2026-03-11T08:01:00+08:00"),
        )
        validate_scoring_boundary(**base)
        # Missing boundary evidence blocks scoring.
        for key in (
            "start_snapshot_id",
            "start_observed",
            "start_acquired",
            "start_recorded",
            "end_snapshot_id",
            "end_observed",
            "end_acquired",
            "end_recorded",
            "outcome_recorded",
        ):
            with self.subTest(missing=key), self.assertRaises(ValueError):
                validate_scoring_boundary(**dict(base, **{key: None}))
        # Boundary mark reused from earlier forecast input is rejected.
        for snap_key in ("start_snapshot_id", "end_snapshot_id"):
            with self.subTest(reused=snap_key), self.assertRaises(ValueError):
                validate_scoring_boundary(**dict(base, **{snap_key: "in-1"}))
        # Boundary mark recorded at/before forecast archive is rejected.
        with self.assertRaises(ValueError):
            validate_scoring_boundary(
                **dict(
                    base,
                    start_observed=datetime.fromisoformat("2026-03-10T07:50:00+08:00"),
                    start_acquired=datetime.fromisoformat("2026-03-10T07:52:00+08:00"),
                    start_recorded=base["forecast_archived"],
                )
            )
        # Observation after boundary instant is rejected.
        with self.assertRaises(ValueError):
            validate_scoring_boundary(
                **dict(
                    base,
                    start_observed=base["start"] + timedelta(seconds=1),
                    start_acquired=base["start"] + timedelta(seconds=2),
                    start_recorded=base["start"] + timedelta(seconds=3),
                )
            )
        with self.assertRaises(ValueError):
            validate_scoring_boundary(
                **dict(
                    base,
                    end_observed=base["end"] + timedelta(seconds=1),
                    end_acquired=base["end"] + timedelta(seconds=2),
                    end_recorded=base["end"] + timedelta(seconds=3),
                    outcome_recorded=base["end"] + timedelta(seconds=10),
                )
            )
        # Outcome recorded before end or before boundary marks is rejected.
        with self.assertRaises(ValueError):
            validate_scoring_boundary(
                **dict(base, outcome_recorded=base["end"] - timedelta(seconds=1))
            )
        with self.assertRaises(ValueError):
            validate_scoring_boundary(
                **dict(base, outcome_recorded=base["end_recorded"] - timedelta(seconds=1))
            )
        # Non-24-hour scoring horizon is rejected.
        with self.assertRaises(ValueError):
            validate_scoring_boundary(
                **dict(base, end=base["end"] + timedelta(hours=1))
            )
        # Identical start and end snapshots and padded prior IDs are rejected.
        with self.assertRaises(ValueError):
            validate_scoring_boundary(
                **dict(base, end_snapshot_id=base["start_snapshot_id"])
            )
        with self.assertRaises(ValueError):
            validate_scoring_boundary(
                **dict(base, start_snapshot_id=" in-1 ")
            )
