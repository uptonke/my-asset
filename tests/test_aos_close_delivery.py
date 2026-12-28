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
