"""One regression test per verified hardening finding (2026-12-05, production-evidence round)."""
import pytest
from fastapi.testclient import TestClient
from freezegun import freeze_time

from app import db
from app.main import app

T0 = "2026-12-05T12:00:00Z"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "test.db"))
    db._inited.clear()  # force (re)init against the temp DB
    return TestClient(app)


def _post(client, eid, ts, kind="meter", txn=None, wh=None, node="node-berlin-01", **extra):
    return client.post("/events", json={
        "event_id": eid, "node_id": node, "ts": ts, "kind": kind,
        "kw": wh, "txn": txn, "unit": "Wh" if wh is not None else None, **extra})


def _row(client, txn, node="node-berlin-01"):
    return next(s for s in client.get("/sessions").json() if s["txn"] == txn and s["node_id"] == node)


def test_vendor_future_clock_cannot_extend_the_billing_bound(client):
    # a garbled register stamped +10 years used to widen the wallclock span and bill at full value;
    # the bound's end is clamped to the server's receive time (last_rx)
    with freeze_time(T0):
        _post(client, "b1", "2026-12-05T10:00:00Z", kind="start", txn="tx", wh=1000)
        _post(client, "b2", "2036-12-05T12:00:00Z", txn="tx", wh=1.5e10)
        assert _row(client, "tx")["energy_kwh"] is None  # pre-fix: 14_999_999.0 billed in full
        # control: a real multi-day offline queue keeps its vendor span — min() only trims the future side
        _post(client, "o1", "2026-12-03T09:00:00Z", kind="start", txn="txoff", wh=1000)
        _post(client, "o2", "2026-12-05T11:00:00Z", txn="txoff", wh=6000)
        assert _row(client, "txoff")["energy_kwh"] == pytest.approx(5.0)


def test_event_id_is_scoped_per_node(client):
    # OCPP 2.0: station ids are unique per station (UUID only recommended); a global PK let node B's
    # fresh events be quarantined forever whenever node A had used the same counter id
    body_a = {"event_id": "X", "node_id": "node-berlin-01", "ts": "2026-12-05T10:00:00Z", "kind": "meter", "kw": 11.0}
    body_b = {"event_id": "X", "node_id": "node-hamburg-01", "ts": "2026-12-05T10:00:00Z", "kind": "meter", "kw": 11.0}
    assert client.post("/events", json=body_a).json()["duplicate"] is False
    assert client.post("/events", json=body_b).json()["duplicate"] is False  # pre-fix: conflicting_duplicate
    assert {e["node_id"] for e in client.get("/events").json()} == {"node-berlin-01", "node-hamburg-01"}
    assert client.post("/events", json=body_a).json()["duplicate"] is True  # same-node retry still dedups
    bad = dict(body_a, kw=99.0)  # same node, same id, different payload: still a vendor bug
    assert client.post("/events", json=bad).json()["conflicting_duplicate"] is True


def test_orphan_stop_never_bills_the_offline_prefix(client):
    # a rebooting node's stray StopTransaction (txn=tx-x, no start) formed a window and captured the
    # real txn-less offline prefix — billed under the stranger txn; now it is a reconcile row only
    with freeze_time(T0):
        _post(client, "off1", "2026-12-05T10:00:00Z", kind="start", wh=50000)
        _post(client, "off2", "2026-12-05T10:05:00Z", wh=50900)
        _post(client, "gb1", "2026-12-05T10:30:00Z", kind="stop", txn="tx-x")
        x = _row(client, "tx-x")
        assert (x["n_events"], x["n_starts"], x["status"]) == (1, 0, "closed")  # pre-fix: (3, 1) billing 0.9 kWh
        assert x["energy_kwh"] is None
        # the prefix stays visible, unbilled, in the synthetic row
        assert _row(client, "")["n_events"] == 2


def test_merged_discarded_streams_have_null_energy(client):
    # two discarded offline streams used to fuse into one billable-looking delta; the synthetic row
    # is a data-quality signal, never a credible kWh (SteVe: unattributed metering is not billable)
    _post(client, "a1", "2026-12-05T10:00:00Z", kind="start", wh=1000)   # discarded session A
    _post(client, "a2", "2026-12-05T10:05:00Z", wh=1500)
    _post(client, "m1", "2026-12-05T14:00:00Z", wh=5000)                 # meters-only, hours later
    _post(client, "m2", "2026-12-05T14:05:00Z", wh=6000)
    row = _row(client, "")
    assert (row["n_starts"], row["n_events"]) == (1, 4)
    assert row["energy_kwh"] is None  # pre-fix: 5.0 spanning both streams


def test_negative_start_never_inflates_the_synthetic_row(client):
    # the txn'd branch guards energy_wh >= 0; the synthetic branch did not, so a garbled negative
    # register anchored the bill: 1200 - (-500) = 1.7 kWh
    _post(client, "n1", "2026-12-05T11:00:00Z", kind="start", wh=-500)
    _post(client, "n2", "2026-12-05T11:05:00Z", wh=1200)
    assert _row(client, "")["energy_kwh"] is None  # would be 1.7 without the mirrored guards


def test_quarantine_raw_keeps_unknown_vendor_fields(client):
    # raw must be the vendor's own bytes: a pydantic re-serialization dropped fields our schema
    # doesn't model yet — permanent loss at firmware schema evolution / billing disputes
    body = {"event_id": "u1", "node_id": "node-nowhere", "ts": "2026-12-05T10:00:00Z",
            "kind": "meter", "kw": 1.0, "connectorId": 7, "idTag": "ABC"}
    r = client.post("/events", json=body)
    assert r.json()["unknown_node"] is True
    q = next(x for x in client.get("/quarantine").json() if x["event_id"] == "u1")
    assert '"connectorId"' in q["raw"] and '"idTag"' in q["raw"]  # pre-fix: fields absent
