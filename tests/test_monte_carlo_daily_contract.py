import sys
import unittest
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from monte_carlo_daily_contract import (
    ADJUSTED_TOTAL_RETURN_PROXY,
    CRYPTO_CALENDAR,
    FX_SPOT_CLOSE_PROXY,
    LOOKBACK_CALENDAR_DAYS,
    MIN_COMPLETE_DAYS,
    ExchangeCalendar,
    ExposureSnapshot,
    Holding,
    MarketMark,
    audit_training_coverage,
    compute_portfolio_loss,
    compute_twd_return,
    project_origin_inputs,
    validate_exposure,
    validate_origin_marks,
)
from monte_carlo_daily_timing import taipei_window

UTC = timezone.utc


def _xtai_cal(holidays=(), closure_overrides=()):
    return ExchangeCalendar(
        calendar_id="XTAI",
        calendar_version="synthetic-xtai-v1",
        tz_name="Asia/Taipei",
        regular_close=time(13, 30),
        holidays=frozenset(holidays),
        closure_overrides=frozenset(closure_overrides),
    )


def _xnys_cal(holidays=(), early_closes=None):
    return ExchangeCalendar(
        calendar_id="XNYS",
        calendar_version="synthetic-xnys-v1",
        tz_name="America/New_York",
        regular_close=time(16, 0),
        holidays=frozenset(holidays),
        early_closes=dict(early_closes or {}),
    )


def _fx_cal():
    return ExchangeCalendar(
        calendar_id="FX_TWD",
        calendar_version="synthetic-fx-v1",
        tz_name="Asia/Taipei",
        regular_close=time(23, 0),
    )


def _crypto_cal():
    return ExchangeCalendar(
        calendar_id=CRYPTO_CALENDAR,
        calendar_version="synthetic-crypto-v1",
        tz_name="UTC",
        is_24x7=True,
    )


def _make_mark(
    instrument,
    cal,
    session_date,
    price,
    *,
    currency="TWD",
    vendor="synthetic-vendor",
    adjustment_basis=ADJUSTED_TOTAL_RETURN_PROXY,
    snapshot_id=None,
    observed=None,
    acquired=None,
    recorded=None,
    is_carried_forward=False,
    is_revision=False,
    prior_session=None,
    revision_recorded=None,
):
    if observed is None:
        observed = cal.session_close_utc(session_date)
    if acquired is None:
        acquired = observed + timedelta(minutes=5)
    if recorded is None:
        recorded = acquired + timedelta(minutes=1)
    if snapshot_id is None:
        snapshot_id = f"{instrument}@{session_date.isoformat()}"
    return MarketMark(
        instrument=instrument,
        vendor=vendor,
        currency=currency,
        adjustment_basis=adjustment_basis,
        snapshot_id=snapshot_id,
        exchange_zone=cal.tz_name,
        calendar_id=cal.calendar_id,
        calendar_version=cal.calendar_version,
        local_session=session_date,
        price=price,
        observed=observed,
        acquired=acquired,
        recorded=recorded,
        is_carried_forward=is_carried_forward,
        is_revision=is_revision,
        prior_session=prior_session,
        revision_recorded=revision_recorded,
    )


class DailyCalendarTests(unittest.TestCase):
    def test_expected_sessions_cover_dst_early_close_holiday_closure_and_crypto(self):
        # XNYS after US spring forward (2026-03-08): 2026-03-09 close is 16:00-04:00 (20:00Z).
        xnys = _xnys_cal(
            holidays=(date(2026, 11, 26),),  # Thanksgiving
            early_closes={date(2026, 11, 27): time(13, 0)},  # Black Friday
        )
        win_spring = taipei_window(date(2026, 3, 10))
        latest_ny = xnys.expected_latest_completed_session(win_spring["cutoff"])
        self.assertEqual(latest_ny.session_date, date(2026, 3, 9))
        self.assertEqual(latest_ny.close_utc, datetime(2026, 3, 9, 20, 0, tzinfo=UTC))
        self.assertFalse(latest_ny.is_early_close)

        # XNYS after US fall back (2026-11-01): 2026-11-02 close is 16:00-05:00 (21:00Z).
        win_fall = taipei_window(date(2026, 11, 3))
        latest_ny_fall = xnys.expected_latest_completed_session(win_fall["cutoff"])
        self.assertEqual(latest_ny_fall.session_date, date(2026, 11, 2))
        self.assertEqual(latest_ny_fall.close_utc, datetime(2026, 11, 2, 21, 0, tzinfo=UTC))

        # Early close on Black Friday (13:00-05:00 = 18:00Z)
        self.assertEqual(xnys.session_status(date(2026, 11, 26)), "HOLIDAY")
        self.assertEqual(xnys.session_status(date(2026, 11, 27)), "EARLY_CLOSE")
        win_bf = taipei_window(date(2026, 11, 28))
        latest_bf = xnys.expected_latest_completed_session(win_bf["cutoff"])
        self.assertEqual(latest_bf.session_date, date(2026, 11, 27))
        self.assertTrue(latest_bf.is_early_close)
        self.assertEqual(latest_bf.close_utc, datetime(2026, 11, 27, 18, 0, tzinfo=UTC))

        # XTAI unscheduled typhoon closure override (2026-10-23 Fri) -> latest open is 2026-10-22 Thu.
        xtai = _xtai_cal(closure_overrides=(date(2026, 10, 23),))
        self.assertEqual(xtai.session_status(date(2026, 10, 23)), "CLOSURE_OVERRIDE")
        win_typhoon = taipei_window(date(2026, 10, 24))
        latest_tw = xtai.expected_latest_completed_session(win_typhoon["cutoff"])
        self.assertEqual(latest_tw.session_date, date(2026, 10, 22))

        # Crypto 24x7 requires Saturday and Sunday sessions.
        crypto = _crypto_cal()
        self.assertEqual(crypto.session_status(date(2026, 3, 7)), "OPEN")  # Saturday
        self.assertEqual(crypto.session_status(date(2026, 3, 8)), "OPEN")  # Sunday
        # Taipei 2026-03-09 07:30+08:00 == 2026-03-08 23:30Z -> latest completed UTC day is 2026-03-07.
        win_mon = taipei_window(date(2026, 3, 9))
        latest_crypto = crypto.expected_latest_completed_session(win_mon["cutoff"])
        self.assertEqual(latest_crypto.session_date, date(2026, 3, 7))
        self.assertEqual(latest_crypto.close_utc, datetime(2026, 3, 8, 0, 0, tzinfo=UTC))

    def test_distinguishes_scheduled_closure_from_missing_open_session(self):
        xtai = _xtai_cal(holidays=(date(2026, 2, 16),))
        xnys = _xnys_cal()
        crypto = _crypto_cal()
        calendars = {"TW:0050": xtai, "US:VOO": xnys, "CRYPTO:BTC": crypto}
        origin = date(2026, 2, 17)  # Tue; Mon 2026-02-16 is TW holiday, US open
        win = taipei_window(origin)

        # TW carried-forward mark on holiday is explicitly allowed for closure valuation ONLY.
        tw_carried = _make_mark(
            "TW:0050",
            xtai,
            date(2026, 2, 13),
            100.0,
            currency="TWD",
            is_carried_forward=True,
            prior_session=date(2026, 2, 13),
        )
        # US mark missing for open 2026-02-16; crypto missing for 2026-02-15 (Sun)
        report = validate_origin_marks(
            origin,
            marks=(tw_carried,),
            calendars=calendars,
            decision=win["cutoff"] + timedelta(minutes=10),
            archived=win["start"] - timedelta(minutes=1),
            allow_closure_carry=True,
        )
        self.assertFalse(report["ready_for_forecast"])
        self.assertEqual(report["statuses"]["TW:0050"], "SCHEDULED_CLOSURE_CARRIED")
        self.assertEqual(report["statuses"]["US:VOO"], "MISSING_OPEN_SESSION")
        self.assertEqual(report["statuses"]["CRYPTO:BTC"], "MISSING_OPEN_SESSION")
        self.assertFalse(report["training_eligible"]["TW:0050"])

        # Same TW carried-forward flag on an open day must be rejected.
        xtai_open = _xtai_cal()
        tw_bad_carry = _make_mark(
            "TW:0050",
            xtai_open,
            date(2026, 2, 16),
            100.0,
            currency="TWD",
            is_carried_forward=True,
            prior_session=date(2026, 2, 13),
        )
        report_bad = validate_origin_marks(
            origin,
            marks=(tw_bad_carry,),
            calendars={"TW:0050": xtai_open},
            decision=win["cutoff"] + timedelta(minutes=10),
            archived=win["start"] - timedelta(minutes=1),
            allow_closure_carry=True,
        )
        self.assertFalse(report_bad["ready_for_forecast"])
        self.assertEqual(report_bad["statuses"]["TW:0050"], "INVALID_CARRY_ON_OPEN_SESSION")


class OriginIntakeAndPerturbationTests(unittest.TestCase):
    def setUp(self):
        self.xtai = _xtai_cal()
        self.xnys = _xnys_cal()
        self.fx = _fx_cal()
        self.origin = date(2026, 3, 10)  # Tue
        self.win = taipei_window(self.origin)
        self.decision = self.win["cutoff"] + timedelta(minutes=10)
        self.archived = self.win["start"] - timedelta(seconds=1)
        self.calendars = {"TW:0050": self.xtai, "US:VOO": self.xnys, "FX:USDTWD": self.fx}
        self.valid_marks = (
            _make_mark("TW:0050", self.xtai, date(2026, 3, 9), 180.0, currency="TWD"),
            _make_mark("US:VOO", self.xnys, date(2026, 3, 9), 500.0, currency="USD"),
            _make_mark(
                "FX:USDTWD",
                self.fx,
                date(2026, 3, 9),
                32.0,
                currency="TWD",
                adjustment_basis=FX_SPOT_CLOSE_PROXY,
            ),
        )

    def test_valid_origin_marks_pass(self):
        report = validate_origin_marks(
            self.origin,
            marks=self.valid_marks,
            calendars=self.calendars,
            decision=self.decision,
            archived=self.archived,
        )
        self.assertTrue(report["ready_for_forecast"])
        self.assertTrue(all(report["training_eligible"].values()))

    def test_rejects_duplicate_stale_future_revision_metadata_and_bad_prices(self):
        # Duplicate
        dup = self.valid_marks + (self.valid_marks[0],)
        with self.assertRaises(ValueError):
            validate_origin_marks(
                self.origin,
                marks=dup,
                calendars=self.calendars,
                decision=self.decision,
                archived=self.archived,
            )

        # Stale (Friday instead of Monday)
        stale = (
            _make_mark("TW:0050", self.xtai, date(2026, 3, 6), 180.0, currency="TWD"),
            self.valid_marks[1],
            self.valid_marks[2],
        )
        rep = validate_origin_marks(
            self.origin,
            marks=stale,
            calendars=self.calendars,
            decision=self.decision,
            archived=self.archived,
        )
        self.assertFalse(rep["ready_for_forecast"])
        self.assertEqual(rep["statuses"]["TW:0050"], "STALE_INPUT")

        # Revised after cutoff
        revised = (
            _make_mark(
                "TW:0050",
                self.xtai,
                date(2026, 3, 9),
                181.0,
                currency="TWD",
                is_revision=True,
                revision_recorded=self.win["cutoff"] + timedelta(seconds=1),
            ),
            self.valid_marks[1],
            self.valid_marks[2],
        )
        rep_rev = validate_origin_marks(
            self.origin,
            marks=revised,
            calendars=self.calendars,
            decision=self.decision,
            archived=self.archived,
        )
        self.assertFalse(rep_rev["ready_for_forecast"])
        self.assertEqual(rep_rev["statuses"]["TW:0050"], "LATE_REVISION")

        # Late recorded after cutoff
        late = (
            _make_mark(
                "TW:0050",
                self.xtai,
                date(2026, 3, 9),
                180.0,
                currency="TWD",
                recorded=self.win["cutoff"] + timedelta(seconds=1),
            ),
            self.valid_marks[1],
            self.valid_marks[2],
        )
        rep_late = validate_origin_marks(
            self.origin,
            marks=late,
            calendars=self.calendars,
            decision=self.decision,
            archived=self.archived,
        )
        self.assertFalse(rep_late["ready_for_forecast"])
        self.assertEqual(rep_late["statuses"]["TW:0050"], "INVALID_TIMING")

        # Metadata mismatch (wrong calendar_version)
        bad_meta = (
            MarketMark(
                **{**self.valid_marks[0].__dict__, "calendar_version": "other-v99"}
            ),
            self.valid_marks[1],
            self.valid_marks[2],
        )
        rep_meta = validate_origin_marks(
            self.origin,
            marks=bad_meta,
            calendars=self.calendars,
            decision=self.decision,
            archived=self.archived,
        )
        self.assertFalse(rep_meta["ready_for_forecast"])
        self.assertEqual(rep_meta["statuses"]["TW:0050"], "METADATA_MISMATCH")

        # Non-positive / non-finite / bool prices rejected
        for bad_price in (0.0, -5.0, float("nan"), float("inf"), float("-inf"), True):
            with self.subTest(bad_price=bad_price):
                bad = (
                    MarketMark(**{**self.valid_marks[0].__dict__, "price": bad_price}),
                    self.valid_marks[1],
                    self.valid_marks[2],
                )
                rep_p = validate_origin_marks(
                    self.origin,
                    marks=bad,
                    calendars=self.calendars,
                    decision=self.decision,
                    archived=self.archived,
                )
                self.assertFalse(rep_p["ready_for_forecast"])
                self.assertEqual(rep_p["statuses"]["TW:0050"], "INVALID_PRICE")

    def test_future_perturbation_invariance(self):
        base_proj = project_origin_inputs(
            self.origin,
            marks=self.valid_marks,
            calendars=self.calendars,
        )
        # Add post-cutoff revisions and future-day marks; perturb their prices wildly.
        perturbed = self.valid_marks + (
            _make_mark(
                "TW:0050",
                self.xtai,
                date(2026, 3, 9),
                99999.0,
                currency="TWD",
                snapshot_id="TW:0050@rev-after-cutoff",
                recorded=self.win["cutoff"] + timedelta(seconds=1),
                is_revision=True,
                revision_recorded=self.win["cutoff"] + timedelta(seconds=1),
            ),
            _make_mark(
                "US:VOO",
                self.xnys,
                date(2026, 3, 10),
                1.0,
                currency="USD",
                snapshot_id="US:VOO@future-session",
            ),
            _make_mark(
                "FX:USDTWD",
                self.fx,
                date(2026, 3, 10),
                99.0,
                currency="TWD",
                adjustment_basis=FX_SPOT_CLOSE_PROXY,
                snapshot_id="FX:USDTWD@future-session",
            ),
        )
        pert_proj = project_origin_inputs(
            self.origin,
            marks=perturbed,
            calendars=self.calendars,
        )
        self.assertEqual(base_proj["input_sha256"], pert_proj["input_sha256"])
        self.assertEqual(base_proj["selected"], pert_proj["selected"])


class ExposureAndReturnIdentityTests(unittest.TestCase):
    def setUp(self):
        self.holdings = (
            Holding(
                instrument="TW:0050",
                currency="TWD",
                weight=0.5,
                vendor="synthetic-tw",
                adjustment_basis=ADJUSTED_TOTAL_RETURN_PROXY,
                snapshot_id="exp-h1",
                calendar_id="XTAI",
                calendar_version="synthetic-xtai-v1",
            ),
            Holding(
                instrument="US:VOO",
                currency="USD",
                weight=0.3,
                vendor="synthetic-us",
                adjustment_basis=ADJUSTED_TOTAL_RETURN_PROXY,
                snapshot_id="exp-h2",
                calendar_id="XNYS",
                calendar_version="synthetic-xnys-v1",
            ),
        )
        self.exposure = ExposureSnapshot(
            origin_date=date(2026, 3, 10),
            snapshot_id="exp-snap-1",
            holdings=self.holdings,
            cash_twd_weight=0.2,
            exposure_basis="VALID_AUTOMATED_CAPTURE",
        )

    def test_independent_twd_return_fx_direction_cash_zero_and_loss_sign(self):
        validate_exposure(self.exposure)
        # Hand calculation:
        # TW:0050 (TWD, F=1): P0=200 -> P1=204 => r_tw = 204/200 - 1 = +0.02
        # US:VOO (USD, F=TWD/USD): P0=100, F0=30.0 -> P1=105, F1=32.0
        #   => (105*32)/(100*30) - 1 = 3360/3000 - 1 = +0.12
        #   (if FX were inverted: (105/32)/(100/30) - 1 = -0.015625 != +0.12)
        # Cash (weight 0.2): return = 0.0
        # Portfolio return = 0.5*0.02 + 0.3*0.12 + 0.2*0.0 = 0.01 + 0.036 = +0.046
        # Hypothetical fixed-exposure fractional loss = -0.046
        r_tw = compute_twd_return(p0=200.0, p1=204.0, f0=1.0, f1=1.0, currency="TWD")
        r_us = compute_twd_return(p0=100.0, p1=105.0, f0=30.0, f1=32.0, currency="USD")
        self.assertAlmostEqual(r_tw, 0.02, places=12)
        self.assertAlmostEqual(r_us, 0.12, places=12)

        res = compute_portfolio_loss(
            self.exposure,
            asset_returns={"TW:0050": r_tw, "US:VOO": r_us},
        )
        self.assertAlmostEqual(res["portfolio_return"], 0.046, places=12)
        self.assertAlmostEqual(res["fractional_loss"], -0.046, places=12)
        self.assertAlmostEqual(res["cash_contribution"], 0.0, places=12)
        self.assertEqual(res["metric_scope"], "HYPOTHETICAL_FIXED_EXPOSURE_RESEARCH_ONLY")
        self.assertTrue(res["research_only"])
        self.assertFalse(res["nav_effect"])
        self.assertFalse(res["ledger_effect"])
        self.assertFalse(res["trade_signal_enabled"])
        self.assertFalse(res["execution_permission"])

        # Loss sign flips when portfolio drops: r_tw=-0.10, r_us=-0.05 -> r_p=-0.065 -> loss=+0.065
        res_down = compute_portfolio_loss(
            self.exposure,
            asset_returns={"TW:0050": -0.10, "US:VOO": -0.05},
        )
        self.assertAlmostEqual(res_down["fractional_loss"], 0.065, places=12)

    def test_rejects_bad_twd_fx_missing_exposure_weights_and_corporate_action_mismatch(self):
        # TWD asset must have F=1.0
        with self.assertRaises(ValueError):
            compute_twd_return(p0=100.0, p1=101.0, f0=32.0, f1=32.0, currency="TWD")
        # Non-positive / non-finite prices or FX
        for kwargs in (
            dict(p0=0.0, p1=10.0, f0=30.0, f1=30.0, currency="USD"),
            dict(p0=10.0, p1=-1.0, f0=30.0, f1=30.0, currency="USD"),
            dict(p0=10.0, p1=11.0, f0=0.0, f1=30.0, currency="USD"),
            dict(p0=10.0, p1=11.0, f0=30.0, f1=float("nan"), currency="USD"),
            dict(p0=True, p1=11.0, f0=30.0, f1=30.0, currency="USD"),
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                compute_twd_return(**kwargs)

        # Corporate action / basis mismatch
        with self.assertRaises(ValueError):
            compute_twd_return(
                p0=100.0,
                p1=105.0,
                f0=30.0,
                f1=30.0,
                currency="USD",
                basis0=ADJUSTED_TOTAL_RETURN_PROXY,
                basis1="UNADJUSTED_CLOSE",
            )

        # Missing exposure blocks origin
        with self.assertRaises(ValueError):
            validate_exposure(None)
        with self.assertRaises(ValueError):
            validate_exposure(
                ExposureSnapshot(
                    origin_date=date(2026, 3, 10),
                    snapshot_id="exp-bad",
                    holdings=self.holdings,
                    cash_twd_weight=0.2,
                    exposure_basis="MANUAL_GUESS",
                )
            )
        # Weights not summing to 1
        with self.assertRaises(ValueError):
            validate_exposure(
                ExposureSnapshot(
                    origin_date=date(2026, 3, 10),
                    snapshot_id="exp-bad-w",
                    holdings=self.holdings,
                    cash_twd_weight=0.1,
                    exposure_basis="VALID_AUTOMATED_CAPTURE",
                )
            )
        # Missing asset return blocks loss computation (missing is not zero!)
        with self.assertRaises(ValueError):
            compute_portfolio_loss(self.exposure, asset_returns={"TW:0050": 0.01})
        # Missing source identity blocks exposure
        bad_holding = Holding(**{**self.holdings[0].__dict__, "vendor": ""})
        with self.assertRaises(ValueError):
            validate_exposure(
                ExposureSnapshot(
                    origin_date=date(2026, 3, 10),
                    snapshot_id="exp-bad-id",
                    holdings=(bad_holding, self.holdings[1]),
                    cash_twd_weight=0.2,
                    exposure_basis="VALID_AUTOMATED_CAPTURE",
                )
            )


class TrainingCoverageAuditTests(unittest.TestCase):
    def _build_crypto_marks(self, origin, days, cal, missing_days=(), carried_days=()):
        marks = []
        start = origin - timedelta(days=days - 1)
        for offset in range(days):
            d = start + timedelta(days=offset)
            if d in missing_days:
                continue
            marks.append(
                _make_mark(
                    "CRYPTO:BTC",
                    cal,
                    d,
                    100000.0 + offset,
                    currency="TWD",
                    is_carried_forward=(d in carried_days),
                    prior_session=(d - timedelta(days=1)) if d in carried_days else None,
                )
            )
        return marks

    def test_crypto_730_days_meets_500_threshold_and_never_bridges_gaps(self):
        origin = date(2026, 12, 20)
        cal = _crypto_cal()
        marks = self._build_crypto_marks(origin, LOOKBACK_CALENDAR_DAYS, cal)
        audit = audit_training_coverage(
            origin,
            instruments=("CRYPTO:BTC",),
            calendars={"CRYPTO:BTC": cal},
            marks=marks,
        )
        # 730 calendar days yield 729 consecutive one-day returns (first day has no prior in window).
        self.assertEqual(audit["lookback_calendar_days"], 730)
        self.assertEqual(audit["min_complete_days"], 500)
        self.assertEqual(len(audit["daily_ledger"]), 730)
        self.assertEqual(audit["complete_days"], 729)
        self.assertTrue(audit["training_eligible"])
        self.assertEqual(audit["status"], "FEASIBLE")
        self.assertFalse(audit["threshold_relaxed"])
        self.assertFalse(audit["gap_bridging_allowed"])

        # Drop 1 day in the middle + mark 1 day as carried-forward:
        # missing day excludes BOTH d and d+1 (no bridging!), carried day excludes d and d+1.
        missing_d = origin - timedelta(days=10)
        carried_d = origin - timedelta(days=20)
        marks_gap = self._build_crypto_marks(
            origin,
            LOOKBACK_CALENDAR_DAYS,
            cal,
            missing_days=(missing_d,),
            carried_days=(carried_d,),
        )
        audit_gap = audit_training_coverage(
            origin,
            instruments=("CRYPTO:BTC",),
            calendars={"CRYPTO:BTC": cal},
            marks=marks_gap,
        )
        self.assertEqual(audit_gap["complete_days"], 725)  # 729 - 2 - 2
        ledger_by_date = {row["date"]: row for row in audit_gap["daily_ledger"]}
        self.assertFalse(ledger_by_date[missing_d.isoformat()]["complete"])
        self.assertFalse(ledger_by_date[(missing_d + timedelta(days=1)).isoformat()]["complete"])
        self.assertIn(
            "NO_BRIDGE_PRIOR_DAY_EXCLUDED",
            ledger_by_date[(missing_d + timedelta(days=1)).isoformat()]["excluded_reasons"],
        )
        self.assertFalse(ledger_by_date[carried_d.isoformat()]["complete"])
        self.assertFalse(ledger_by_date[(carried_d + timedelta(days=1)).isoformat()]["complete"])

    def test_equity_730_calendar_days_reports_infeasible_without_bridging_weekends(self):
        origin = date(2026, 12, 20)
        xtai = _xtai_cal()
        marks = []
        start = origin - timedelta(days=LOOKBACK_CALENDAR_DAYS - 1)
        for offset in range(LOOKBACK_CALENDAR_DAYS):
            d = start + timedelta(days=offset)
            if d.weekday() < 5:
                marks.append(_make_mark("TW:0050", xtai, d, 150.0 + offset * 0.1, currency="TWD"))
        audit = audit_training_coverage(
            origin,
            instruments=("TW:0050",),
            calendars={"TW:0050": xtai},
            marks=marks,
        )
        # Strict non-bridged calendar-day pairs Mon->Tue, Tue->Wed, Wed->Thu, Thu->Fri < 500!
        self.assertLess(audit["complete_days"], MIN_COMPLETE_DAYS)
        self.assertFalse(audit["training_eligible"])
        self.assertEqual(audit["status"], "BLOCKED_INSUFFICIENT_COVERAGE")
        self.assertFalse(audit["threshold_relaxed"])
        self.assertFalse(audit["gap_bridging_allowed"])
        self.assertGreater(audit["exclusion_counts_by_reason"].get("SCHEDULED_CLOSURE", 0), 0)

    def test_exact_500_vs_499_boundary_never_relaxes_threshold(self):
        origin = date(2026, 12, 20)
        cal = _crypto_cal()
        start = origin - timedelta(days=LOOKBACK_CALENDAR_DAYS - 1)
        # Leave exactly 501 consecutive days (first 501 days) -> 500 one-day rows -> FEASIBLE.
        marks_500 = [
            _make_mark("CRYPTO:BTC", cal, start + timedelta(days=i), 100000.0 + i, currency="TWD")
            for i in range(501)
        ]
        audit_500 = audit_training_coverage(
            origin,
            instruments=("CRYPTO:BTC",),
            calendars={"CRYPTO:BTC": cal},
            marks=marks_500,
        )
        self.assertEqual(audit_500["complete_days"], 500)
        self.assertTrue(audit_500["training_eligible"])
        self.assertEqual(audit_500["status"], "FEASIBLE")

        # Drop 1 day -> 499 rows -> BLOCKED.
        audit_499 = audit_training_coverage(
            origin,
            instruments=("CRYPTO:BTC",),
            calendars={"CRYPTO:BTC": cal},
            marks=marks_500[:-1],
        )
        self.assertEqual(audit_499["complete_days"], 499)
        self.assertFalse(audit_499["training_eligible"])
        self.assertEqual(audit_499["status"], "BLOCKED_INSUFFICIENT_COVERAGE")

    def test_shared_row_requires_every_holding_and_fx_pair(self):
        origin = date(2026, 12, 20)
        cal = _crypto_cal()
        fx_cal = _crypto_cal()
        start = origin - timedelta(days=LOOKBACK_CALENDAR_DAYS - 1)
        marks = []
        fx_missing = origin - timedelta(days=5)
        for i in range(LOOKBACK_CALENDAR_DAYS):
            d = start + timedelta(days=i)
            marks.append(_make_mark("CRYPTO:BTC", cal, d, 3000.0 + i, currency="USD"))
            if d != fx_missing:
                marks.append(
                    _make_mark(
                        "FX:USDTWD",
                        fx_cal,
                        d,
                        32.0,
                        currency="TWD",
                        adjustment_basis=FX_SPOT_CLOSE_PROXY,
                    )
                )
        audit = audit_training_coverage(
            origin,
            instruments=("CRYPTO:BTC", "FX:USDTWD"),
            calendars={"CRYPTO:BTC": cal, "FX:USDTWD": fx_cal},
            marks=marks,
        )
        self.assertEqual(audit["complete_days"], 727)  # 729 - 2
        self.assertGreater(audit["exclusion_counts_by_instrument"]["FX:USDTWD"], 0)

    def test_as_of_cutoff_rejects_post_cutoff_training_marks(self):
        origin = date(2026, 12, 20)
        cal = _crypto_cal()
        # With Taipei cutoff on 2026-12-20 07:30+08:00 (2026-12-19 23:30Z),
        # the 2026-12-19 and 2026-12-20 UTC bars close AFTER cutoff -> excluded as LATE_REVISION.
        marks = self._build_crypto_marks(origin, LOOKBACK_CALENDAR_DAYS, cal)
        cutoff = taipei_window(origin)["cutoff"]
        audit = audit_training_coverage(
            origin,
            instruments=("CRYPTO:BTC",),
            calendars={"CRYPTO:BTC": cal},
            marks=marks,
            as_of_cutoff=cutoff,
        )
        self.assertEqual(audit["complete_days"], 727)  # 2026-12-19 and 2026-12-20 excluded
        self.assertEqual(audit["exclusion_counts_by_reason"].get("LATE_REVISION", 0), 2)


if __name__ == "__main__":
    unittest.main()
