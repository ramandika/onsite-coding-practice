import sqlite3

import pytest
from fastapi.testclient import TestClient
from freezegun import freeze_time

from app import db
from app.main import app

T0 = "2026-12-04T12:00:00Z"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "test.db"))
    db._inited.clear()
    return TestClient(app)


def _post(client, eid: str, ts: str, kind: str = "meter", node: str = "node-berlin-01", **extra):
    return client.post("/events", json={"event_id": eid, "node_id": node, "ts": ts, "kind": kind, **extra})


def _session(client, txn: str) -> dict:
    return next(s for s in client.get("/sessions").json() if s["txn"] == txn)


def _node(client) -> dict:
    return next(n for n in client.get("/nodes").json() if n["node_id"] == "node-berlin-01")


def test_conflicting_start_retry_is_quarantined_not_swallowed(client):
    # same natural key (node/start/ts/txn), new event_id, different meterStart: a correction must be visible
    with freeze_time(T0):
        body = {"kind": "start", "txn": "tx-a", "unit": "Wh"}
        assert _post(client, "s1", T0, kw=1000, **body).json()["duplicate"] is False
        r = _post(client, "s2", T0, kw=2500, **body)
        assert r.json()["conflicting_duplicate"] is True
        assert r.json()["stored"]["energy_wh"] == 1000.0
        assert [e["event_id"] for e in client.get("/events").json()] == ["s1"]
        row = db.connect().execute("SELECT event_id FROM quarantine WHERE event_id = 's2'").fetchone()
        assert tuple(row) == ("s2",)


def test_identical_start_retry_under_new_id_stays_duplicate(client):
    with freeze_time(T0):
        body = {"kind": "start", "txn": "tx-b", "unit": "Wh", "kw": 1000}
        _post(client, "a1", T0, **body)
        assert _post(client, "a2", T0, **body).json()["duplicate"] is True
        assert len(client.get("/events").json()) == 1


def test_txnless_start_collision_surfaces_as_conflict(client):
    # no connectorId on the wire: two same-second txn-less starts cannot both be represented, but neither is silent
    with freeze_time(T0):
        _post(client, "t1", T0, kind="start", unit="Wh", kw=50000)
        r = _post(client, "t2", T0, kind="start", unit="Wh", kw=61000)
        assert r.json()["conflicting_duplicate"] is True
        assert db.connect().execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1
        assert db.connect().execute("SELECT COUNT(*) FROM quarantine").fetchone()[0] == 1


def test_staleness_uses_received_at_not_vendor_ts(client):
    # vendor clock 2 h behind, but the event arrived now: the session is live, not stale
    with freeze_time("2026-12-04T14:00:00Z"):
        _post(client, "m1", "2026-12-04T12:00:00Z", txn="tx-s", kw=11.0)
        assert _node(client)["online"] is True
        assert _session(client, "tx-s")["status"] == "open"
        conn = db.connect()
        conn.execute("UPDATE events SET received_at = '2026-12-04T11:00:00Z' WHERE txn = 'tx-s'")
        conn.commit()
        assert _session(client, "tx-s")["status"] == "stale"  # judged on server receive time


def test_txn_on_heartbeat_does_not_form_or_inflate_a_session(client):
    with freeze_time(T0):
        _post(client, "h1", T0, kind="heartbeat", txn="tx-ghost")
        assert client.get("/sessions").json() == []  # non-transactional kind never becomes a session
        _post(client, "m1", T0, txn="tx-real", kw=11.0)
        _post(client, "h2", T0, kind="heartbeat", txn="tx-real")
        s = _session(client, "tx-real")
        assert (s["n_events"], s["last_ts"]) == (1, "2026-12-04T12:00:00.000000Z")


def test_quarantine_replay_after_node_registration(client):
    with freeze_time(T0):
        body = {"event_id": "late1", "node_id": "node-later-01", "ts": T0, "kind": "meter", "kw": 11.0}
        assert client.post("/events", json=body).json()["unknown_node"] is True
        rows = client.get("/quarantine").json()
        assert [r["event_id"] for r in rows] == ["late1"] and rows[0]["raw"] is not None
        conn = db.connect()
        conn.execute("INSERT INTO nodes VALUES (?, ?, ?, ?, ?)", ("node-later-01", "Later", 50.0, 8.0, T0))
        conn.commit()
        assert client.post("/quarantine/replay").json()["replayed"] == 1
        stored = client.get("/events?node_id=node-later-01").json()
        assert [e["event_id"] for e in stored] == ["late1"]
        assert stored[0]["kw"] == 11.0  # replayed through the normal ingest path


def test_db_busy_returns_503_with_retry_after(client, monkeypatch):
    def boom():
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(db, "connect", boom)
    r = client.post("/events", json={"event_id": "busy", "node_id": "node-berlin-01", "ts": T0, "kind": "meter"})
    assert r.status_code == 503
    assert r.headers["retry-after"] == "5"
