import argparse
from contextlib import contextmanager
from datetime import datetime, time
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED

from . import tw_close
from .provider_contract import parse_json
from .public_monitor_reader import read_artifact

FINAL = ("PUBLISHED", "NO_PUBLICATION")


def window(instant, slot):
    local = instant.astimezone(tw_close.TAIPEI)
    if local.time() < {"primary": time(16, 30), "retry": time(18)}[slot]:
        raise ValueError("OUTSIDE_WINDOW")
    return local.date().isoformat()


def decision(receipt):
    if receipt in FINAL:
        return "skip"
    if receipt == "MISSING":
        return "fetch"
    raise ValueError("CHECK_UNCONFIRMED")


def disposition(root, pin, slot):
    status = tw_close.verify(root, pin)
    if status in FINAL:
        return "store"
    manifest = parse_json((root / "manifest.json").read_text())
    run = root / manifest["runs"][-1]["run_id"]
    events = (run / "events.jsonl").read_bytes().splitlines()
    failure = parse_json(events[1].decode())["source_id"] + " " + parse_json(events[2].decode())["reason_code"]
    if slot == "primary":
        print("Deferred until 18:00:", failure)
        return "defer"
    raise ValueError(failure)


def bundle(root, day, pin):
    root = root.resolve()
    status = tw_close.verify(root, pin)
    manifest = read_artifact(root, "manifest.json", pin).decode()
    doc = parse_json(manifest)
    if doc["day"] != day or status not in FINAL:
        raise ValueError("BATCH_NOT_ELIGIBLE")
    report = read_artifact(root, "brief.md", doc["report_sha256"])
    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", manifest)
        archive.writestr("brief.md", report)
        for item in doc["runs"]:
            name = item["run_id"]
            events = read_artifact(root, name + "/events.jsonl", item["sha256"])
            archive.writestr(name + "/events.jsonl", events)
            _, source, end = [parse_json(line.decode()) for line in events.splitlines()]
            for filename, digest in [("response.json", source["response_sha256"]), ("brief.md", end["report_sha256"])]:
                path = name + "/" + filename
                archive.writestr(path, read_artifact(root, path, digest))
    return manifest, report.decode(), buffer.getvalue()


SUPABASE_CA = Path(__file__).resolve().with_name("supabase-prod-ca-2021.crt")
SUPABASE_CA_SHA256 = "700723581420dd1ac98fd7e9ac529f0ef210eadcaf87fc868a3ad7d114c2f3b7"


def ca_bundle():
    body = SUPABASE_CA.read_bytes()
    if sha256(body).hexdigest() != SUPABASE_CA_SHA256:
        raise ValueError("DATABASE_CA_MISMATCH")
    return str(SUPABASE_CA)


@contextmanager
def writer():
    import psycopg

    host = os.environ["AOS_CLOSE_HOST"]
    password = os.environ["AOS_CLOSE_PASSWORD"]
    if not re.fullmatch(r"aws-[0-9]+-[a-z0-9-]+\.pooler\.supabase\.com", host) or not password:
        raise ValueError("DATABASE_CONFIG")
    ca_path = ca_bundle()
    try:
        with psycopg.connect(host=host, port=5432, dbname="postgres", user="aos_close_writer.yrccanqxzrcoknzabifz",
                             password=password, sslmode="verify-full", sslrootcert=ca_path,
                             connect_timeout=10) as conn:
            if conn.execute("select current_user, session_user").fetchone() != ("aos_close_writer", "aos_close_writer"):
                raise ValueError("ROLE_MISMATCH")
            yield conn
    except Exception:
        raise RuntimeError("DATABASE_UNCONFIRMED") from None


def database(day, batch=None):
    with writer() as conn:
        if batch is None:
            return conn.execute("select aos_close.today(%s)", (day,)).fetchone()[0]
        result = conn.execute("select aos_close.store(%s,%s,%s,%s,%s)", (day, *batch)).fetchone()[0]
        if result not in ("STORED", "PRESENT"):
            raise ValueError("STORE_UNCONFIRMED")
        conn.commit()
        return conn.execute("select aos_close.today(%s,%s,%s)",
                            (day, batch[1], sha256(batch[3]).hexdigest())).fetchone()[0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["check", "capture", "store"])
    parser.add_argument("slot", choices=["primary", "retry"])
    args = parser.parse_args()
    root = Path("batch")
    day = window(datetime.now(tw_close.TAIPEI), args.slot)
    if args.step == "check":
        action = decision(database(day))
        output = dict(day=day, action=action)
    else:
        if day != os.environ["MARKET_DAY"]:
            raise ValueError("DAY_CHANGED")
        if args.step == "capture":
            pin = tw_close.capture(root, day)
            output = dict(pin=pin, action=disposition(root, pin, args.slot))
        else:
            pin = os.environ["BATCH_PIN"]
            manifest, report, archive = bundle(root, day, pin)
            receipt = database(day, (manifest, pin, report, archive))
            if receipt != parse_json(manifest)["status"]:
                raise ValueError("READBACK_MISMATCH")
            output = dict(status=receipt, pin=pin)
    print(day, args.slot, output)
    with open(os.environ["GITHUB_OUTPUT"], "a") as target:
        for key, value in output.items():
            print(f"{key}={value}", file=target)


if __name__ == "__main__":
    main()
