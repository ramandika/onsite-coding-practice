import os
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "test.db"))
    db._inited.clear()  # force (re)init against the temp DB
    return TestClient(app)


def _event(eid: str, node: str = "node-berlin-01") -> dict:
    return {"event_id": eid, "node_id": node, "ts": "2026-12-04T10:00:00Z", "kind": "meter", "kw": 11.0}


def _post(client, eid: str, ts: str, kw: float = 11.0, node: str = "node-berlin-01", **extra: object):
    body = {"event_id": eid, "node_id": node, "ts": ts, "kind": "meter", "kw": kw, **extra}
    return client.post("/events", json=body)


def _berlin(client) -> dict:
    return next(n for n in client.get("/nodes").json() if n["node_id"] == "node-berlin-01")


def test_nodes_seeded(client):
    nodes = client.get("/nodes").json()
    assert len(nodes) == 10
    berlin = next(n for n in nodes if n["node_id"] == "node-berlin-01")
    assert berlin["lat"] == pytest.approx(52.5251)
    assert berlin["last_ts"] is None  # no events yet
    assert berlin["online"] is False and berlin["skew_s"] is None  # nothing heard ever: offline, no skew


def test_ingest_idempotent(client):
    assert client.post("/events", json=_event("e1")).json()["duplicate"] is False
    assert client.post("/events", json=_event("e1")).json()["duplicate"] is True
    assert client.get("/events?node_id=node-berlin-01").json()[0]["event_id"] == "e1"
    assert len(client.get("/events").json()) == 1  # duplicate was not stored twice


def test_conflicting_duplicate_quarantined(client):
    client.post("/events", json=_event("e3"))
    bad = _event("e3")
    bad["kw"] = 99.0  # same event_id, different payload = vendor bug
    r = client.post("/events", json=bad).json()
    assert r["conflicting_duplicate"] is True
    assert r["stored"]["kw"] == 11.0  # stored event untouched
    assert len(client.get("/events").json()) == 1  # conflicting body was NOT stored as an event
    conn = db.connect()
    rows = conn.execute("SELECT event_id, kw FROM quarantine ORDER BY rowid").fetchall()
    assert [tuple(r) for r in rows] == [("e3", 99.0)]  # observation kept, not silently dropped


def test_unknown_node_quarantined(client):
    # doc §4: an unverifiable addressee is acked + kept, never errored — 404 would make the sender retry, then the event vanishes
    r = client.post("/events", json=_event("e2", node="node-nowhere"))
    assert r.status_code == 200
    assert r.json()["quarantined"] is True and r.json()["unknown_node"] is True
    assert client.get("/events").json() == []  # never stored as an event
    conn = db.connect()
    row = conn.execute("SELECT event_id, node_id FROM quarantine WHERE event_id = 'e2'").fetchone()
    assert tuple(row) == ("e2", "node-nowhere")  # observation kept, not silently dropped


def test_bad_kind_quarantined(client):
    body = _event("k1")
    body["kind"] = "METER"
    assert client.post("/events", json=body).json()["duplicate"] is False  # case/whitespace is normalized, not rejected
    bad = _event("k2")
    bad["kind"] = "vibe"
    r = client.post("/events", json=bad)
    assert r.status_code == 200 and r.json()["quarantined"] is True
    assert [e["event_id"] for e in client.get("/events").json()] == ["k1"]  # off-enum kind never becomes an event
    row = db.connect().execute("SELECT kind FROM quarantine WHERE event_id = 'k2'").fetchone()
    assert tuple(row) == ("vibe",)


def test_non_numeric_kw_quarantined(client):
    body = _event("kw1")
    body["kw"] = "11.0"  # pydantic would coerce this silently if left lax
    r = client.post("/events", json=body)
    assert r.status_code == 200 and r.json()["quarantined"] is True
    body = _event("kw2")
    body["kw"] = True
    assert client.post("/events", json=body).json()["quarantined"] is True
    assert client.get("/events").json() == []
    row = db.connect().execute("SELECT event_id, kw FROM quarantine WHERE event_id = 'kw1'").fetchone()
    assert tuple(row) == ("kw1", None)  # unusable kw dropped, observation kept


def test_future_ts_accepted_and_skew_visible(client):
    # doc §2: accept events regardless of age — a skewed-forward event is a signal, not a rejection
    _post(client, "past", "2026-12-04T10:00:00Z")
    future = (datetime.now(timezone.utc) + timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = _post(client, "future", future)
    assert r.status_code == 200 and r.json()["duplicate"] is False
    b = _berlin(client)
    assert b["last_ts"] == datetime.fromisoformat(future).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    assert b["skew_s"] > 0  # skew is a signal on /nodes, not a rejection


def test_latest_event_per_node(client):
    client.post("/events", json=_event("old"))
    newer = _event("new")
    newer["ts"] = "2026-12-04T10:00:01Z"
    client.post("/events", json=newer)
    assert _berlin(client)["last_ts"] == "2026-12-04T10:00:01.000000Z"  # canonical fixed-width form


def test_ordering_mixed_formats(client):
    # a +02:00 offset and a sub-second event must not misorder the lexicographic TEXT sort
    _post(client, "o1", "2026-12-04T12:00:00+02:00", kw=5.0)     # == 10:00:00Z
    _post(client, "o3", "2026-12-04T10:00:00.500Z", kw=22.0)
    _post(client, "o2", "2026-12-04T10:00:30Z", kw=9.0)
    assert _berlin(client)["last_ts"] == "2026-12-04T10:00:30.000000Z"
    assert [e["event_id"] for e in client.get("/events?node_id=node-berlin-01").json()] == ["o2", "o3", "o1"]


def test_out_of_order_arrival(client):
    _post(client, "newer", "2026-12-04T10:00:02Z")
    _post(client, "older", "2026-12-04T10:00:01Z")  # arrives last — must not win
    assert _berlin(client)["last_ts"] == "2026-12-04T10:00:02.000000Z"
    assert client.get("/events").json()[0]["event_id"] == "newer"


def test_equal_ts_latest_arrival_wins(client):
    _post(client, "t1", "2026-12-04T10:00:05Z", kw=1.0)
    _post(client, "t2", "2026-12-04T10:00:05Z", kw=2.0)
    assert _berlin(client)["last_kw"] == 2.0


def test_nan_kw_retry_stays_duplicate_behaviour(client):
    body = b'{"event_id": "nan", "node_id": "node-berlin-01", "ts": "2026-12-04T10:00:00Z", "kind": "meter", "kw": NaN}'
    r1 = client.post("/events", content=body, headers={"content-type": "application/json"})
    r2 = client.post("/events", content=body, headers={"content-type": "application/json"})  # identical vendor retry
    assert r1.status_code == 200 and r1.json()["quarantined"] is True
    assert r2.json()["quarantined"] is True  # stable across retries, never "conflicting"
    assert len(client.get("/events").json()) == 0
    conn = db.connect()
    assert conn.execute("SELECT COUNT(*) FROM quarantine WHERE event_id = 'nan'").fetchone()[0] == 1  # retry stored once


def test_malformed_ts_quarantined(client):
    r = client.post("/events", json={"event_id": "ts-bad", "node_id": "node-berlin-01", "ts": "yesterday", "kind": "meter"})
    assert r.status_code == 200 and r.json()["quarantined"] is True
    conn = db.connect()
    row = conn.execute("SELECT ts, node_id FROM quarantine WHERE event_id = 'ts-bad'").fetchone()
    assert tuple(row) == ("yesterday", "node-berlin-01")  # raw observation kept for the vendor


def test_malformed_shape_quarantined(client):
    r = client.post("/events", json={"event_id": "shape1", "node_id": "node-berlin-01"})  # missing ts/kind
    assert r.status_code == 200 and r.json()["quarantined"] is True
    # unattributable bodies still get ack + quarantine — redelivery can never fix them, so nothing is dropped (doc §4)
    r = client.post("/events", json={"foo": 1})
    assert r.status_code == 200 and r.json()["quarantined"] is True
    r = client.post("/events", content=b"not json", headers={"content-type": "application/json"})
    assert r.status_code == 200 and r.json()["quarantined"] is True
    conn = db.connect()
    assert conn.execute("SELECT COUNT(*) FROM quarantine WHERE event_id = ''").fetchone()[0] == 2  # raw bytes kept


def test_structured_payload_accepted(client):
    r = client.post("/events", json={"event_id": "pl1", "node_id": "node-berlin-01",
                                     "ts": "2026-12-04T10:00:00Z", "kind": "meter", "kw": 1.0,
                                     "payload": {"samples": [1, 2]}})
    assert r.json()["duplicate"] is False
    assert client.get("/events").json()[0]["payload"] == '{"samples": [1, 2]}'


def test_empty_node_id_filters(client):
    r = client.get("/events", params={"node_id": ""})
    assert r.json() == []  # empty filter must not fall back to "all events"


def test_event_signature_gate(client, monkeypatch):
    import hashlib
    import hmac
    import json  # local imports: only this file's signature test needs them

    body = json.dumps(_event("sig1")).encode()
    sig = hmac.new(b"s3cret", body, hashlib.sha512).hexdigest()
    monkeypatch.setenv("QWELLO_EVENT_SECRET", "s3cret")
    ok = client.post("/events", content=body,
                     headers={"content-type": "application/json", "X-Event-Signature": sig})  # hex of HMAC-SHA512 over raw bytes
    assert ok.status_code == 200 and ok.json()["duplicate"] is False
    assert client.get("/events").json()[0]["event_id"] == "sig1"  # authentic body reached ingest
    for provided in ("0" * 128, None):  # tampered and missing signatures are rejected, nothing stored
        headers = {"content-type": "application/json"}
        if provided is not None:
            headers["X-Event-Signature"] = provided
        assert client.post("/events", content=body, headers=headers).status_code == 401
    assert [e["event_id"] for e in client.get("/events").json()] == ["sig1"]


def test_zero_and_negative_kw_stored(client):
    # only non-finite kw is a vendor bug: 0 and negative are legitimate readings
    for i, (eid, kw) in enumerate((("z0", 0.0), ("z1", -2.0))):
        r = _post(client, eid, f"2026-12-04T10:00:0{i}Z", kw=kw)
        assert r.json()["duplicate"] is False
    stored = {e["event_id"]: e["kw"] for e in client.get("/events").json()}
    assert stored == {"z0": 0.0, "z1": -2.0}


def test_non_finite_kw_quarantined(client):
    body = b'{"event_id": "inf1", "node_id": "node-berlin-01", "ts": "2026-12-04T10:00:00Z", "kind": "meter", "kw": Infinity}'
    r = client.post("/events", content=body, headers={"content-type": "application/json"})
    assert r.status_code == 200 and r.json()["quarantined"] is True
    assert client.get("/events").json() == []
