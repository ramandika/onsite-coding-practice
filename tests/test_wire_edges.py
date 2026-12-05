import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "test.db"))
    db._inited.clear()  # force (re)init against the temp DB
    return TestClient(app)


def _post(client, eid: str, ts: str, kw: float | None = 11.0, node: str = "node-berlin-01", **extra: object):
    body = {"event_id": eid, "node_id": node, "ts": ts, "kind": "meter", "kw": kw, **extra}
    return client.post("/events", json=body)


def test_extreme_offset_ts_quarantined(client):
    # an offset that overflows the UTC conversion is malformed vendor data, not an outage: ack + quarantine, never 500
    for eid, ts in (("edge-max", "9999-12-31T23:59:59-05:00"), ("edge-min", "0001-01-01T00:00:00+02:00")):
        r = _post(client, eid, ts)
        assert r.status_code == 200 and r.json()["quarantined"] is True
    assert client.get("/events").json() == []  # never stored as an event
    conn = db.connect()
    rows = conn.execute("SELECT event_id FROM quarantine ORDER BY rowid").fetchall()
    assert [tuple(r) for r in rows] == [("edge-max",), ("edge-min",)]


def test_year_1_ts_stored_canonical_and_readable(client):
    r = _post(client, "y1", "0001-01-01T00:00:00Z")
    assert r.status_code == 200 and r.json()["duplicate"] is False
    stored = client.get("/events").json()[0]
    assert stored["ts"] == "0001-01-01T00:00:00.000000Z"  # zero-padded 4-digit year, fixed width
    # the skew parser must handle a year-0001 vendor ts without crashing
    berlin = next(n for n in client.get("/nodes").json() if n["node_id"] == "node-berlin-01")
    assert berlin["last_ts"] == "0001-01-01T00:00:00.000000Z"
    assert berlin["skew_s"] < 0  # vendor clock ~two millennia ahead-of/behind us is still just a skew signal


def test_ordering_across_years(client):
    _post(client, "old", "0001-01-01T00:00:00Z", kw=1.0)
    _post(client, "new", "2000-01-01T00:00:00Z", kw=2.0)
    ids = [e["event_id"] for e in client.get("/events").json()]
    assert ids == ["new", "old"]  # DESC TEXT order == time order across the padded years


def test_unit_contract(client):
    r = _post(client, "u-none", "2026-12-04T10:00:00Z", kw=11)  # unit omitted: kw already in kW
    assert r.json()["duplicate"] is False
    r = _post(client, "u-w", "2026-12-04T10:00:01Z", kw=11000, unit="W")  # watts normalized to kW
    assert r.json()["duplicate"] is False
    stored = {e["event_id"]: e for e in client.get("/events").json()}
    assert stored["u-none"]["kw"] == 11.0 and stored["u-none"]["energy_wh"] is None
    assert stored["u-w"]["kw"] == 11.0  # 11000 W -> 11.0 kW
