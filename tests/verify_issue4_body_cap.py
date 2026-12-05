"""REGRESSION (issue 4): request bodies are bounded — an oversized POST is rejected 413
(up front, without buffering it further) and never lands in events/quarantine; normal-sized
events keep working. One event > the whole table would otherwise OOM the process and grow
the DB without limit.
"""
import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app

HUGE = "x" * (2 * 1024 * 1024)  # 2 MiB > the 1 MiB cap — modest size, verdict scales linearly


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "verify.db"))
    db._inited.clear()
    return TestClient(app)


def test_oversized_body_rejected_413_not_stored(client):
    body = {"event_id": "big-1", "node_id": "node-berlin-01", "ts": "2026-12-04T10:00:00Z",
            "kind": "meter", "kw": 11.0, "payload": HUGE}
    r = client.post("/events", json=body)  # known node -> would have been stored whole pre-fix
    assert r.status_code == 413, r.text
    conn = db.connect()
    assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0


def test_oversized_unknown_node_body_rejected_413_not_quarantined(client):
    body = {"event_id": "big-2", "node_id": "node-none", "ts": "bogus-ts",
            "kind": "nope", "kw": 1.0, "payload": HUGE}
    r = client.post("/events", json=body)
    assert r.status_code == 413, r.text
    assert r.json().get("quarantined") is not True  # nothing was kept (a 413 body is {"detail": ...})
    conn = db.connect()
    assert conn.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0] == 0


def test_oversized_garbage_body_rejected_413(client):
    r = client.post("/events", content=b'{"event_id": "big-3", "payload": "' + HUGE.encode() + b'"}',
                    headers={"content-type": "application/json"})
    assert r.status_code == 413, r.text


def test_normal_sized_events_still_ingest_and_quarantine(client):
    ok = client.post("/events", json={"event_id": "ok-1", "node_id": "node-berlin-01",
                                      "ts": "2026-12-04T10:00:00Z", "kind": "meter", "kw": 11.0})
    assert ok.status_code == 200 and ok.json()["duplicate"] is False
    unknown = client.post("/events", json={"event_id": "ok-2", "node_id": "node-none",
                                           "ts": "x", "kind": "nope", "kw": 1.0, "payload": "small"})
    assert unknown.status_code == 200 and unknown.json()["quarantined"] is True
