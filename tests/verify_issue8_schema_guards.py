"""REGRESSION (issue 8): the storage layer pins integrity where it can cheaply —
PRAGMA foreign_keys is ON (REFERENCES is real; no orphan events, no deleting a node
mid-live-event). NaN binds still collapse to NULL by SQLite's own type system — that
quirk is load-bearing for the quarantine dedup index (schema.sql) and documented there.
"""

import sqlite3

import pytest

import app.db


@pytest.fixture()
def conn(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "verify.db"))
    app.db._inited.clear()
    c = app.db.connect()
    yield c
    c.close()


def test_foreign_keys_enforced_after_app_connect(conn):
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_orphan_event_insert_rejected(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO events (event_id, node_id, ts, kind, kw, received_at) "
            "VALUES ('orphan-1', 'node-ghost-99', '2026-01-01T00:00:00Z', 'meter', 7.5, '2026-01-01T00:00:01Z')"
        )


def test_referenced_node_delete_rejected(conn):
    conn.execute(
        "INSERT INTO events (event_id, node_id, ts, kind, kw, received_at) "
        "VALUES ('ref-1', 'node-berlin-01', '2026-01-01T01:00:00Z', 'meter', 5.0, '2026-01-01T01:00:01Z')"
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM nodes WHERE node_id = 'node-berlin-01'")


def test_nan_still_collapses_to_null_documented_quirk(conn):
    # documented schema.sql behavior, relied on by the quarantine unique index — not "fixed"
    conn.execute(
        "INSERT INTO events (event_id, node_id, ts, kind, kw, received_at) "
        "VALUES ('nan-1', 'node-berlin-01', '2026-01-01T02:00:00Z', 'meter', ?, '2026-01-01T02:00:01Z')",
        (float("nan"),),
    )
    typeof_kw, kw_value = conn.execute(
        "SELECT typeof(kw), kw FROM events WHERE event_id = 'nan-1'").fetchone()
    assert typeof_kw == "null" and kw_value is None
