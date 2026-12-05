# REGRESSION (issue 1): a garbled-but-finite Wh register (1.5e10) must never feed the bill —
# billing beyond the session's wallclock span at any conceivable rate leaves energy_kwh NULL.
import pytest
from fastapi.testclient import TestClient
from freezegun import freeze_time

from app import db
from app.main import app

T0 = "2026-12-04T12:00:00Z"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "test.db"))
    db._inited.clear()  # force (re)init against the temp DB
    return TestClient(app)


def _post(client, eid, ts, kind, kw, txn="tx-g", seq=0, unit="Wh"):
    return client.post("/events", json={
        "event_id": eid, "node_id": "node-berlin-01", "ts": ts, "kind": kind,
        "kw": kw, "txn": txn, "seq": seq, "unit": unit})


def test_garbled_finite_meter_never_bills_poison_value(client):
    with freeze_time(T0):
        assert _post(client, "g1", "2026-12-04T12:00:00Z", "start", 1000.0, seq=0).json()["duplicate"] is False
        assert _post(client, "g2", "2026-12-04T12:00:10Z", "meter", 1500.0, seq=1).json()["duplicate"] is False
        assert _post(client, "g3", "2026-12-04T12:00:20Z", "meter", 1.5e10, seq=2).json()["duplicate"] is False
        assert _post(client, "g4", "2026-12-04T12:00:30Z", "stop", 1600.0, seq=3).json()["duplicate"] is False
        s = next(s for s in client.get("/sessions").json() if s["txn"] == "tx-g")
        assert s["status"] == "closed"
        # 14,999,999 kWh in a 30 s session is physically impossible: energy -> NULL for reconcile, never negative-poisoned
        assert s["energy_kwh"] is None
        assert s["register_reset"] == 1  # the garbled jump is still flagged
