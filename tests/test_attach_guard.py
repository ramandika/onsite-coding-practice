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


def _post(client, eid: str, ts: str, kind: str = "meter", node: str = "node-berlin-01",
          txn: str | None = None, seq: int | None = None, unit: str | None = None,
          kw: float | None = None, offline: bool = False):
    return client.post("/events", json={
        "event_id": eid, "node_id": node, "ts": ts, "kind": kind, "kw": kw, "txn": txn,
        "seq": seq, "unit": unit, "offline": offline})


def _session(client, txn: str) -> dict:
    return next(s for s in client.get("/sessions").json() if s["txn"] == txn)


def test_orphan_does_not_skip_intervening_started_session(client):
    # a txn-less orphan start must not leap past tx-mid (which announced its own txn'd start) to
    # attach to the later start-less tx-y — that would falsify tx-y's first_ts, n_events and meterStart
    with freeze_time(T0):
        _post(client, "or1", "2026-12-04T09:00:00Z", kind="start", unit="Wh", kw=278600)
        _post(client, "or2", "2026-12-04T09:05:00Z", unit="Wh", kw=278700)
        _post(client, "m1", "2026-12-04T10:00:00Z", kind="start", txn="tx-mid", unit="Wh", kw=300000)
        _post(client, "m2", "2026-12-04T10:05:00Z", txn="tx-mid", unit="Wh", kw=301000)
        _post(client, "m3", "2026-12-04T10:10:00Z", kind="stop", txn="tx-mid")
        _post(client, "y1", "2026-12-04T11:00:00Z", txn="tx-y", unit="Wh", kw=308000)
        _post(client, "y2", "2026-12-04T11:05:00Z", txn="tx-y", unit="Wh", kw=308500)
        _post(client, "y3", "2026-12-04T11:10:00Z", kind="stop", txn="tx-y")
        s = _session(client, "tx-y")
        assert s["first_ts"] == "2026-12-04T11:00:00.000000Z"  # the 09:00 orphan never became its start
        assert (s["n_events"], s["n_starts"], s["own_start"]) == (3, 0, 0)
        assert s["energy_kwh"] == pytest.approx(0.5)  # own register delta, not ~29.9 spanning the foreign start


def test_legitimate_offline_prefix_still_attaches(client):
    # no started session intervenes: the txn-less queued rows still belong to the next session (doc §2)
    with freeze_time(T0):
        _post(client, "off1", "2026-12-04T10:00:00Z", kind="start", unit="Wh", kw=50000)
        _post(client, "off2", "2026-12-04T10:05:00Z", unit="Wh", kw=50900)
        _post(client, "off3", "2026-12-04T10:10:00Z", txn="tx-9", unit="Wh", kw=51500)
        _post(client, "off4", "2026-12-04T10:12:00Z", kind="stop", txn="tx-9")
        s = _session(client, "tx-9")
        assert (s["n_events"], s["n_starts"], s["own_start"]) == (4, 1, 0)  # attached start is not its own
        assert s["first_ts"] == "2026-12-04T10:00:00.000000Z"
        assert s["energy_kwh"] == pytest.approx(1.5)


def test_session_with_own_txn_start_reports_own_start(client):
    with freeze_time(T0):
        _post(client, "x1", T0, kind="start", txn="tx-x", unit="Wh", kw=80000)
        _post(client, "x2", "2026-12-04T12:00:10Z", txn="tx-x", unit="Wh", kw=80500)
        assert _session(client, "tx-x")["own_start"] == 1
