from time import time
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from aos.owner_grants import OwnerSession


class OwnerGrantsTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.service = OwnerSession(self.root, "demo")
        self.scope = dict(agent="CIO", field="nav", purpose="research", portfolio="demo")

    def send(self, action, **args):
        args.setdefault("portfolio", self.service.portfolio)
        request = dict(id=str(uuid4()), action=action, nonce=self.service.nonce,
                       expires=args.pop("expires", int(time() * 1000) + 5000), **args)
        (self.service.channel / "request.json").write_text(json.dumps(request))
        self.service.process()
        reply = json.loads((self.service.channel / "reply.json").read_text())
        self.assertEqual(reply["id"], request["id"])
        return reply

    def test_grant_persists_but_old_jobs_never_regain_access(self):
        self.scope["purpose"] = "monitor"
        row = self.send("grant", **self.scope)["grants"][0]
        self.assertEqual(row["status"], "active")
        old = self.service
        self.service = OwnerSession(self.root, "demo")
        self.assertEqual(self.send("list")["grants"], [row])
        for phase in ("schedule", "read"):
            with self.assertRaises(PermissionError):
                old.authorized(row["id"], self.scope, phase, lambda: self.fail())
            self.assertEqual(self.service.authorized(row["id"], self.scope, phase, lambda: 17), 17)
        self.assertEqual(self.send("revoke", target=row["id"])["grants"][0]["status"], "revoked")
        new = self.send("grant", **self.scope)["grants"][0]
        self.assertNotEqual(new["id"], row["id"])
        for phase in ("schedule", "read"):
            with self.assertRaises(PermissionError):
                self.service.authorized(row["id"], self.scope, phase, lambda: self.fail())

    def test_scope_and_revocation(self):
        first = self.send("grant", **self.scope)["grants"][0]
        with self.assertRaises(PermissionError):
            self.service.authorized(first["id"], self.scope, "schedule", lambda: self.fail())
        for key, value in [("portfolio", "other"), ("field", "cash"), ("purpose", "monitor"), ("agent", "CRO")]:
            with self.assertRaises(PermissionError):
                self.service.authorized(first["id"], {**self.scope, key: value}, "read", lambda: self.fail())
        for change in [dict(agent="PUBLIC_MONITOR"), dict(field="*"), dict(purpose="export"),
                       dict(portfolio="other"), dict(write=True)]:
            self.assertFalse(self.send("grant", **{**self.scope, **change})["ok"])
        self.send("grant", **{**self.scope, "agent": "CRO"})
        self.service.suspend(first["id"])
        with self.assertRaises(PermissionError):
            self.service.authorized(first["id"], self.scope, "read", lambda: self.fail())
        result = self.send("revoke_all")
        self.assertEqual([r["status"] for r in result["grants"]], ["revoked", "revoked"])

    def test_retry_interrupted_revoke_and_isolate_portfolios(self):
        row = self.send("grant", **self.scope)["grants"][0]
        self.assertFalse(self.send("revoke_all", portfolio="other")["ok"])
        self.service.suspend(row["id"])
        self.service = OwnerSession(self.root, "demo")
        self.assertEqual(self.send("list")["grants"][0]["status"], "revoking")
        self.assertEqual(self.send("revoke", target=row["id"])["grants"][0]["status"], "revoked")

    def test_wrong_owner_permissions_and_expired_commands(self):
        self.root.chmod(0o755)
        with self.assertRaises(PermissionError):
            OwnerSession(self.root, "demo")
        self.root.chmod(0o700)
        self.assertFalse(self.send("grant", **self.scope, expires=0)["ok"])
        self.assertEqual(self.send("list")["grants"], [])

    def test_revocation_during_execute_does_not_lock_and_blocks_recheck(self):
        row = self.send("grant", **self.scope)["grants"][0]
        called = []

        def during_read():
            # Revocation must succeed without SQLite lock contention while execute runs.
            self.service.suspend(row["id"])
            called.append(True)
            with self.assertRaises(PermissionError):
                self.service.verify_group([(row["id"], self.scope)], "read")
            return "checked"

        self.assertEqual(self.service.authorized(row["id"], self.scope, "read", during_read), "checked")
        self.assertEqual(called, [True])

