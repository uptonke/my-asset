import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from monte_carlo_daily_timing import validate_timing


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
