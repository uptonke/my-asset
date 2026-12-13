import ast
import hashlib
from pathlib import Path
import subprocess
import unittest
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]


class DigestReadback(unittest.TestCase):
    def setUp(self):
        tree = ast.parse((ROOT / "scripts/build_performance_attribution.py").read_text())
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                  and n.name == "readback_chunk_digests")
        self.verify = MagicMock()
        ns = dict(hashlib=hashlib, MAX_CHUNKS=128, CHUNK_BYTES=1_000_000,
                  verify_report_readback=self.verify)
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "<digest>", "exec"), ns)
        self.read = ns["readback_chunk_digests"]
        self.client = MagicMock()
        self.budget = MagicMock()
        self.budget.read.side_effect = lambda op, _: op()
        self.parts = ['{"x":"中文"}']
        data = self.parts[0].encode("utf-8")
        self.good = dict(part_no=0, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        self.res = self.client.rpc.return_value.execute.return_value

    def test_exact_utf8_digest(self):
        self.res.data = self.good
        self.read(self.client, 1, "id", self.parts, {"x": "中文"}, budget=self.budget)
        self.client.rpc.assert_called_once_with("verify_econometrics_chunk_digest_v133b",
                                               dict(p_row_id=1, p_report_id="id", p_part_no=0))
        self.verify.assert_called_once()

    def test_digest_mismatch_missing_and_wrong_index(self):
        for result in (None, {**self.good, "sha256": "0"*64},
                       {**self.good, "part_no": 1}, {**self.good, "bytes": True},
                       {**self.good, "bytes": self.good["bytes"]-1}):
            with self.subTest(result=result), self.assertRaises(RuntimeError):
                self.res.data = result
                self.read(self.client, 1, "id", self.parts, {}, budget=self.budget)
        self.verify.assert_not_called()

    def test_no_raw_fallback(self):
        self.budget.read.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.read(self.client, 1, "id", self.parts, {}, budget=self.budget)
        self.verify.assert_not_called()

    def test_browser_manifest_identity_and_singleflight(self):
        subprocess.run(["node", str(ROOT / "tests/test_db_egress_browser_v132.mjs")],
                       cwd=ROOT, check=True)


if __name__ == "__main__":
    unittest.main()
