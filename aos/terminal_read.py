import argparse
from datetime import datetime, timedelta, timezone
from getpass import getpass
from hashlib import sha256
from http.client import HTTPSConnection, HTTPException
import json
import os
from pathlib import Path
import re
import sys
from uuid import UUID

from aos.owner_grants import OwnerSession, serve

HOST = "yrccanqxzrcoknzabifz.supabase.co"
SOURCE = "/rest/v1/portfolio_db?id=eq.1&select=id,history_data,ledger_data"
SUPPORTED = ("positions", "cash", "nav", "transactions")


def project(rows, field):
    from build_performance_attribution import parse_inputs
    from performance_pit_nav import validate_snapshot

    if not isinstance(rows, list) or len(rows) != 1:
        raise ValueError("SOURCE_UNAVAILABLE")
    row = rows[0]
    if type(row["id"]) is not int or row["id"] != 1 or not isinstance(row["ledger_data"], list):
        raise ValueError("SOURCE_MISMATCH")
    nav, tx, _ = parse_inputs(row)
    latest = max(nav)
    record = next(h for h in row["history_data"] if h["date"] == latest.date().isoformat())
    if record["valuation"]["version"] != "v2" or any(t["date"] >= latest for t in tx):
        raise ValueError("SNAPSHOT_MISMATCH")
    verified = validate_snapshot(record, tx)
    age = datetime.now(timezone.utc) - datetime.fromisoformat(verified["captured_at"].replace("Z", "+00:00"))
    if not timedelta(0) <= age <= timedelta(hours=48):
        raise ValueError("SNAPSHOT_EXPIRED")
    if field == "positions":
        value = [dict(ticker=t, shares=float(h["shares"]), currency=h["currency"],
                      market_value_twd=h["market_value_twd"]) for t, h in verified["holdings"].items()]
    elif field == "cash":
        value = verified["cash_twd"]
    elif field == "nav":
        value = verified["nav"]
    elif field == "transactions":
        value = [dict(date=t["date"].date().isoformat(), kind=t["type"], ticker=t["ticker"],
                      quantity=t["qty"], flow_twd=t["flow"]) for t in tx]
    else:
        raise PermissionError("READ_DENIED")
    return dict(source="portfolio_db/1", date=verified["date"], cutoff_date=verified["cutoff_date"],
                captured_at=verified["captured_at"], field=field, value=value)


class TerminalSession(OwnerSession):
    terminal = True

    def __init__(self, root, owner, key, token):
        self.uid = str(UUID(owner))
        if not re.fullmatch(r"sb_publishable_[\w-]+", key) or not re.fullmatch(r"[\w-]+\.[\w-]+\.[\w-]+", token):
            raise ValueError("INVALID_CREDENTIAL_FORMAT")
        self.headers = {"apikey": key, "Authorization": "Bearer " + token}
        super().__init__(root, "pt-1-" + sha256(self.uid.encode()).hexdigest()[:24])

    def _get(self, path, limit):
        conn = HTTPSConnection(HOST, timeout=2)
        try:
            conn.request("GET", path, headers=self.headers)
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError("SOURCE_UNAVAILABLE")
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise ValueError("SOURCE_TOO_LARGE")
            return json.loads(raw)
        finally:
            conn.close()

    def read(self, target, scope):
        field = scope.get("field")
        if field not in SUPPORTED:
            raise PermissionError("READ_DENIED")

        def fetch():
            try:
                user = self._get("/auth/v1/user", 65536)
                if user.get("id") != self.uid or user.get("role") != "authenticated" or user.get("is_anonymous") is not False:
                    raise PermissionError("OWNER_REQUIRED")
                return project(self._get(SOURCE, 16 * 1024 * 1024), field)
            except PermissionError:
                raise
            except (HTTPException, OSError, ImportError, LookupError, AttributeError, TypeError, ValueError,
                    StopIteration, ArithmeticError, RecursionError):
                raise ValueError("SOURCE_UNVERIFIED") from None

        return self.authorized(target, scope, "read", fetch)

    def reply(self, command):
        if command["action"] == "grant" and command["field"] not in SUPPORTED:
            raise PermissionError("UNSUPPORTED_FIELD")
        if command["action"] != "verify":
            return dict(super().reply(command), terminal=list(SUPPORTED))
        keys = {"portfolio", "field", "purpose", "agent"}
        if set(command) != keys | {"action", "id", "target", "expires"} or not isinstance(command["target"], str):
            raise ValueError("INVALID_COMMAND")
        request = {k: command[k] for k in ("portfolio", "id", "expires")}
        grants = self.apply(dict(request, action="list"))
        self.read(command["target"], {k: command[k] for k in keys})
        return dict(ok=True, grants=grants, terminal=list(SUPPORTED), verified=command["target"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if not sys.stdin.isatty():
        raise SystemExit("INTERACTIVE_TERMINAL_REQUIRED")
    try:
        service = TerminalSession(args.directory, os.environ["AGENT_OWNER_UID"],
                                  os.environ["SUPABASE_PUBLISHABLE_KEY"], getpass("Owner access token: "))
    except (KeyError, ValueError):
        raise SystemExit("CHECK_OWNER_CONFIGURATION") from None
    serve(service)
