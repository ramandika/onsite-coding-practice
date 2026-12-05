import os
import sqlite3
from pathlib import Path

# 10 demo nodes across Germany (Qwello territory: city + a bit of jitter off
# the exact centre so markers don't stack on the map). (node_id, site, lat, lon)
SEED_NODES = [
    ("node-berlin-01",    "Berlin Mitte",    52.5251, 13.4108),
    ("node-hamburg-01",   "Hamburg St. Pauli", 53.5508, 9.9748),
    ("node-muenchen-01",  "München Westend", 48.1399, 11.5598),
    ("node-koeln-01",     "Köln Altstadt",   50.9384, 6.9543),
    ("node-frankfurt-01", "Frankfurt Westend", 50.1106, 8.6789),
    ("node-stuttgart-01", "Stuttgart Mitte", 48.7792, 9.1777),
    ("node-duesseldorf-01", "Düsseldorf Hafen", 51.2259, 6.7659),
    ("node-leipzig-01",   "Leipzig Zentrum", 51.3453, 12.3780),
    ("node-hannover-01",  "Hannover Nordstadt", 52.3810, 9.7449),
    ("node-nuernberg-01", "Nürnberg Altstadt", 49.4543, 11.0733),
]

_inited: set[str] = set()


def db_path() -> str:
    return os.environ.get("QWELLO_DB", "qwello.db")


# shortcut: single worker assumed — init-once flag would race across processes, add a lock if that changes
def connect() -> sqlite3.Connection:
    path = db_path()
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    # vendor reconnect bursts write back-to-back: wait on locks instead of 'database is locked' -> 500 -> sim drops the event
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA journal_mode = WAL")
    # schema.sql's REFERENCES is a no-op without this pragma per connection: broken (orphaned) data
    # must not slip in silently via any write path
    conn.execute("PRAGMA foreign_keys = ON")
    if path not in _inited:
        conn.executescript((Path(__file__).parents[1] / "schema.sql").read_text())
        # idempotent migration for DBs created before the session columns existed (SQLite has no ALTER ... IF NOT EXISTS)
        have = {r[1] for r in conn.execute("PRAGMA table_info(events)")}
        for col, decl in (("txn", "TEXT"), ("seq", "INTEGER"), ("offline", "INTEGER"), ("energy_wh", "REAL")):
            if col not in have:
                conn.execute(f"ALTER TABLE events ADD COLUMN {col} {decl}")
        have_q = {r[1] for r in conn.execute("PRAGMA table_info(quarantine)")}
        if "raw" not in have_q:
            conn.execute("ALTER TABLE quarantine ADD COLUMN raw TEXT")
        registered_at = "1970-01-01T00:00:00Z"
        conn.executemany(
            "INSERT OR IGNORE INTO nodes VALUES (?, ?, ?, ?, ?)",
            [(*n, registered_at) for n in SEED_NODES],
        )
        conn.commit()
        _inited.add(path)
    return conn
