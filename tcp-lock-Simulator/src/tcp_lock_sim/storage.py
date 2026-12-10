import json
import sqlite3
from pathlib import Path

MAX_QUEUE = 500


class Storage:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS cache (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS pending (id TEXT UNIQUE NOT NULL, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS processed (id TEXT PRIMARY KEY, until REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS enrollment (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS sensor_slots (slot INTEGER PRIMARY KEY);
        """)

    def cache(self):
        row = self.db.execute("SELECT body FROM cache WHERE id=1").fetchone()
        if row is None:
            return None
        try:
            return json.loads(row[0])
        except json.JSONDecodeError:
            return {}

    def save_cache(self, body):
        with self.db:
            self.db.execute(
                "INSERT INTO cache VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                (json.dumps(body, ensure_ascii=False),),
            )

    def enqueue(self, row):
        with self.db:
            if self.count() >= MAX_QUEUE:
                return False
            self.db.execute("INSERT INTO pending VALUES (?, ?)", (row["event_id"], json.dumps(row)))
            return True

    def count(self):
        return self.db.execute("SELECT count(*) FROM pending").fetchone()[0]

    def first_batch(self):
        return [
            json.loads(row[0]) for row in self.db.execute("SELECT body FROM pending ORDER BY rowid LIMIT 20")
        ]

    def acknowledged(self, ids):
        with self.db:
            self.db.executemany("DELETE FROM pending WHERE id=?", ((id_,) for id_ in ids))

    def first_receipt(self, id_, expires_at, now):
        with self.db:
            self.db.execute("DELETE FROM processed WHERE until <= ?", (now,))
            result = self.db.execute("INSERT OR IGNORE INTO processed VALUES (?, ?)", (id_, expires_at))
            return result.rowcount == 1

    def enrollment(self):
        row = self.db.execute("SELECT body FROM enrollment WHERE id=1").fetchone()
        return json.loads(row[0]) if row else None

    def save_enrollment(self, body, *, save_template=False):
        with self.db:
            if save_template:
                self.db.execute("INSERT INTO sensor_slots VALUES (?)", (body["enrollment"]["fingerprint_id"],))
            self.db.execute(
                "INSERT INTO enrollment VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                (json.dumps(body),),
            )

    def slot_occupied(self, slot):
        return self.db.execute("SELECT 1 FROM sensor_slots WHERE slot=?", (slot,)).fetchone() is not None

    def clear_enrollment(self):
        with self.db:
            self.db.execute("DELETE FROM enrollment WHERE id=1")

    def close(self):
        self.db.close()
