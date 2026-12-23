import json
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aos import public_monitor as monitor
from aos.public_monitor_reader import inspect_run, VerificationError


class PublicMonitorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_sample(self, name="published", **overrides):
        source, day, response = monitor.sample(name)
        return monitor.record(self.root, source, day, **{"body": response, **overrides})

    def events(self, run):
        return [json.loads(line) for line in (run / "events.jsonl").read_bytes().splitlines()]

    def write_log(self, run, data):
        (run / "events.jsonl").write_bytes(data)
        return sha256(data).hexdigest()

    def test_publication_rebuild_and_fresh_run_ids(self):
        run, pin = self.run_sample()
        another, _ = self.run_sample()
        self.assertNotEqual(run, another)
        self.assertEqual(inspect_run(run, pin)["status"], "COMPLETED")
        start, source, done = self.events(run)
        self.assertEqual(start["mode"], "REPLAY")
        self.assertEqual(source["status"], "PUBLISHED")
        self.assertEqual(done["source_seq"], 2)
        self.assertEqual((run / source["response_ref"]).read_bytes(), monitor.sample("published")[2])
        report = (run / done["report_ref"]).read_text()
        for expected in ("22,832.06", "點", "2025-01-02", start["run_id"], source["response_sha256"]):
            self.assertIn(expected, report)

    def test_calendar_evidence(self):
        run, pin = self.run_sample("closed")
        self.assertEqual(inspect_run(run, pin)["reason_code"], "MARKET_CLOSED")
        self.assertEqual(self.events(run)[1]["status"], "NO_PUBLICATION")
        self.assertIn("中華民國開國紀念日", (run / "brief.md").read_text())

    def test_failures_preserve_complete_bodies(self):
        for raw, error, expected in [(None, "SOURCE_TIMEOUT", "SOURCE_TIMEOUT"),
                                     (b'invalid', None, "SOURCE_FORMAT_INVALID"),
                                     (b'', None, "SOURCE_FORMAT_INVALID"),
                                     (b'error', "SOURCE_HTTP_ERROR", "SOURCE_HTTP_ERROR")]:
            with self.subTest(expected=expected):
                run, pin = self.run_sample(body=raw, error=error)
                self.assertEqual(inspect_run(run, pin), {"status": "FAILED", "reason_code": expected})
                source = self.events(run)[1]
                self.assertEqual(source["status"], "UNAVAILABLE")
                if raw is None:
                    self.assertIsNone(source["response_ref"])
                    self.assertIsNone(source["response_sha256"])
                else:
                    self.assertEqual((run / source["response_ref"]).read_bytes(), raw)
                    self.assertEqual(source["response_sha256"], sha256(raw).hexdigest())
                self.assertFalse((run / "brief.md").exists())

    def test_interruption_requires_trusted_prefix_and_stopped_producer(self):
        run, original = self.run_sample()
        lines = (run / "events.jsonl").read_bytes().splitlines(keepends=True)
        for data in (lines[0], b''.join(lines[:2]), b''.join(lines)[:-8]):
            pin = self.write_log(run, data)
            with self.assertRaisesRegex(VerificationError, "DIGEST_MISMATCH"):
                inspect_run(run, original)
            self.assertEqual(inspect_run(run, pin, stopped=False)["status"], "RUNNING")
            self.assertEqual(inspect_run(run, pin),
                             {"status": "INTERRUPTED", "reason_code": "TERMINAL_EVENT_MISSING"})

    def test_replaced_and_missing_artifacts(self):
        for name in ("response.json", "brief.md"):
            run, pin = self.run_sample()
            artifact = run / name
            artifact.write_bytes(b"replacement")
            with self.assertRaisesRegex(VerificationError, "DIGEST_MISMATCH"):
                inspect_run(run, pin)
            artifact.unlink()
            with self.assertRaisesRegex(VerificationError, "ARTIFACT_MISSING"):
                inspect_run(run, pin)

    def encoded(self, events):
        return b''.join((json.dumps(event) + "\n").encode() for event in events)

    def test_structure_sequence_identity_and_unknown_version(self):
        run, _ = self.run_sample()
        original = self.events(run)
        for index, key, value in [(0, "schema_version", "V2"), (0, "seq", True),
                                  (1, "run_id", "different"), (1, "seq", 1),
                                  (2, "source_seq", 1), (1, "checked_at", "yesterday"),
                                  (1, "reason_code", "MARKET_CLOSED"),
                                  (2, "event_type", "SOURCE_CHECKED")]:
            with self.subTest(key=key):
                events = [dict(event) for event in original]
                events[index][key] = value
                pin = self.write_log(run, self.encoded(events))
                with self.assertRaisesRegex(VerificationError, "EVENT_LOG_INVALID"):
                    inspect_run(run, pin)
        for extra in (self.encoded(original[:1]), b'{"bad":wat', b'\n'):
            pin = self.write_log(run, self.encoded(original) + extra)
            with self.assertRaisesRegex(VerificationError, "EVENT_LOG_INVALID"):
                inspect_run(run, pin)
        for line in (b'{"bad":wat', b'{"bad":', b'{"bad":\n'):
            data = self.encoded(original[:1]) + line
            pin = self.write_log(run, data)
            if line == b'{"bad":':
                self.assertEqual(inspect_run(run, pin)["status"], "INTERRUPTED")
            else:
                with self.assertRaisesRegex(VerificationError, "EVENT_LOG_INVALID"):
                    inspect_run(run, pin)

    def test_public_fetch_record_can_be_read_offline(self):
        source, _, raw = monitor.sample("published")

        def fixed_response(url):
            self.assertEqual(url, monitor.URLS[source])
            return 200, raw

        run, pin = monitor.record_public_fetch(self.root, "published", fixed_response)
        self.assertEqual({event["mode"] for event in self.events(run)}, {"PUBLIC_FETCH"})
        self.assertEqual(inspect_run(run, pin)["status"], "COMPLETED")

        def timeout(url):
            raise TimeoutError()

        run, pin = monitor.record_public_fetch(self.root, "published", timeout)
        self.assertEqual(inspect_run(run, pin), {"status": "FAILED", "reason_code": "SOURCE_TIMEOUT"})

    def test_dated_public_fetch_and_offline_verification(self):
        for source, sample, day, query, reason in [
            (monitor.INDEX, "published", "2025-01-22", "20250122", None),
            (monitor.CALENDAR, "closed", "2025-01-23", "20250101", "NO_SCHEDULED_PUBLICATION"),
            (monitor.INDEX, "published", "2025-01-23", "20250123", "EXPECTED_PUBLICATION_MISSING"),
        ]:
            with self.subTest(day=day, source=source):
                raw = monitor.sample(sample)[2]
                run, pin = monitor.fetch_day(self.root, source, day, lambda url: (200, raw))
                events = self.events(run)
                self.assertEqual(events[1]["market_date"], day)
                self.assertIn("date=" + query, events[1]["url"])
                self.assertEqual(inspect_run(run, pin)["reason_code"], reason)
                events[1]["url"] += "&date=20250102"
                pin = self.write_log(run, self.encoded(events))
                with self.assertRaises(VerificationError):
                    inspect_run(run, pin)

    def test_fetch_rejects_invalid_inputs_before_transport(self):
        with patch.object(monitor, "download") as transport:
            for source, day in [(monitor.INDEX, "20250102"), ("other", "2025-01-02"),
                                (monitor.INDEX, "9999-01-01"), (monitor.INDEX, "2025-02-29")]:
                with self.assertRaises(ValueError):
                    monitor.fetch_day(self.root, source, day)
            transport.assert_not_called()

    def test_transport_limits_and_http_failure(self):
        from io import BytesIO
        from urllib.error import HTTPError, URLError

        url = monitor.URLS[monitor.INDEX]
        with patch.object(monitor, "build_opener") as opener:
            request = opener.return_value.open
            for failure, reason in [(URLError(TimeoutError()), "SOURCE_TIMEOUT"),
                                    (HTTPError(url, 302, "redirect", {}, BytesIO(b"redirect")),
                                     "SOURCE_HTTP_ERROR")]:
                request.side_effect = failure
                run, pin = monitor.fetch_day(self.root, monitor.INDEX, "2025-01-02")
                self.assertEqual(inspect_run(run, pin)["reason_code"], reason)
            self.assertEqual((run / "response.json").read_bytes(), b"redirect")
            request.side_effect = None
            response = request.return_value.__enter__.return_value
            for status, length, body in [(200, "100", b"partial"), (206, "3", b"abc"),
                                         (200, None, b"x" * (monitor.MAX_JSON_BYTES + 1))]:
                response.status = status
                response.headers = {} if length is None else {"Content-Length": length}
                response.read.return_value = body
                run, pin = monitor.fetch_day(self.root, monitor.INDEX, "2025-01-02")
                self.assertEqual(inspect_run(run, pin)["reason_code"], "SOURCE_TRANSPORT_ERROR")
                self.assertFalse((run / "response.json").exists())

    def test_bounded_refs_and_report_rebuild(self):
        run, _ = self.run_sample()
        events = self.events(run)
        outside = self.root / "outside"
        outside.write_bytes((run / "response.json").read_bytes())
        (run / "alias").symlink_to(outside)
        for ref in ("../outside", str(outside), "alias"):
            events[1]["response_ref"] = ref
            pin = self.write_log(run, self.encoded(events))
            with self.assertRaisesRegex(VerificationError, "EVENT_LOG_INVALID"):
                inspect_run(run, pin)
        events[1]["response_ref"] = "response.json"
        wrong = b"unrelated report"
        (run / "brief.md").write_bytes(wrong)
        events[2]["report_sha256"] = sha256(wrong).hexdigest()
        pin = self.write_log(run, self.encoded(events))
        with self.assertRaisesRegex(VerificationError, "DIGEST_MISMATCH"):
            inspect_run(run, pin)

    def test_report_failure_codes(self):
        with patch.object(monitor, "render_brief", side_effect=ValueError()):
            run, pin = self.run_sample()
        self.assertEqual(inspect_run(run, pin)["reason_code"], "REPORT_GENERATION_FAILED")
        write = Path.write_bytes

        def fail_brief(path, data):
            if path.name == "brief.md":
                raise OSError()
            return write(path, data)

        with patch.object(Path, "write_bytes", fail_brief):
            run, pin = self.run_sample()
        self.assertEqual(inspect_run(run, pin)["reason_code"], "REPORT_WRITE_FAILED")

    def test_no_observation_is_never_assumed_to_be_a_holiday(self):
        for sample, day, reason in [
            ("published", "2024-01-02", "SOURCE_DATE_MISMATCH"),
            ("published", "2025-01-01", "EXPECTED_PUBLICATION_MISSING"),
            ("closed", "2025-01-02", "CALENDAR_UNVERIFIED"),
            ("closed", "2025-01-23", "NO_SCHEDULED_PUBLICATION"),
        ]:
            source, _, body = monitor.sample(sample)
            run, pin = monitor.record(self.root, source, day, body=body)
            self.assertEqual(inspect_run(run, pin)["reason_code"], reason)

    def test_producer_stopped_after_start_retains_checkpoint(self):
        def interrupted(url):
            raise KeyboardInterrupt()

        with self.assertRaises(KeyboardInterrupt):
            monitor.record_public_fetch(self.root, "published", interrupted)
        pin_file, = (self.root / "pins").glob("*.sha256")
        run = self.root / pin_file.stem
        self.assertEqual([e["event_type"] for e in self.events(run)], ["RUN_STARTED"])
        self.assertEqual(inspect_run(run, pin_file.read_text().strip())["status"], "INTERRUPTED")


class PublicMonthTests(unittest.TestCase):
    def test_month_replay_and_reverification(self):
        from aos.public_month import replay, verify
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "month"
            pin = replay(root)
            result = verify(root, pin)
            self.assertEqual(result, {"mode": "REPLAY", "published": 15, "closed": 1,
                                      "settlement_only": 2, "changes_checked": 14})
            index = json.loads((root / "runs.json").read_bytes())
            self.assertEqual(len({entry["run_id"] for entry in index}), 18)
            with self.assertRaises(ValueError):
                verify(root, "0" * 64)
            manifest = root / "runs.json"
            original = manifest.read_bytes()
            index[1]["run_id"] = index[2]["run_id"]
            index[1]["events_sha256"] = index[2]["events_sha256"]
            changed = json.dumps(index).encode()
            manifest.write_bytes(changed)
            with self.assertRaisesRegex(ValueError, "MONTH_SOURCE_MISMATCH"):
                verify(root, monitor.checksum(changed))
            manifest.write_bytes(original)
            brief = root / index[-1]["run_id"] / "brief.md"
            brief.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                verify(root, pin)

    def test_every_date_and_change(self):
        from aos.public_month import trading_days
        data = json.loads(monitor.sample("published")[2])["data"]
        for i in range(len(data)):
            with self.subTest(index=i):
                with self.assertRaises(ValueError):
                    trading_days(data[:i] + data[i + 1:])
                for column in (0, 4, 5):
                    rows = [row.copy() for row in data]
                    rows[i][column] = "invalid"
                    with self.assertRaises(ValueError):
                        trading_days(rows)
                if i:
                    rows = [row.copy() for row in data]
                    rows[i][5] = "0.00"
                    with self.assertRaisesRegex(ValueError, "CHANGE_MISMATCH"):
                        trading_days(rows)


class CalendarHardeningTests(unittest.TestCase):
    def setUp(self):
        self.fixture_doc = json.loads(monitor.sample("closed")[2])

    def classify_doc(self, day, doc):
        return monitor.classify(monitor.CALENDAR, day, json.dumps(doc, ensure_ascii=False).encode("utf-8"))

    def test_all_2025_official_holidays_classified_closed_and_trading_boundaries_unverified(self):
        closed_days = [
            "2025-01-01", "2025-01-27", "2025-01-28", "2025-01-29", "2025-01-30", "2025-01-31",
            "2025-02-28", "2025-04-03", "2025-04-04", "2025-05-01", "2025-05-30", "2025-05-31",
            "2025-09-28", "2025-09-29", "2025-10-06", "2025-10-10", "2025-10-24", "2025-10-25",
            "2025-12-25",
        ]
        for day in closed_days:
            with self.subTest(closed=day):
                status, reason, finding = self.classify_doc(day, self.fixture_doc)
                self.assertEqual((status, reason), ("NO_PUBLICATION", "MARKET_CLOSED"))
                self.assertTrue(finding)
        # Preserve byte-exact historical finding for 2025-01-01 replay compatibility.
        self.assertEqual(
            self.classify_doc("2025-01-01", self.fixture_doc)[2],
            "中華民國開國紀念日，依證交所日曆休市。",
        )
        for day in ("2025-01-23", "2025-01-24"):
            with self.subTest(settlement_only=day):
                self.assertEqual(
                    self.classify_doc(day, self.fixture_doc)[:2],
                    ("NO_PUBLICATION", "NO_SCHEDULED_PUBLICATION"),
                )
        for day in ("2025-01-02", "2025-01-22", "2025-02-03"):
            with self.subTest(trading_boundary=day):
                self.assertEqual(
                    self.classify_doc(day, self.fixture_doc),
                    ("UNAVAILABLE", "CALENDAR_UNVERIFIED", None),
                )

    def test_weekends_and_makeup_saturday_rules(self):
        # Regular weekend in a non-empty official calendar.
        for day in ("2025-01-04", "2025-01-05", "2025-02-08"):
            with self.subTest(weekend=day):
                status, reason, finding = self.classify_doc(day, self.fixture_doc)
                self.assertEqual((status, reason), ("NO_PUBLICATION", "MARKET_CLOSED"))
                self.assertTrue(finding)
        # Cross-row mention of a make-up trading Saturday must fail closed.
        for note in ("於2月8日（星期六）補行交易。", "於2月8日（星期六）補行上班。"):
            with self.subTest(makeup_note=note):
                doc = json.loads(json.dumps(self.fixture_doc))
                doc["data"][5][2] = note
                self.assertEqual(
                    self.classify_doc("2025-02-08", doc),
                    ("UNAVAILABLE", "CALENDAR_UNVERIFIED", None),
                )
        # Empty calendar must never assume a weekend is closed.
        empty = dict(self.fixture_doc, data=[], total=0)
        self.assertEqual(
            self.classify_doc("2025-01-04", empty),
            ("UNAVAILABLE", "CALENDAR_UNVERIFIED", None),
        )
        # Weekday with no row must never be assumed closed.
        for day in ("2025-01-03", "2025-12-31"):
            with self.subTest(weekday_absent=day):
                self.assertEqual(
                    self.classify_doc(day, self.fixture_doc),
                    ("UNAVAILABLE", "CALENDAR_UNVERIFIED", None),
                )

    def test_special_open_contradictions_and_ambiguous_rows_fail_closed(self):
        cases = [
            ("2025-06-07", "特殊開市", "特殊開市正常交易。"),
            ("2025-06-09", "颱風休市", "取消休市，照常交易。"),
            ("2025-06-10", "待公告", "視情況決定。"),
            ("2025-02-08", "補行上班日", "依規定補行上班。"),
            ("2025-06-11", "市場無交易，僅辦理結算交割作業", "恢復正常交易。"),
            ("2025-06-12", "臨時休市", ""),
        ]
        for day, name, note in cases:
            with self.subTest(day=day, name=name):
                doc = dict(
                    stat="ok", date="20250101", queryYear=2025, total=1,
                    fields=["日期", "名稱", "說明"],
                    data=[[day, name, note]],
                )
                self.assertEqual(
                    self.classify_doc(day, doc),
                    ("UNAVAILABLE", "CALENDAR_UNVERIFIED", None),
                )

    def test_cross_year_query_year_total_and_malformed_row_dates(self):
        # Cross-year boundary mismatch via date or queryYear.
        self.assertEqual(
            self.classify_doc("2026-12-31", self.fixture_doc),
            ("UNAVAILABLE", "SOURCE_DATE_MISMATCH", None),
        )
        self.assertEqual(
            self.classify_doc("2027-01-01", self.fixture_doc),
            ("UNAVAILABLE", "SOURCE_DATE_MISMATCH", None),
        )
        wrong_query_year = dict(self.fixture_doc, queryYear=2026)
        self.assertEqual(
            self.classify_doc("2025-01-01", wrong_query_year),
            ("UNAVAILABLE", "SOURCE_DATE_MISMATCH", None),
        )
        # Valid 2027 New Year calendar classifies 2027-01-01 closed and 2026-12-31 mismatched.
        doc_2027 = dict(
            stat="ok", date="20270101", queryYear=2027, total=1,
            fields=["日期", "名稱", "說明"],
            data=[["2027-01-01", "中華民國開國紀念日", "依規定放假1日。"]],
        )
        self.assertEqual(
            self.classify_doc("2027-01-01", doc_2027)[:2],
            ("NO_PUBLICATION", "MARKET_CLOSED"),
        )
        self.assertEqual(
            self.classify_doc("2026-12-31", doc_2027),
            ("UNAVAILABLE", "SOURCE_DATE_MISMATCH", None),
        )
        # Mismatched total or malformed calendar row date must fail format validation.
        bad_total = dict(self.fixture_doc, total=99)
        self.assertEqual(
            self.classify_doc("2025-01-01", bad_total),
            ("UNAVAILABLE", "SOURCE_FORMAT_INVALID", None),
        )
        bad_row_date = dict(self.fixture_doc)
        bad_row_date["data"] = [list(r) for r in self.fixture_doc["data"]]
        bad_row_date["data"][0][0] = "2025/01/01"
        self.assertEqual(
            self.classify_doc("2025-01-01", bad_row_date),
            ("UNAVAILABLE", "SOURCE_FORMAT_INVALID", None),
        )

    def test_calendar_replay_and_reader_verify_weekend_and_holiday(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            body = monitor.sample("closed")[2]
            for day in ("2025-01-04", "2025-05-30", "2025-02-08"):
                with self.subTest(day=day):
                    run, pin = monitor.record(root, monitor.CALENDAR, day, body=body)
                    self.assertEqual(inspect_run(run, pin), {"status": "COMPLETED", "reason_code": "MARKET_CLOSED"})
            run, pin = monitor.record(root, monitor.CALENDAR, "2025-01-03", body=body)
            self.assertEqual(inspect_run(run, pin), {"status": "FAILED", "reason_code": "CALENDAR_UNVERIFIED"})

    def test_existing_pinned_examples_remain_verifiable(self):
        examples = Path(__file__).resolve().parents[1] / "examples/aos_public_monitor"
        for pin_file in sorted((examples / "pins").glob("*.sha256")):
            run_dir = examples / pin_file.stem
            expected = pin_file.read_text(encoding="ascii").strip()
            with self.subTest(run_id=pin_file.stem):
                self.assertEqual(inspect_run(run_dir, expected)["status"], "COMPLETED")

    def test_official_2026_and_2027_calendars_and_pilot_window(self):
        fixtures = Path(__file__).resolve().parents[1] / "fixtures/aos_public_monitor"
        cal_2026 = (fixtures / "twse_calendar_2026.json").read_bytes()
        cal_2027 = (fixtures / "twse_calendar_2027.json").read_bytes()
        for raw in (cal_2026, cal_2027):
            doc = json.loads(raw.decode("utf-8"))
            for day, name, _note in doc["data"]:
                with self.subTest(day=day, name=name):
                    status, reason, _ = monitor.classify(monitor.CALENDAR, day, raw)
                    if "開始交易" in name or "最後交易" in name:
                        self.assertEqual((status, reason), ("UNAVAILABLE", "CALENDAR_UNVERIFIED"))
                    elif "僅辦理結算交割" in name:
                        self.assertEqual((status, reason), ("NO_PUBLICATION", "NO_SCHEDULED_PUBLICATION"))
                    else:
                        self.assertEqual((status, reason), ("NO_PUBLICATION", "MARKET_CLOSED"))
        # Verify the 14-day pilot closed days (2026-12-23 through 2027-01-05).
        for day, raw in (
            ("2026-12-25", cal_2026),
            ("2026-12-26", cal_2026),
            ("2026-12-27", cal_2026),
            ("2027-01-01", cal_2027),
            ("2027-01-02", cal_2027),
            ("2027-01-03", cal_2027),
        ):
            with self.subTest(pilot_closed=day):
                self.assertEqual(
                    monitor.classify(monitor.CALENDAR, day, raw)[:2],
                    ("NO_PUBLICATION", "MARKET_CLOSED"),
                )


