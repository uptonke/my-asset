import argparse
from base64 import b64encode
from datetime import datetime
import json
from pathlib import Path
from threading import Event, Lock, Thread
from time import time_ns
from zoneinfo import ZoneInfo

from .public_monitor import CALENDAR, INDEX, download, fetch_day
from .public_monitor_reader import inspect_run


class Session:
    def __init__(self, root):
        root.mkdir(parents=True, mode=0o700)
        self.root = root
        self.path = root / "hq.json"
        self.lock = Lock()
        self.current = {"state": "idle", "runId": None, "run": None}
        self.publish()

    def publish(self, snapshot=None):
        with self.lock:
            if snapshot is not None:
                self.current = snapshot
            data = dict(self.current, version="HQ_TWSE_V1", at=time_ns() // 1_000_000)
            pending = self.path.with_suffix(".tmp")
            pending.write_text(json.dumps(data), encoding="utf-8")
            pending.replace(self.path)

    def capture(self, directory, pin, running):
        result = inspect_run(directory, pin, stopped=not running)
        if (result["status"] == "RUNNING") != running:
            raise ValueError("inconsistent producer state")
        run = {"runId": directory.name, "pin": pin}
        for name, key in (("events.jsonl", "events"), ("response.json", "response"), ("brief.md", "brief")):
            path = directory / name
            if path.is_file():
                run[key] = b64encode(path.read_bytes()).decode("ascii")
        self.publish(dict(state="running" if running else "idle", runId=directory.name, run=run))

    def run(self, kind, day, fetch=download):
        source = {"index": INDEX, "calendar": CALENDAR}[kind]
        directory, pin = fetch_day(self.root, source, day, fetch,
                                   on_started=lambda run, digest: self.capture(run, digest, True))
        self.capture(directory, pin, False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    session = Session(args.directory)
    stop = Event()

    def heartbeat():
        while not stop.wait(3):
            session.publish()

    thread = Thread(target=heartbeat, daemon=True)
    thread.start()
    print(session.path)
    try:
        while True:
            command = input("index / calendar [YYYY-MM-DD] / quit > ").split()
            if command == ["quit"]:
                break
            if not command or command[0] not in ("index", "calendar") or len(command) > 2:
                continue
            day = command[1] if len(command) == 2 else datetime.now(ZoneInfo("Asia/Taipei")).date().isoformat()
            session.run(command[0], day)
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        stop.set()
        thread.join()
        session.publish(dict(session.current, state="stopped"))


if __name__ == "__main__":
    main()
