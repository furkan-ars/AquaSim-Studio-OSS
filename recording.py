"""Local, ordered telemetry logs. Replay reads snapshots without re-running physics."""

import csv
from datetime import datetime
import json
import sqlite3
import zlib


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _columns(frame, prefix=""):
    for name, value in frame.items():
        key = prefix + name
        if isinstance(value, dict):
            yield from _columns(value, key + ".")
        elif isinstance(value, list):
            yield key, _json(value)
        elif isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            # Keep user-supplied text from becoming a formula in spreadsheet apps.
            yield key, "'" + value
        else:
            yield key, value


class Recorder:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode = WAL;
            PRAGMA foreign_keys = ON;
            CREATE TABLE IF NOT EXISTS sessions(
                id INTEGER PRIMARY KEY, started TEXT NOT NULL, cfg TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS frames(
                session INTEGER NOT NULL REFERENCES sessions(id),
                seq INTEGER NOT NULL, t REAL NOT NULL, payload BLOB NOT NULL,
                PRIMARY KEY(session, seq)
            ) WITHOUT ROWID;
        """)
        self.active = None

    def start(self, cfg: dict) -> int:
        self.stop()
        started = datetime.now().astimezone().isoformat(timespec="seconds")
        with self.db:
            row = self.db.execute("INSERT INTO sessions(started,cfg) VALUES (?,?)",
                                  (started, _json(cfg)))
        self.active = row.lastrowid
        self._seq = 0
        self._last_commit = float("-inf")
        return self.active

    def append(self, frame: dict):
        if self.active is None:
            return
        payload = zlib.compress(_json(frame).encode(), level=1)
        t = float(frame["t"])
        self.db.execute("INSERT INTO frames VALUES (?,?,?,?)",
                        (self.active, self._seq, t, payload))
        self._seq += 1
        if t - self._last_commit >= 1 or self._seq % 50 == 0:
            self.db.commit()
            self._last_commit = t

    def stop(self):
        if self.active is not None:
            self.db.commit()
            self.active = None

    def sessions(self) -> list[dict]:
        rows = self.db.execute("""
            SELECT s.id, s.started, s.cfg, count(f.seq) AS count,
                   COALESCE(max(f.t) - min(f.t), 0) AS duration
            FROM sessions s LEFT JOIN frames f ON s.id=f.session
            GROUP BY s.id ORDER BY s.id DESC
        """)
        return [dict(row) | {"cfg": json.loads(row["cfg"])} for row in rows]

    def at(self, id: int, seq: int) -> dict:
        row = self.db.execute("SELECT payload FROM frames WHERE session=? AND seq=?",
                              (id, seq)).fetchone()
        if row is None:
            raise IndexError((id, seq))
        return json.loads(zlib.decompress(row[0]))

    def frames(self, id: int):
        for row in self.db.execute(
            "SELECT payload FROM frames WHERE session=? ORDER BY seq", (id,)
        ):
            yield json.loads(zlib.decompress(row[0]))

    def export(self, id: int, path: str):
        # Two streaming passes handle optional fields without buffering a full mission.
        keys = {}
        for frame in self.frames(id):
            keys.update(dict.fromkeys(k for k, _ in _columns(frame)))
        if not keys:
            raise ValueError("Görevde kayıtlı veri yok.")
        with open(path, "w", encoding="utf-8-sig", newline="") as fp:
            writer = csv.DictWriter(fp, fieldnames=list(keys))
            writer.writeheader()
            for frame in self.frames(id):
                writer.writerow(dict(_columns(frame)))

    def close(self):
        self.stop()
        self.db.close()


class AsyncRecorder:
    """Bounded write queue. Only the background thread opens the writer connection."""
    def __init__(self, path):
        import queue
        import threading
        self.reader = Recorder(path)
        self.active = self.error = None
        self._queue = queue.Queue(maxsize=256)
        self._thread = threading.Thread(target=self._write, args=(path,),
                                        name='aquasim-recorder', daemon=True)
        self._thread.start()

    def _write(self, path):
        try:
            writer = Recorder(path)
        except Exception as exc:
            self.error = str(exc)
            return
        while True:
            action, arg, result = self._queue.get()
            try:
                if action == 'append':
                    if self.error is None:
                        writer.append(arg)
                elif action == 'start':
                    result.set_result(writer.start(arg))
                elif action == 'stop':
                    writer.stop()
                    result.set_result(None)
                else:
                    writer.close()
                    result.set_result(None)
                    return
            except Exception as exc:
                self.error = str(exc)
                if result:
                    result.set_exception(exc)
                if action == 'close':
                    return

    def _sync(self, action, arg=None):
        from concurrent.futures import Future
        result = Future()
        self._queue.put((action, arg, result), timeout=5)
        return result.result(timeout=10)

    def start(self, cfg):
        self.active = self._sync('start', cfg)
        return self.active

    def append(self, frame):
        import queue
        if self.active is None or self.error:
            return
        try:
            # UI frames are freshly decoded immutable snapshots.
            self._queue.put_nowait(('append', frame, None))
        except queue.Full:
            self.error = 'Kayıt kuyruğu doldu. Disk yazma hızını kontrol edin.'

    def stop(self):
        if self.active is not None:
            self.active = None
            self._sync('stop')

    def sessions(self):
        return self.reader.sessions()

    def at(self, id, seq):
        return self.reader.at(id, seq)

    def export(self, id, path):
        self.reader.export(id, path)

    def close(self):
        if self._thread.is_alive():
            self._sync('close')
            self._thread.join()
        self.reader.close()
