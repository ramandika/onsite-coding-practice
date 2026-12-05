import hashlib
import hmac
import json
from datetime import timedelta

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


def _post(client, eid, ts, kind="meter", node="node-berlin-01", **extra):
    return client.post("/events", json={"event_id": eid, "node_id": node, "ts": ts, "kind": kind, **extra})


def test_duplicate_stop_acked_one_closed_session(client):
    with freeze_time(T0):
        _post(client, "d1", T0, kind="start", txn="tx-d")
        _post(client, "d2", T0, txn="tx-d", kw=11.0)
        _post(client, "d3", "2026-12-04T12:00:10Z", kind="stop", txn="tx-d")
        assert _post(client, "d4", "2026-12-04T12:00:20Z", kind="stop", txn="tx-d").status_code == 200
        sessions = [s for s in client.get("/sessions").json() if s["txn"] == "tx-d"]
        assert len(sessions) == 1 and sessions[0]["status"] == "closed"


def test_late_meter_keeps_session_closed(client):
    with freeze_time(T0):
        _post(client, "l1", T0, kind="start", txn="tx-l")
        _post(client, "l2", "2026-12-04T12:00:10Z", kind="stop", txn="tx-l")
        _post(client, "l3", "2026-12-04T12:00:05Z", txn="tx-l", kw=11.0)  # arrives after the stop
        s = next(s for s in client.get("/sessions").json() if s["txn"] == "tx-l")
        assert (s["status"], s["n_events"]) == ("closed", 3)


def test_same_txn_on_two_nodes_is_two_sessions(client):
    with freeze_time(T0):
        _post(client, "n1", T0, kind="start", txn="tx-shared", node="node-berlin-01")
        _post(client, "n2", T0, kind="start", txn="tx-shared", node="node-hamburg-01")
        sessions = [s for s in client.get("/sessions").json() if s["txn"] == "tx-shared"]
        assert {s["node_id"] for s in sessions} == {"node-berlin-01", "node-hamburg-01"}


def test_signed_but_malformed_body_is_quarantined_not_401(client, monkeypatch):
    monkeypatch.setenv("QWELLO_EVENT_SECRET", "s3cret")
    body = json.dumps({"event_id": "sigbad", "node_id": "node-berlin-01",
                       "ts": T0, "kind": "vibe"}).encode()
    sig = hmac.new(b"s3cret", body, hashlib.sha512).hexdigest()
    r = client.post("/events", content=body, headers={"content-type": "application/json", "X-Event-Signature": sig})
    assert r.status_code == 200 and r.json()["quarantined"] is True


def test_list_payload_stored_and_deduped(client):
    with freeze_time(T0):
        _post(client, "p1", T0, payload=[1, 2, 3])
        assert client.get("/events").json()[0]["payload"] == "[1, 2, 3]"
        assert _post(client, "p1", T0, payload=[1, 2, 3]).json()["duplicate"] is True


def test_conflicting_duplicate_variants_quarantined(client):
    with freeze_time(T0):
        _post(client, "c1", T0, kw=11.0, seq=1, offline=False, payload={"a": 1, "b": 2})
        for i, extra in enumerate(({"seq": 2}, {"offline": True}, {"payload": {"a": 1, "b": 3}})):
            body = {"event_id": "c1", "node_id": "node-berlin-01", "ts": T0, "kind": "meter", "kw": 11.0, **extra}
            assert client.post("/events", json=body).json()["conflicting_duplicate"] is True, i
        # identical dict payload with reordered keys is still the same event
        same = {"event_id": "c1", "node_id": "node-berlin-01", "ts": T0, "kind": "meter",
                "kw": 11.0, "seq": 1, "offline": False, "payload": {"b": 2, "a": 1}}
        assert client.post("/events", json=same).json()["duplicate"] is True


def test_liveness_recovers_after_silence_and_faults_count(client):
    with freeze_time(T0) as frozen:
        _post(client, "hb1", T0, kind="heartbeat")
        assert next(n for n in client.get("/nodes").json() if n["node_id"] == "node-berlin-01")["online"] is True
        frozen.tick(timedelta(seconds=51))
        assert next(n for n in client.get("/nodes").json() if n["node_id"] == "node-berlin-01")["online"] is False
        _post(client, "hb2", "2026-12-04T12:00:51Z", kind="heartbeat")  # fresh arrival brings it back
        assert next(n for n in client.get("/nodes").json() if n["node_id"] == "node-berlin-01")["online"] is True
        _post(client, "f1", "2026-12-04T12:00:52Z", kind="fault", node="node-hamburg-01")
        assert next(n for n in client.get("/nodes").json() if n["node_id"] == "node-hamburg-01")["online"] is True
