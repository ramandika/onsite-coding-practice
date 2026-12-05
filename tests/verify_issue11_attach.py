"""REGRESSION (issue 11): offline-prefix attach is bounded in time — a txn-less prefix older
than 1 h before the target window opens is a DEAD session, not this session's queue, and feeds
the per-node synthetic row (txn '') instead of gluing onto (and billing through) a session that
opens hours later. Gaps are counted over the session's OWN rows only (own_rows = attached marker).
"""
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


def _post(client, eid: str, ts: str, kind: str = "meter", node: str = "node-berlin-01",
          txn: str | None = None, seq: int | None = None, unit: str | None = None,
          kw: float | None = None, offline: bool = False):
    return client.post("/events", json={
        "event_id": eid, "node_id": node, "ts": ts, "kind": kind, "kw": kw, "txn": txn,
        "seq": seq, "unit": unit, "offline": offline})


def test_old_txnless_prefix_never_bills_through_a_future_session(client):
    with freeze_time(T0):
        _post(client, "d1", "2026-12-04T12:00:00Z", kind="start", unit="Wh", kw=1000, seq=0)   # dead offline start
        _post(client, "d2", "2026-12-04T12:05:00Z", unit="Wh", kw=1100, seq=1)                 # dead offline meter
        _post(client, "f1", "2026-12-04T13:00:00Z", unit="Wh", kw=900000)                      # foreign meter (no seq)
        _post(client, "f2", "2026-12-04T13:01:00Z", unit="Wh", kw=950000)                      # foreign meter
        _post(client, "f3", "2026-12-04T13:02:00Z", unit="Wh", kw=910000)                      # foreign meter
        _post(client, "f4", "2026-12-04T13:03:00Z", unit="Wh", kw=930000)                      # foreign meter
        _post(client, "m1", "2026-12-04T14:10:00Z", txn="t2", unit="Wh", kw=5000, seq=5)       # session t2 opens (no start)
        _post(client, "m2", "2026-12-04T14:20:00Z", txn="t2", unit="Wh", kw=5200, seq=6)

        sessions = client.get("/sessions").json()
        s = next(x for x in sessions if x["txn"] == "t2")

        # the 2h10m-old prefix does not attach: t2 bills exactly its own registers (5200-5000 Wh)
        assert s["n_events"] == 2
        assert s["first_ts"] == "2026-12-04T14:10:00.000000Z"
        assert s["energy_kwh"] == pytest.approx(0.2)
        assert s["own_start"] == 0
        # own seq stream 5,6 is contiguous -> no fabricated holes from the prefix's seq stream
        assert s["gaps"] == 0
        assert s["register_reset"] == 0  # foreign register spike no longer trips the flag

        # and the dead/foreign rows stay visible (never dropped): one synthetic txn='' row per node
        orphan_rows = [x for x in sessions if x["txn"] == ""]
        assert len(orphan_rows) == 1
        assert orphan_rows[0]["n_events"] == 6  # d1,d2 + f1..f4 accounted for, not lost
