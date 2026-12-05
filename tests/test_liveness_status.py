from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from freezegun import freeze_time

from app import db
from app.main import NODE_HEARTBEAT_S, app

T0 = "2026-12-04T12:00:00Z"
WINDOW_S = 2 * NODE_HEARTBEAT_S  # the "2 missed intervals" liveness window


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "test.db"))
    db._inited.clear()  # force (re)init against the temp DB
    return TestClient(app)


def _post(client, eid: str, ts: str, kind: str = "meter", node: str = "node-berlin-01",
          kw: float | None = None):
    return client.post("/events", json={
        "event_id": eid, "node_id": node, "ts": ts, "kind": kind, "kw": kw})


def _node(client, node_id: str = "node-berlin-01") -> dict:
    return next(n for n in client.get("/nodes").json() if n["node_id"] == node_id)


def test_meter_only_node_is_online_via_any_traffic(client):
    # liveness is ANY received event, not just heartbeats
    with freeze_time(T0) as frozen:
        _post(client, "mv1", T0, kind="meter", kw=11.0)
        frozen.tick(timedelta(seconds=30))
        assert _node(client)["online"] is True


def test_node_without_events_is_offline(client):
    with freeze_time(T0):
        assert _node(client, "node-hamburg-01")["online"] is False


def test_backward_vendor_ts_does_not_hide_fresh_arrival(client):
    # hb2's vendor ts is BEFORE hb1's; liveness reads received_at, so the fresh arrival still counts
    with freeze_time(T0) as frozen:
        _post(client, "hb1", T0, kind="heartbeat")
        frozen.tick(timedelta(seconds=WINDOW_S))
        _post(client, "hb2", "2026-12-04T11:59:55Z", kind="heartbeat")  # clock stepped back
        for _ in range(2):  # at T0+50 and T0+51
            assert _node(client)["online"] is True
            frozen.tick(timedelta(seconds=1))


def test_liveness_exact_window_boundary(client):
    # heartbeat at T0 -> online at exactly T0+WINDOW_S, offline one second later
    with freeze_time(T0) as frozen:
        _post(client, "hb1", T0, kind="heartbeat")
        frozen.tick(timedelta(seconds=WINDOW_S))
        assert _node(client)["online"] is True
        frozen.tick(timedelta(seconds=1))
        assert _node(client)["online"] is False
