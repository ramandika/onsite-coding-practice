# REGRESSION (issue 2): a stop stamped BEFORE its start (node clock jumped backward) must not
# produce a negative bill. The inverted window filters nothing, so real registers return to the math.
import pytest
from fastapi.testclient import TestClient
from freezegun import freeze_time

from app import db
from app.main import app

T0 = "2026-12-04T10:00:00Z"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "test.db"))
    db._inited.clear()  # force (re)init against the temp DB
    return TestClient(app)


def _post(client, eid, ts, kind, kw, txn="tx-neg", seq=0, unit="Wh"):
    return client.post("/events", json={
        "event_id": eid, "node_id": "node-berlin-01", "ts": ts, "kind": kind,
        "kw": kw, "txn": txn, "seq": seq, "unit": unit})


def test_stop_before_start_never_yields_negative_energy(client):
    with freeze_time(T0):
        # delivery order as triggered: stop first, then start, then a post-stop meter sample
        assert _post(client, "n1", "2026-12-04T09:59:00Z", "stop", 1000.0, seq=2).json()["duplicate"] is False
        assert _post(client, "n2", T0, "start", 90000.0, seq=0).json()["duplicate"] is False
        assert _post(client, "n3", "2026-12-04T10:00:05Z", "meter", 90050.0, seq=1).json()["duplicate"] is False

    s = next(s for s in client.get("/sessions").json() if s["txn"] == "tx-neg")
    assert s["status"] == "closed"
    # real delivery: 90050 - 90000 = 0.05 kWh (stop's own 1000 Wh register is below the start and never anchors)
    assert s["energy_kwh"] == pytest.approx(0.05)
    assert s["register_reset"] == 0
