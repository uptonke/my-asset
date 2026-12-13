"""Private report source identity, no persistent cache or cross-session trust."""
import hashlib
import json
import re

SOURCE_KEYS = ("ledger_data", "history_data", "attribution_benchmark_policy",
               "performance_attribution")
IDENTITY_KEYS = ("report_id", "engine_version", "generated_at",
                 "source_fingerprint", "detail_sha256", "source_sha256")
VERSION = "DB_SOURCE_IDENTITY_V134"


def packet(client, include_source):
    result = client.rpc("db_research_source_v134",
                        {"p_row_id": 1, "p_include_source": include_source}).execute().data
    keys = {"version", "identity"} | ({"source"} if include_source else set())
    if (not isinstance(result, dict) or set(result) != keys
            or result["version"] != VERSION):
        raise ValueError("SOURCE_IDENTITY_PACKET_INVALID")
    ident = result["identity"]
    if (not isinstance(ident, dict) or set(ident) != set(IDENTITY_KEYS)
            or any(not isinstance(ident[k], str) or not ident[k] for k in IDENTITY_KEYS)
            or any(not re.fullmatch(r"[a-f0-9]{64}", ident[k])
                   for k in ("source_fingerprint", "detail_sha256", "source_sha256"))):
        raise ValueError("SOURCE_IDENTITY_INVALID")
    return result


def local_digest(row):
    if not isinstance(row, dict) or any(k not in row for k in SOURCE_KEYS):
        raise ValueError("SOURCE_FIELDS_MISSING")
    return hashlib.sha256(json.dumps({k:row[k] for k in SOURCE_KEYS},
        sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


class SourceSnapshot:
    def __init__(self, client):
        # A token from a separate query cannot authenticate previously fetched
        # bytes. Initial row and token must come from the same SQL statement.
        result = packet(client, True)
        self.row = result["source"]
        self.identity = dict(result["identity"])
        if not isinstance(self.row, dict) or set(self.row) != set(SOURCE_KEYS):
            raise ValueError("SOURCE_FIELDS_MISSING")
        parent = self.row["performance_attribution"]
        manifest = parent["financial_econometrics"]
        expected = dict(report_id=parent["report_id"],
            engine_version=parent["engine_version"], generated_at=parent["generated_at"],
            source_fingerprint=parent["production_diagnostics"]["source_fingerprint"],
            detail_sha256=manifest["detail_sha256"])
        if (any(self.identity[k] != v for k,v in expected.items())
                or manifest["report_id"] != parent["report_id"]
                or parent.get("execution_permission") is not False
                or manifest.get("research_only") is not True
                or manifest.get("execution_permission") is not False):
            raise ValueError("SOURCE_IDENTITY_BINDING_INVALID")
        self._local_digest = local_digest(self.row)

    def matches(self, client, row):
        if local_digest(row) != self._local_digest:
            return False
        return packet(client, False)["identity"] == self.identity

    def compare_full(self, client, row, full_reader):
        # Parity mode always runs both checks; disagreement fails closed.
        light = self.matches(client, row)
        current = full_reader(client)
        full = isinstance(current, dict) and all(k in current and k in row
                    and current[k] == row[k] for k in SOURCE_KEYS)
        if light != full:
            raise ValueError("SOURCE_IDENTITY_PARITY_MISMATCH")
        return light and full
