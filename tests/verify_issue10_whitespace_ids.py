"""REGRESSION (issue 10): whitespace-only ids are not ids. event_id/node_id/ts are stripped
(whitespace-only collapses to "" -> validation fails -> 422-ack-quarantine, never a dedup
collision or masked event), and whitespace-only txn is blank = no txn (no fabricated sessions).
"""
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import db
from app.main import EventIn, app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "test.db"))
    db._inited.clear()
    return TestClient(app)


def _post(client, eid, ts, kind="meter", kw=11.0, node="node-berlin-01", **extra):
    body = {"event_id": eid, "node_id": node, "ts": ts, "kind": kind, "kw": kw, **extra}
    return client.post("/events", json=body)


def test_validation_level_whitespace_ids_rejected_or_stripped():
    with pytest.raises(ValidationError):  # whitespace-only event_id is not an id
        EventIn(event_id=" ", node_id="x", ts="2026-12-04T10:00:00Z", kind="meter")
    with pytest.raises(ValidationError):
        EventIn(event_id="x", node_id=" ", ts="2026-12-04T10:00:00Z", kind="meter")
    ev = EventIn(event_id=" x ", node_id=" x ", ts=" 2026-12-04T10:00:00Z ", kind="meter", txn="  ")
    assert (ev.event_id, ev.node_id, ev.ts) == ("x", "x", "2026-12-04T10:00:00Z")
    assert ev.txn is None  # whitespace-only txn = no txn yet, same as ""


def test_whitespace_event_id_never_masks_a_real_event(client):
    assert _post(client, " ", "2026-12-04T10:00:00Z").status_code == 200  # acked + quarantined
    assert _post(client, " ", "2026-12-04T10:00:01Z", kw=22.0).json()["quarantined"] is True
    # both observations are KEEPable rows (per observation), not a "conflicting duplicate" mask
    q = db.connect().execute("SELECT COUNT(*) FROM quarantine").fetchone()[0]
    assert q == 2
    assert len(client.get("/events").json()) == 0  # and no whitespace event ever entered the table
    ids = {e["payload"] and e["ts"] for e in client.get("/quarantine").json()}
    assert len(ids) == 2  # different ts = different observations, both recorded


def test_whitespace_txn_never_fabricates_two_sessions(client):
    _post(client, "ws-start", "2026-12-04T10:00:00Z", kind="start", txn=" ")
    _post(client, "ws-stop", "2026-12-04T10:01:00Z", kind="stop", txn="  ")
    stored = {e["event_id"]: e["txn"] for e in client.get("/events").json()}
    assert stored == {"ws-start": None, "ws-stop": None}  # both blank -> txn-less, one stream
    sessions = client.get("/sessions").json()
    assert len([s for s in sessions if s["node_id"] == "node-berlin-01"]) == 1  # one synthetic row, no split
