"""V033 disposable synthetic Answer Ledger. No financial ledger or live DB.

Trusted local POSIX directory only. SQLite serializes claims across connections.
Hash chaining detects accidental mutation, not an attacker rewriting the DB.
"""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import stat

from .safe_function_calling import require, digest

VERSION = "AOS_ANSWER_LEDGER_V033"
MAX_EVENTS = 128
MAX_STATE_BYTES = 1048576
MAX_TOTAL_BYTES = 32 * 1048576
ZERO = "0" * 64


def encode(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


class AnswerLedger:
    """One synthetic workflow per fresh local file, no implicit initialization."""
    def __init__(self, path, *, create=False):
        self.path = Path(path).absolute()
        require(os.name == "posix" and self.path.parent.is_dir()
                and not self.path.parent.is_symlink()
                and stat.S_IMODE(self.path.parent.stat().st_mode) & 0o077 == 0,
                "LEDGER_PRIVATE_DIRECTORY")
        if create:
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            os.close(fd)
        require(self.path.is_file() and not self.path.is_symlink()
                and stat.S_IMODE(self.path.stat().st_mode) & 0o077 == 0,
                "LEDGER_PRIVATE_FILE")
        if create:
            with self.transaction() as db:
                db.execute("CREATE TABLE snapshots (seq INTEGER PRIMARY KEY, previous TEXT NOT NULL, "
                           "body TEXT NOT NULL, checksum TEXT NOT NULL)")

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path.as_uri()+"?mode=rw", uri=True, timeout=5,
                             isolation_level=None)
        try:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def read(self, db):
        count, largest, combined = db.execute(
            "SELECT count(*),coalesce(max(length(CAST(body AS BLOB))),0),"
            "coalesce(sum(length(CAST(body AS BLOB))),0) FROM snapshots").fetchone()
        require(count <= MAX_EVENTS and largest <= MAX_STATE_BYTES
                and combined <= MAX_TOTAL_BYTES, "LEDGER_EVENT_LIMIT")
        rows = db.execute("SELECT seq,previous,body,checksum FROM snapshots ORDER BY seq").fetchall()
        previous, state, total = ZERO, None, 0
        for i, (seq, prev, body, checksum) in enumerate(rows, 1):
            size = len(body.encode("utf-8"))
            total += size
            require(seq == i and prev == previous and size <= MAX_STATE_BYTES
                    and total <= MAX_TOTAL_BYTES, "LEDGER_CHAIN")
            require(digest([seq, prev, body]) == checksum, "LEDGER_CHECKSUM")
            state = json.loads(body)
            require(encode(state) == body and state.get("ledger_version") == VERSION,
                    "LEDGER_STATE")
            previous = checksum
        return state, previous, len(rows), total

    def append(self, db, state, head, count, total):
        body = encode(state)
        size = len(body.encode("utf-8"))
        require(count < MAX_EVENTS and size <= MAX_STATE_BYTES
                and total+size <= MAX_TOTAL_BYTES, "LEDGER_RETENTION_LIMIT")
        checksum = digest([count+1, head, body])
        db.execute("INSERT INTO snapshots VALUES (?,?,?,?)", (count+1, head, body, checksum))
        return checksum
