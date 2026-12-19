import sqlite3
from pathlib import Path

MAX_QUEUE = 500


class Storage:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.touch(mode=0o600, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS processed (id TEXT PRIMARY KEY, until REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS sensor_slots (slot INTEGER PRIMARY KEY);
        """)

    def first_receipt(self, id_, expires_at, now):
        with self.db:
            self.db.execute("DELETE FROM processed WHERE until <= ?", (now,))
            result = self.db.execute("INSERT OR IGNORE INTO processed VALUES (?, ?)", (id_, expires_at))
            return result.rowcount == 1

    def close(self):
        self.db.close()
