import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile, mkdtemp
from time import sleep, time
from uuid import uuid4

FIELDS = ("positions", "cash", "nav", "transactions", "returns", "allocation", "risk")
AGENTS = ("CIO", "CRO", "AUDITOR")
PURPOSES = ("research", "monitor")


def now():
    return int(time() * 1000)


def private(path):
    info = path.lstat()
    if path.is_symlink() or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise PermissionError("OWNER_ONLY")


class OwnerSession:
    terminal = False

    def __init__(self, root, portfolio):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", portfolio):
            raise ValueError("PORTFOLIO_ALIAS")
        if portfolio.startswith("pt-1-") and not self.terminal:
            raise ValueError("RESERVED_PORTFOLIO")
        root = root.absolute()
        if root.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
            raise ValueError("OUTSIDE_REPOSITORY_REQUIRED")
        root.mkdir(mode=0o700, exist_ok=True)
        private(root)
        self.portfolio = portfolio
        self.nonce = str(uuid4())
        self.db = root / "grants.sqlite"
        if not self.db.exists():
            self.db.touch(mode=0o600, exist_ok=False)
        with self.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS grants (
                id TEXT PRIMARY KEY, portfolio TEXT, agent TEXT, field TEXT, purpose TEXT,
                status TEXT, granted INTEGER, revoked INTEGER,
                UNIQUE(portfolio,agent,field,purpose))""")
            db.execute("CREATE TABLE IF NOT EXISTS sessions (portfolio TEXT PRIMARY KEY, id TEXT)")
            self.session = str(uuid4())
            db.execute("INSERT OR REPLACE INTO sessions VALUES (?,?)", (portfolio, self.session))
        self.channel = Path(mkdtemp(prefix="hq-owner-", dir=root))
        (self.channel / "reply.json").write_text(json.dumps(dict(nonce=self.nonce)))
        (self.channel / "owner.json").write_text(json.dumps(dict(version="HQ_OWNER_V1", portfolio=portfolio)))

    @contextmanager
    def transaction(self):
        private(self.db.parent)
        private(self.db)
        db = sqlite3.connect(self.db.as_uri() + "?mode=rw", uri=True, timeout=2)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    def authorized(self, grant_id, scope, phase, execute):
        return self.authorized_group([(grant_id, scope)], phase, execute)

    def verify_group(self, requests, phase):
        if type(requests) is not list or not requests:
            raise PermissionError("READ_DENIED")
        with self.transaction() as db:
            self.owner(db)
            for grant_id, scope in requests:
                row = db.execute("SELECT * FROM grants WHERE id=? AND portfolio=? AND status='active'",
                                 (grant_id, self.portfolio)).fetchone()
                if not row or phase not in ("read", "schedule") or (phase == "schedule" and row["purpose"] != "monitor"):
                    raise PermissionError("READ_DENIED")
                if scope != {
                    key: row[key] for key in ("portfolio", "agent", "field", "purpose")
                }:
                    raise PermissionError("READ_DENIED")

    def authorized_group(self, requests, phase, execute):
        self.verify_group(requests, phase)
        return execute()

    def owner(self, db):
        row = db.execute("SELECT id FROM sessions WHERE portfolio=?", (self.portfolio,)).fetchone()
        if not row or row["id"] != self.session:
            raise PermissionError("SESSION_REPLACED")

    def suspend(self, target):
        with self.transaction() as db:
            self.owner(db)
            result = db.execute("""UPDATE grants SET status='revoking'
                WHERE portfolio=? AND (? IS NULL OR id=?) AND status!='revoked'""",
                                (self.portfolio, target, target))
            if target and not result.rowcount:
                raise ValueError("UNKNOWN_GRANT")

    def apply(self, command):
        action = command["action"]
        extra = {"grant": {"agent", "field", "purpose"}, "list": set(),
                 "revoke": {"target"}, "revoke_all": set()}
        if (action not in extra or set(command) != {"id", "action", "expires", "portfolio"} | extra[action]
                or command["portfolio"] != self.portfolio
                or type(command["expires"]) is not int or not now() < command["expires"] <= now() + 10000):
            raise ValueError("INVALID_COMMAND")
        target = command.get("target")
        if action == "revoke" and (not isinstance(target, str) or not re.fullmatch("[0-9a-f-]{36}", target)):
            raise ValueError("INVALID_TARGET")
        if action in ("revoke", "revoke_all"):
            self.suspend(target)
        with self.transaction() as db:
            self.owner(db)
            if action == "grant":
                if (command["agent"] not in AGENTS
                        or command["field"] not in FIELDS or command["purpose"] not in PURPOSES):
                    raise ValueError("INVALID_SCOPE")
                db.execute("""INSERT INTO grants VALUES (?,?,?,?,?,'active',?,NULL)
                    ON CONFLICT(portfolio,agent,field,purpose) DO UPDATE SET
                    id=excluded.id, granted=excluded.granted, status='active', revoked=NULL
                    WHERE grants.status='revoked'""",
                           (str(uuid4()), self.portfolio, command["agent"], command["field"],
                            command["purpose"], now()))
            elif action in ("revoke", "revoke_all"):
                db.execute("""UPDATE grants SET status='revoked', revoked=?
                    WHERE portfolio=? AND status='revoking' AND (? IS NULL OR id=?)""",
                           (now(), self.portfolio, target, target))
            return [dict(row) for row in db.execute(
                "SELECT * FROM grants WHERE portfolio=? ORDER BY agent,field,purpose", (self.portfolio,))]

    def reply(self, command):
        return dict(ok=True, grants=self.apply(command))

    def process(self):
        private(self.channel)
        path = self.channel / "request.json"
        if not path.is_file() or not path.stat().st_size:
            return
        path = path.replace(self.channel / "processing.json")
        request_id = None
        try:
            if path.is_symlink() or path.stat().st_size > 1024:
                raise ValueError("INVALID_REQUEST")
            command = json.loads(path.read_bytes())
            request_id = command["id"]
            if command.pop("nonce") != self.nonce:
                raise ValueError("STALE_REQUEST")
            if not isinstance(request_id, str) or not re.fullmatch("[0-9a-f-]{36}", request_id):
                raise ValueError("INVALID_ID")
            reply = self.reply(command)
        except (KeyError, TypeError, ValueError, PermissionError, sqlite3.Error):
            reply = dict(ok=False)
        path.unlink()
        self.nonce = str(uuid4())
        with NamedTemporaryFile("w", dir=self.channel, delete=False) as pending:
            json.dump(dict(reply, id=request_id, checked=now(), nonce=self.nonce), pending)
        Path(pending.name).replace(self.channel / "reply.json")


def serve(session):
    print(session.channel, flush=True)
    try:
        while True:
            session.process()
            sleep(0.2)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("portfolio")
    args = parser.parse_args()
    session = OwnerSession(args.directory.absolute(), args.portfolio)
    serve(session)
