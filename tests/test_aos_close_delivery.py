import json
import tempfile
import unittest
from datetime import datetime
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from aos import tw_close, close_delivery
from test_aos_tw_close import DAY, samples


class CloseDeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "batch"

    def capture(self, data, day=DAY):
        with patch.object(tw_close, "download", side_effect=[(200, json.dumps(x).encode()) for x in data]), \
                patch.object(tw_close, "sleep"):
            return tw_close.capture(self.root, day)

    def test_window(self):
        for hour, minute, slot in [(16, 30, "primary"), (18, 0, "retry"), (19, 10, "retry")]:
            instant = datetime(2026, 12, 24, hour, minute, tzinfo=tw_close.TAIPEI)
            self.assertEqual(close_delivery.window(instant, slot), DAY)
        for hour, minute, slot in [(16, 29, "primary"), (17, 59, "retry"), (0, 1, "primary")]:
            with self.assertRaises(ValueError):
                close_delivery.window(datetime(2026, 12, 24, hour, minute, tzinfo=tw_close.TAIPEI), slot)

    def test_no_repeat(self):
        for receipt in ["PUBLISHED", "NO_PUBLICATION"]:
            self.assertEqual(close_delivery.decision(receipt), "skip")
        self.assertEqual(close_delivery.decision("MISSING"), "fetch")
        with self.assertRaises(ValueError):
            close_delivery.decision(None)

    def test_archive_replay(self):
        for day, data, expected in [(DAY, samples(), "PUBLISHED"), ("2026-12-25", samples()[:1], "NO_PUBLICATION")]:
            self.root = self.root.parent / day
            pin = self.capture(data, day)
            (self.root / "extra").write_text("unrelated")
            manifest, report, archive = close_delivery.bundle(self.root, day, pin)
            self.assertEqual(json.loads(manifest)["status"], expected)
            self.assertEqual(report, (self.root / "brief.md").read_text())
            with ZipFile(BytesIO(archive)) as z:
                self.assertNotIn("extra", z.namelist())
                z.extractall(self.root / "replay")
            self.assertEqual(tw_close.verify(self.root / "replay", pin), expected)
            with self.assertRaises(ValueError):
                close_delivery.bundle(self.root, "2026-12-26", pin)
            (self.root / "brief.md").write_text("changed")
            with self.assertRaises(ValueError):
                close_delivery.bundle(self.root, day, pin)

    def test_missing(self):
        pin = self.capture(samples()[:2], "2026-12-28")
        self.assertEqual(close_delivery.disposition(self.root, pin, "primary"), "defer")
        with self.assertRaisesRegex(ValueError, "EXPECTED_PUBLICATION_MISSING"):
            close_delivery.disposition(self.root, pin, "retry")
        with self.assertRaises(ValueError):
            close_delivery.bundle(self.root, "2026-12-28", pin)

    def test_workflow_dispatch_contract(self):
        workflow = Path(__file__).resolve().parents[1] / ".github/workflows/aos-tw-close-daily.yml"
        text = workflow.read_text(encoding="utf-8")
        header, jobs = text.split("\njobs:\n", 1)
        self.assertIn("permissions:\n  contents: read", header)
        self.assertIn("- cron: '30 8 * * *'", header)
        self.assertIn("- cron: '0 10 * * *'", header)
        self.assertIn("workflow_dispatch:", header)
        self.assertIn("default: primary", header)
        self.assertIn("github.repository == 'uptonke/my-asset' &&", jobs)
        self.assertIn("github.ref == 'refs/heads/main' &&", jobs)
        self.assertIn("((github.event_name == 'schedule' && vars.AOS_CRON_SOURCE != 'supabase') || github.event_name == 'workflow_dispatch') &&", jobs)
        self.assertIn("vars.AOS_CLOSE_ENABLED == 'true'", jobs)
        self.assertIn("environment: aos-tw-close", jobs)
        self.assertIn("persist-credentials: false", jobs)
        self.assertIn("vars.AOS_MARKET_CONTEXT_ENABLED != 'true'", jobs)
        self.assertIn('python -m aos.market_context skipped "$SLOT"', jobs)
        self.assertIn("steps.observations.outcome != 'success'", jobs)
        self.assertIn(
            "SLOT: ${{ github.event_name == 'workflow_dispatch' && (inputs.slot == 'retry' && 'retry' || 'primary') || (github.event.schedule == '30 8 * * *' && 'primary' || 'retry') }}",
            jobs,
        )
        capture_step = jobs.split("- name: Capture and replay missing batch", 1)[1].split("- name: Store once", 1)[0]
        self.assertNotIn("AOS_CLOSE_PASSWORD", capture_step)
        self.assertNotIn("AOS_CLOSE_HOST", capture_step)

    def test_pinned_supabase_ca_bundle(self):
        import os
        import sys
        import types

        ca_path = Path(close_delivery.ca_bundle())
        self.assertTrue(ca_path.is_file())
        self.assertIn("BEGIN CERTIFICATE", ca_path.read_text(encoding="utf-8"))

        fake_ca = self.root.parent / "tampered.crt"
        fake_ca.write_text("tampered", encoding="utf-8")
        with patch.object(close_delivery, "SUPABASE_CA", fake_ca), self.assertRaisesRegex(ValueError, "DATABASE_CA_MISMATCH"):
            close_delivery.ca_bundle()

        seen = {}

        class FakeConn:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def execute(self, sql, params=None):
                class Result:
                    def fetchone(self_inner):
                        if "current_user" in sql:
                            return ("aos_close_writer", "aos_close_writer")
                        return ("MISSING",)
                return Result()

        def fake_connect(**kwargs):
            seen.update(kwargs)
            return FakeConn()

        fake_psycopg = types.SimpleNamespace(connect=fake_connect)
        env = {"AOS_CLOSE_HOST": "aws-1-ap-south-1.pooler.supabase.com", "AOS_CLOSE_PASSWORD": "synthetic-test-only"}
        with patch.dict(os.environ, env), patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            self.assertEqual(close_delivery.database(DAY), "MISSING")
        self.assertEqual(seen["sslmode"], "verify-full")
        self.assertEqual(seen["sslrootcert"], str(ca_path))
