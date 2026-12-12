import gzip
import unittest

from scripts.archive_econometrics_v110 import (
    build_archive, canonical, digest, inflate, verify_archive, upload_checked, private_bucket,
)


class ArchivePilotTests(unittest.TestCase):
    def setUp(self):
        raw = canonical({"version": "1", "status": "RESEARCH_ONLY",
                         "research_only": True, "execution_permission": False, "sample": "測試"})
        self.parts = [raw[:len(raw)//2], raw[len(raw)//2:]]
        self.seal = {"row_id": 1, "report_id": "00000000-0000-0000-0000-000000000001",
                     "version": "1", "status": "RESEARCH_ONLY", "part_count": 2,
                     "detail_bytes": len(raw), "detail_sha256": digest(raw)}

    def test_roundtrip_exact_bytes(self):
        manifest = build_archive(self.seal, self.parts)
        self.assertEqual(verify_archive(manifest, lambda i: gzip.compress(self.parts[i])),
                         b"".join(self.parts))

    def test_wrong_order_or_tamper_rejected(self):
        with self.assertRaises(ValueError):
            build_archive(self.seal, self.parts[::-1])
        manifest = build_archive(self.seal, self.parts)
        with self.assertRaises(ValueError):
            verify_archive(manifest, lambda i: gzip.compress(b"changed"))

    def test_missing_part_rejected(self):
        with self.assertRaises(ValueError):
            build_archive(self.seal, self.parts[:1])

    def test_unsafe_execution_rejected_even_with_matching_hash(self):
        raw = canonical({"version": "1", "status": "RESEARCH_ONLY",
                         "research_only": True, "execution_permission": True})
        m = dict(self.seal, part_count=1, detail_bytes=len(raw), detail_sha256=digest(raw))
        with self.assertRaises(ValueError):
            build_archive(m, [raw])

    def test_inflate_limit(self):
        with self.assertRaises(ValueError):
            inflate(gzip.compress(b"a" * 1_000_001))

    def test_immutable_collision(self):
        class Bucket:
            def upload(self, *a, **kw):
                self.options = kw["file_options"]
                raise RuntimeError("duplicate")
            def download(self, path):
                return b"existing"
        b = Bucket()
        upload_checked(b, "path", b"existing", lambda data: data == b"existing")
        self.assertEqual(b.options["upsert"], "false")
        with self.assertRaises(ValueError):
            upload_checked(b, "path", b"other", lambda data: data == b"other")

    def test_public_bucket_refused(self):
        class Storage:
            def get_bucket(self, name):
                return {"public": True}
        class Client:
            storage = Storage()
        with self.assertRaises(ValueError):
            private_bucket(Client())


if __name__ == "__main__":
    unittest.main()
