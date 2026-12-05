"""VERIFY-ONLY (issue 5): concurrent retried session-START under new event_id.

Claim: the natural-key start dedup (app/main.py SELECT-then-INSERT) has no UNIQUE
index in schema.sql backing it, so two concurrent attempts with the same
(node_id, kind='start', ts, txn) but different event_id can both land -> /sessions
reports n_starts=2 and nulls energy_kwh. Sequential retries are covered by
test_production_fixes.py; this probes the concurrent case.
"""
import sqlite3
import threading

from fastapi.testclient import TestClient

from app import db
from app.main import _ingest, app, EventIn

T0 = "2026-12-04T12:00:00Z"
N = 8
EVENT = {"kind": "start", "txn": "tx-race", "unit": "Wh", "kw": 1000}


def _event(eid: str) -> EventIn:
    return EventIn(event_id=eid, node_id="node-berlin-01", ts=T0, kind="start",
                   kw=EVENT["kw"], payload=None, txn=EVENT["txn"], unit=EVENT["unit"])


def test_concurrent_start_retry_dedup(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "race.db"))
    db._inited.clear()  # force schema init + seed on the temp DB
    path = db.db_path()
    db.connect().close()
    for attempt in range(25):
        db._inited.clear()
        c = db.connect()
        c.execute("DELETE FROM events")
        c.execute("DELETE FROM quarantine")
        c.commit()
        c.close()
        barrier = threading.Barrier(N)
        results, errors = {}, []

        def run(i: int) -> None:
            conn = sqlite3.connect(str(path))  # fresh connection per thread, like one request each
            conn.row_factory = sqlite3.Row
            try:
                barrier.wait(timeout=10)
                results[i] = _ingest(conn, _event(f"s-{attempt}-{i}"))
            except Exception as e:  # noqa: BLE001
                errors.append(repr(e))
            finally:
                conn.close()

        threads = [threading.Thread(target=run, args=(i,)) for i in range(N)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not errors, errors

        conn = sqlite3.connect(str(path))
        starts = conn.execute(
            "SELECT event_id FROM events WHERE kind='start' AND txn=? AND ts LIKE '%'",
            (EVENT["txn"],)).fetchall()
        n_events = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        n_quar = conn.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0]
        conn.close()
        if len(starts) > 1:
            break

    db._inited.clear()
    client = TestClient(app)
    rows = client.get("/sessions").json()
    row = next((r for r in rows if r["txn"] == EVENT["txn"]), None)
    print(f"\nlast-attempt start rows={len(starts)} events={n_events} quarantine={n_quar} "
          f"session={row}")
    # VERIFY-ONLY assertions: this line FAILS while the bug is live; PASS once fixed
    assert len(starts) <= 1, f"race landed {len(starts)} start rows: {[tuple(r) for r in starts]}"
    assert row is None or row["n_starts"] <= 1, f"/sessions n_starts={row['n_starts']} energy_kwh={row['energy_kwh']}"
