import importlib.util
import sys
import unittest
from datetime import date, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from monte_carlo_daily_contract import (
    ADJUSTED_TOTAL_RETURN_PROXY,
    CRYPTO_CALENDAR,
    ExchangeCalendar,
    MarketMark,
)
from monte_carlo_daily_coverage import (
    CALENDAR_730_STRICT,
    CALENDAR_1095_STRICT,
    COMMON_OPEN_SESSION_500,
    compare_coverage_policies,
    load_exchange_calendar,
)
from monte_carlo_daily_timing import taipei_window

HAS_XCALS = importlib.util.find_spec("exchange_calendars") is not None


def _xtai_cal(holidays=()):
    return ExchangeCalendar(
        calendar_id="XTAI",
        calendar_version="synthetic-xtai-v1",
        tz_name="Asia/Taipei",
        regular_close=time(13, 30),
        holidays=frozenset(holidays),
    )


def _crypto_cal():
    return ExchangeCalendar(
        calendar_id=CRYPTO_CALENDAR,
        calendar_version="synthetic-crypto-v1",
        tz_name="UTC",
        is_24x7=True,
    )


def _make_mark(instrument, cal, d, price, *, is_carried_forward=False):
    obs = cal.session_close_utc(d) if not is_carried_forward else cal.session_close_utc(d)
    return MarketMark(
        instrument=instrument,
        vendor="synthetic",
        currency="TWD",
        adjustment_basis=ADJUSTED_TOTAL_RETURN_PROXY,
        snapshot_id=f"{instrument}@{d.isoformat()}",
        exchange_zone=cal.tz_name,
        calendar_id=cal.calendar_id,
        calendar_version=cal.calendar_version,
        local_session=d,
        price=price,
        observed=obs,
        acquired=obs + timedelta(minutes=2),
        recorded=obs + timedelta(minutes=3),
        is_carried_forward=is_carried_forward,
    )


class DailyCoveragePolicyTests(unittest.TestCase):
    def _build_equity_history(self, origin, days, cal, missing_days=(), carried_days=()):
        start = origin - timedelta(days=days - 1)
        marks = []
        for i in range(days):
            d = start + timedelta(days=i)
            if not cal.is_open_session(d):
                continue
            if d in missing_days:
                continue
            marks.append(
                _make_mark(
                    "TW:0050",
                    cal,
                    d,
                    150.0 + i * 0.1,
                    is_carried_forward=(d in carried_days),
                )
            )
        return marks

    def test_three_policies_on_1095_day_equity_history(self):
        origin = date(2026, 12, 20)
        cal = _xtai_cal(holidays=(date(2026, 2, 16), date(2025, 1, 29)))
        marks = self._build_equity_history(origin, 1095, cal)
        cmp_res = compare_coverage_policies(
            origin,
            instruments=("TW:0050",),
            calendars={"TW:0050": cal},
            marks=marks,
        )
        p730 = cmp_res["policies"][CALENDAR_730_STRICT]
        p1095 = cmp_res["policies"][CALENDAR_1095_STRICT]
        psess = cmp_res["policies"][COMMON_OPEN_SESSION_500]

        # 730 strict calendar days cannot reach 500 Mon->Tue..Thu->Fri pairs.
        self.assertFalse(p730["training_eligible"])
        self.assertEqual(p730["status"], "BLOCKED_INSUFFICIENT_COVERAGE")
        self.assertFalse(p730["threshold_relaxed"])

        # 1095 strict calendar days (~3y) achieves >= 500 strict 1-calendar-day pairs with zero bridging.
        self.assertTrue(p1095["training_eligible"])
        self.assertEqual(p1095["status"], "FEASIBLE")
        self.assertGreaterEqual(p1095["complete_days"], 500)
        self.assertFalse(p1095["gap_bridging_allowed"])

        # Common open-session policy also achieves >= 500 and explicitly reports span distribution.
        self.assertTrue(psess["training_eligible"])
        self.assertEqual(psess["status"], "FEASIBLE")
        self.assertGreater(psess["complete_days"], p1095["complete_days"])
        spans = psess["calendar_span_counts"]
        self.assertGreater(spans.get("1", 0), 0)
        self.assertGreater(spans.get("3", 0), 0)  # Fri -> Mon weekend span explicitly tagged!
        self.assertIn("variance_scaling_note", psess)
        self.assertFalse(psess["threshold_relaxed"])
        self.assertTrue(cmp_res["research_only"])
        self.assertFalse(cmp_res["execution_permission"])

    def test_common_open_session_never_bridges_missing_open_gap_or_carry(self):
        origin = date(2026, 12, 20)
        cal = _xtai_cal()
        missing_wed = date(2026, 12, 9)  # Wed
        carried_wed = date(2026, 12, 2)  # Wed
        full_marks = self._build_equity_history(origin, 1095, cal)
        gap_marks = self._build_equity_history(
            origin,
            1095,
            cal,
            missing_days=(missing_wed,),
            carried_days=(carried_wed,),
        )
        full_res = compare_coverage_policies(
            origin, instruments=("TW:0050",), calendars={"TW:0050": cal}, marks=full_marks
        )["policies"][COMMON_OPEN_SESSION_500]
        gap_res = compare_coverage_policies(
            origin, instruments=("TW:0050",), calendars={"TW:0050": cal}, marks=gap_marks
        )["policies"][COMMON_OPEN_SESSION_500]

        # Each missing or carried open session breaks BOTH incoming and outgoing pairs (no bridging!).
        self.assertEqual(gap_res["complete_days"], full_res["complete_days"] - 4)
        self.assertEqual(gap_res["excluded_gap_breaks"], 2)

    def test_as_of_cutoff_excludes_future_marks_across_policies(self):
        origin = date(2026, 12, 20)
        cal = _crypto_cal()
        start = origin - timedelta(days=1094)
        marks = [_make_mark("CRYPTO:BTC", cal, start + timedelta(days=i), 100.0 + i) for i in range(1095)]
        cutoff = taipei_window(origin)["cutoff"]
        res = compare_coverage_policies(
            origin,
            instruments=("CRYPTO:BTC",),
            calendars={"CRYPTO:BTC": cal},
            marks=marks,
            as_of_cutoff=cutoff,
        )
        # 2026-12-19 and 2026-12-20 UTC bars close after 2026-12-19 23:30Z -> excluded in all policies.
        self.assertEqual(res["policies"][CALENDAR_730_STRICT]["complete_days"], 727)
        self.assertEqual(res["policies"][CALENDAR_1095_STRICT]["complete_days"], 1092)
        self.assertEqual(res["policies"][COMMON_OPEN_SESSION_500]["complete_days"], 1092)

    @unittest.skipUnless(HAS_XCALS, "exchange_calendars not installed in this local environment (verified in CI)")
    def test_load_exchange_calendar_adapter_parity(self):
        xtai = load_exchange_calendar("XTAI", date(2026, 10, 19), date(2026, 10, 30))
        self.assertEqual(xtai.calendar_id, "XTAI")
        self.assertEqual(xtai.tz_name, "Asia/Taipei")
        # Typhoon Champi closure override from scripts/performance_calendar.py
        self.assertEqual(xtai.session_status(date(2026, 10, 23)), "CLOSURE_OVERRIDE")
        self.assertEqual(xtai.session_status(date(2026, 10, 26)), "CLOSURE_OVERRIDE")
        self.assertEqual(xtai.session_status(date(2026, 10, 22)), "OPEN")

        xnys = load_exchange_calendar("XNYS", date(2026, 11, 23), date(2026, 11, 30))
        self.assertEqual(xnys.calendar_id, "XNYS")
        self.assertEqual(xnys.tz_name, "America/New_York")
        self.assertEqual(xnys.session_status(date(2026, 11, 26)), "HOLIDAY")
        self.assertEqual(xnys.session_status(date(2026, 11, 27)), "EARLY_CLOSE")


if __name__ == "__main__":
    unittest.main()
