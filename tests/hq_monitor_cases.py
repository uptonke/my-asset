from tempfile import TemporaryDirectory
from pathlib import Path
import json
from aos.hq_monitor import Session
from aos.public_monitor import sample
with TemporaryDirectory() as directory:
    session = Session(Path(directory) / 'office')
    snapshots = [json.loads(session.path.read_text())]
    def fetch(url):
        snapshots.append(json.loads(session.path.read_text()))
        return 200, sample('published')[2]
    session.run('index', '2025-01-02', fetch)
    snapshots.append(json.loads(session.path.read_text()))
    print(json.dumps(snapshots))
