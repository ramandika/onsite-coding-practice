# REGRESSION (issue 3): the FIRST stop ends the session — a second stop row under a new event_id
# with a later ts must not widen the post-stop exclusion window.
# Residual data-quality limit (documented): a wrong-but-plausible register stamped BEFORE the first
# stop is indistinguishable from real charging and stays in the bill (only magnitude anomalies trip
# the plausibility cap).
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


def _post(client, eid, ts, kind, kw, txn="tx-s", seq=0):
    return client.post("/events", json={
        "event_id": eid, "node_id": "node-berlin-01", "ts": ts, "kind": kind,
        "kw": kw, "txn": txn, "seq": seq, "unit": "Wh"})


def _energy(client, txn):
    s = next(s for s in client.get("/sessions").json() if s["txn"] == txn)
    return s["energy_kwh"], s["status"]


def test_second_stop_never_changes_billed_energy(client):
    # scenario A: register 9999 Wh stamped :07, before the first stop at :10 — stays billed
    # (plausible-looking sample inside the window; documented residual limit)
    with freeze_time(T0):
        _post(client, "a1", "2026-12-04T12:00:00Z", "start", 1000.0, seq=0)
        _post(client, "a2", "2026-12-04T12:00:02Z", "meter", 1500.0, seq=1)
        _post(client, "a3", "2026-12-04T12:00:07Z", "meter", 9999.0, seq=2)
        _post(client, "a4", "2026-12-04T12:00:10Z", "stop", 1600.0, seq=3)
        before = _energy(client, "tx-s")
        assert _post(client, "a5", "2026-12-04T12:00:30Z", "stop", 1600.0, seq=4).status_code == 200
        after = _energy(client, "tx-s")
        assert after[1] == "closed"
        assert before[0] == pytest.approx(8.999)  # in-window sample, billed as-is (residual limit)
        assert after[0] == pytest.approx(before[0])  # the second stop widens NOTHING


def test_widened_window_never_readmits_post_stop_register(client):
    # scenario B (the old widening mechanism): garbled 9999 Wh stamped AFTER the first stop
    with freeze_time(T0):
        _post(client, "b1", "2026-12-04T12:00:00Z", "start", 1000.0, txn="tx-b", seq=0)
        _post(client, "b2", "2026-12-04T12:00:02Z", "meter", 1500.0, txn="tx-b", seq=1)
        _post(client, "b4", "2026-12-04T12:00:10Z", "stop", 1600.0, txn="tx-b", seq=3)
        _post(client, "b3", "2026-12-04T12:00:12Z", "meter", 9999.0, txn="tx-b", seq=2)
        assert _energy(client, "tx-b")[0] == pytest.approx(0.6)  # correctly excluded before
        _post(client, "b6", "2026-12-04T12:00:30Z", "stop", 1600.0, txn="tx-b", seq=6)
        # second stop previously widened stop_ts to :30 and readmitted 9999 (0.6 -> 8.999); first-stop rule holds
        assert _energy(client, "tx-b")[0] == pytest.approx(0.6)
