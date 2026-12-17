"""Transactional, append-only production evidence. Raw bodies are SQLite BLOBs."""
from hashlib import sha256
import json
import sqlite3
from pathlib import Path

from src.evaluation.step17_smoke import require


def pack(value):
    """Use one deterministic encoding for hashes and JSON records."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False
    ).encode()


def fingerprint(previous, meta, body):
    """Chain metadata and unmodified body bytes, including their boundaries."""
    return sha256(previous + sha256(meta).digest() + sha256(body).digest()).digest()


class Store:
    """One writer, protected externally by the run lock. Each append is a full transaction."""

    def __init__(self, path: Path, *, existing=False):
        """Initialize a new store or recover SQLite's interrupted transaction."""
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA fullfsync=ON")
        if existing:
            try:
                require(self.db.execute("SELECT count(*) FROM events").fetchone()[0] > 0, "empty_store")
            except BaseException:
                self.db.close()
                raise
        else:
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, meta BLOB, body BLOB, hash BLOB)"
            )
            self.db.execute("CREATE TABLE IF NOT EXISTS head(n INTEGER, hash BLOB)")
        self.n = 0
        self.tail = b""

    def verify(self):
        """Check the entire chain, including the durable high-water mark."""
        require(self.db.execute("PRAGMA quick_check").fetchall() == [("ok",)], "database_corruption")
        for seq, meta, body, h in self.db.execute("SELECT * FROM events ORDER BY seq"):
            require(seq == self.n + 1 and fingerprint(self.tail, meta, body) == h, "event_integrity")
            self.n, self.tail = seq, h
            yield seq, json.loads(meta), body
        require(
            self.db.execute("SELECT * FROM head").fetchall()
            == ([(self.n, self.tail)] if self.n else []),
            "event_tail",
        )

    def recheck(self):
        """Check all persisted events again before sealing native tables."""
        expected = (self.n, self.tail)
        self.n, self.tail = 0, b""
        for _ in self.verify():
            pass
        require(expected == (self.n, self.tail), "event_drift")

    def append(self, kind, key, data, body=b""):
        """Commit the evidence and updated chain head together before returning."""
        meta = pack(dict(kind=kind, key=key, data=data))
        h = fingerprint(self.tail, meta, body)
        with self.db:
            self.db.execute("INSERT INTO events VALUES(?,?,?,?)", (self.n + 1, meta, body, h))
            self.db.execute("DELETE FROM head")
            self.db.execute("INSERT INTO head VALUES(?,?)", (self.n + 1, h))
        self.tail = h
        self.n += 1
        return self.n

    def get(self, seq):
        """Read a previously verified record without retaining corpus bodies in memory."""
        meta, body = self.db.execute("SELECT meta,body FROM events WHERE seq=?", (seq,)).fetchone()
        return json.loads(meta)["data"], body
