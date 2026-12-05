from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from freezegun import freeze_time

from app import db
from app.main import NODE_HEARTBEAT_S, STALE_SESSION_S, app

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


def _berlin(client) -> dict:
    return next(n for n in client.get("/nodes").json() if n["node_id"] == "node-berlin-01")


def test_start_opens_session_like_the_sim_sends_it(client):
    # sim emits kind="start" with a txn (scripts/sim_nodes.py tick_session); it must ingest, not quarantine
    with freeze_time(T0):
        r = _post(client, "st1", T0, kind="start", txn="tx-s", seq=1)
        assert r.json()["duplicate"] is False
        assert client.get("/events").json()[0]["kind"] == "start"
        s = _session(client, "tx-s")
        assert (s["status"], s["n_events"]) == ("open", 1)  # any txn event opens the session


def test_session_lifecycle_open_then_closed(client):
    with freeze_time(T0):
        _post(client, "a1", T0, txn="tx-a", seq=0, kw=11.0)
        _post(client, "a2", "2026-12-04T12:00:10Z", txn="tx-a", seq=1, kw=11.0)
        s = _session(client, "tx-a")  # settlement is read from events: no ingest call needed to see the session
        assert (s["node_id"], s["status"], s["n_events"], s["gaps"]) == ("node-berlin-01", "open", 2, 0)
        assert s["first_ts"] == "2026-12-04T12:00:00.000000Z"
        assert s["last_ts"] == "2026-12-04T12:00:10.000000Z"
        assert s["energy_kwh"] is None  # no Wh samples in this txn
        _post(client, "a3", "2026-12-04T12:00:20Z", kind="stop", txn="tx-a", seq=2)
        s = _session(client, "tx-a")
        assert (s["status"], s["n_events"]) == ("closed", 3)  # stop closes, however late it lands


def test_late_stop_corrects_stale_session(client):
    with freeze_time(T0):
        _post(client, "b1", "2026-12-04T11:00:00Z", txn="tx-b", seq=1, kw=11.0)
    with freeze_time("2026-12-04T14:00:00Z"):
        s = _session(client, "tx-b")
        assert s["status"] == "stale"  # last_ts older than STALE_SESSION_S, no stop yet
        assert s["last_ts"] == "2026-12-04T11:00:00.000000Z"
        _post(client, "b2", "2026-12-04T11:00:10Z", kind="stop", txn="tx-b", seq=2)  # late stop, original ts
        assert _session(client, "tx-b")["status"] == "closed"  # pure query: corrected without any stored state


def test_energy_kwh_from_out_of_order_wh_samples(client):
    with freeze_time(T0):
        _post(client, "w2", "2026-12-04T12:00:20Z", txn="tx-e", unit="Wh", kw=11500)
        _post(client, "w1", "2026-12-04T12:00:00Z", txn="tx-e", unit="Wh", kw=1000)  # lower register arrives later
        s = _session(client, "tx-e")
        assert s["energy_kwh"] == pytest.approx(10.5)  # max-min register delta, never summed samples
        w = next(e for e in client.get("/events?node_id=node-berlin-01").json() if e["event_id"] == "w1")
        assert (w["energy_wh"], w["kw"]) == (1000.0, None)  # Wh rows never carry kw
        _post(client, "w3", "2026-12-04T12:00:30Z", txn="tx-e", unit="Wh", kw=500)  # register reset backwards
        assert _session(client, "tx-e")["energy_kwh"] == pytest.approx(11.0)  # max-min spans the reset delta, never summed
        _post(client, "w9", "2026-12-04T12:00:40Z", txn="tx-f", unit="Wh", kw=500)
        assert _session(client, "tx-f")["energy_kwh"] == pytest.approx(0.0)  # single sample


def test_gap_detection(client):
    with freeze_time(T0):
        for eid, seq in (("g1", 1), ("g2", 2), ("g3", 4)):
            _post(client, eid, T0, txn="tx-g", seq=seq, kw=11.0)
        assert _session(client, "tx-g")["gaps"] == 1  # seq 3 missing
        _post(client, "n1", T0, txn="tx-n")  # txn never announces seq
        assert _session(client, "tx-n")["gaps"] is None


def test_offline_replay_groups_session_with_original_ts(client):
    # offline buffer replays ~30 min behind real time but keeps vendor event timestamps (doc §2)
    with freeze_time("2026-12-04T12:10:00Z"):
        _post(client, "o1", "2026-12-04T11:40:00Z", txn="tx-o", seq=1, kw=11.0, offline=True)
        _post(client, "o2", "2026-12-04T11:40:05Z", kind="stop", txn="tx-o", seq=2, offline=True)
        s = _session(client, "tx-o")
        assert s["first_ts"] == "2026-12-04T11:40:00.000000Z"  # event time, never the (later) arrival time
        assert (s["status"], s["n_events"], s["gaps"]) == ("closed", 2, 0)
        ev = client.get("/events?node_id=node-berlin-01").json()[0]  # ORDER BY ts: o2 latest
        assert (ev["offline"], ev["txn"]) == (1, "tx-o")


def test_liveness_online_then_offline(client):
    with freeze_time(T0) as frozen:
        _post(client, "hb1", T0, kind="heartbeat")
        assert _berlin(client)["online"] is True
        assert _berlin(client)["skew_s"] == pytest.approx(0)  # ingest received the event exactly at vendor ts
        frozen.tick(timedelta(seconds=2 * NODE_HEARTBEAT_S))  # exactly at the 2-missed-intervals boundary
        assert _berlin(client)["online"] is True
        frozen.tick(timedelta(seconds=1))  # one second past it
        assert _berlin(client)["online"] is False  # no new heartbeat: server-side rule, nothing stored changed


def test_skew_negative_when_vendor_clock_behind(client):
    with freeze_time(T0):
        _post(client, "s1", "2026-12-04T11:58:30Z", kw=11.0)  # vendor stamped it 90 s behind server time
        assert _berlin(client)["skew_s"] == pytest.approx(-90)


def test_unit_normalization_and_quarantine(client):
    with freeze_time(T0):
        r = _post(client, "u1", T0, kw=11000, unit="W")
        assert r.json()["duplicate"] is False
        e = client.get("/events?node_id=node-berlin-01").json()[0]
        assert (e["kw"], e["energy_wh"]) == (pytest.approx(11.0), None)  # W -> kW at ingest
        assert _post(client, "u1", T0, kw=11000, unit="W").json()["duplicate"] is True  # same retry after normalizing
        assert _post(client, "u3", "2026-12-04T12:00:02Z", kw=1500, unit="Wh").json()["duplicate"] is False
        e = next(e for e in client.get("/events?node_id=node-berlin-01").json() if e["event_id"] == "u3")
        assert (e["energy_wh"], e["kw"]) == (1500.0, None)
        body = {"event_id": "u2", "node_id": "node-berlin-01", "ts": T0, "kind": "meter", "kw": 7, "unit": "kW"}
        assert client.post("/events", json=body).json()["quarantined"] is True  # unknown unit = unfixable payload
        assert [ev["event_id"] for ev in client.get("/events?node_id=node-berlin-01").json()] == ["u3", "u1"]
        row = db.connect().execute("SELECT kw FROM quarantine WHERE event_id = 'u2'").fetchone()
        assert tuple(row) == (7.0,)  # raw observation kept for the vendor


def test_non_integer_seq_quarantined(client):
    with freeze_time(T0):
        body = {"event_id": "q1", "node_id": "node-berlin-01", "ts": T0, "kind": "meter", "seq": "1"}
        r = client.post("/events", json=body)  # lax coercion would smuggle a string into a numeric column
        assert r.status_code == 200 and r.json()["quarantined"] is True
        assert client.get("/events").json() == []


def test_retried_start_with_new_event_id_opens_no_second_session(client):
    with freeze_time(T0):
        _post(client, "rs1", T0, kind="start", txn="tx-r")
        r = _post(client, "rs2", T0, kind="start", txn="tx-r")  # vendor retry under a NEW event_id
        assert r.json()["duplicate"] is True
        assert r.json()["stored"]["txn"] == "tx-r"  # the old transactionId comes back (doc §4)
        sessions = [s for s in client.get("/sessions").json() if s["txn"] == "tx-r"]
        assert len(sessions) == 1 and sessions[0]["n_events"] == 1  # one session, nothing re-inserted


def test_orphan_stop_acked_and_visible(client):
    with freeze_time(T0):
        r = _post(client, "orphan", T0, kind="stop", txn="tx-orphan")
        assert r.status_code == 200 and r.json()["duplicate"] is False  # acked, not quarantined
        s = _session(client, "tx-orphan")
        assert (s["status"], s["n_events"], s["n_starts"]) == ("closed", 1, 0)  # ack + kept visible for reconcile (doc §4)


def test_two_sessions_same_second_dont_collide(client):
    # natural key includes txn: two connectors starting the same second are distinct transactions,
    # not a retry (retry keeps the same txn; doc §4 natural key)
    with freeze_time(T0):
        _post(client, "p1", T0, kind="start", txn="tx-p")
        r = _post(client, "p2", T0, kind="start", txn="tx-q")
        assert r.json()["duplicate"] is False
        assert (_session(client, "tx-p")["n_events"], _session(client, "tx-q")["n_events"]) == (1, 1)


def test_aborted_offline_session_keeps_out_of_next_session(client):
    # an offline start+meter that never got a txn (vendor "may discard", doc §4) must not glue onto a
    # later session that opened with its own txn'd start — its foreign register would corrupt meterStart
    with freeze_time(T0):
        _post(client, "ab1", "2026-12-04T10:20:00Z", kind="start", unit="Wh", kw=75000, offline=True)
        _post(client, "ab2", "2026-12-04T10:25:00Z", unit="Wh", kw=75500, offline=True)
        _post(client, "t1", "2026-12-04T11:00:00Z", kind="start", txn="tx-t", unit="Wh", kw=70000)
        _post(client, "t2", "2026-12-04T11:05:00Z", txn="tx-t", unit="Wh", kw=72000)
        s = _session(client, "tx-t")
        assert (s["n_events"], s["n_starts"]) == (2, 1)
        assert s["first_ts"] == "2026-12-04T11:00:00.000000Z"
        assert s["energy_kwh"] == pytest.approx(2.0)  # max - own meterStart; foreign 75500 never deflates it


def test_offline_start_without_txn_attaches_to_next_session(client):
    with freeze_time(T0):
        _post(client, "off1", "2026-12-04T10:00:00Z", kind="start", unit="Wh", kw=50000)  # queued offline, no txn id yet
        _post(client, "off2", "2026-12-04T10:05:00Z", unit="Wh", kw=50900)
        _post(client, "off3", "2026-12-04T10:10:00Z", txn="tx-9", unit="Wh", kw=51500)    # reconnect: vendor now has an id
        _post(client, "off4", "2026-12-04T10:12:00Z", kind="stop", txn="tx-9")
        s = _session(client, "tx-9")
        assert (s["n_events"], s["n_starts"]) == (4, 1)  # txn-less start+meter attached (doc §2 offline session shape)
        assert s["first_ts"] == "2026-12-04T10:00:00.000000Z"
        assert s["energy_kwh"] == pytest.approx(1.5)  # max - meterStart from the attached start, not max-min of the txn'd rows


def test_gap_detection_survives_same_second_out_of_order(client):
    with freeze_time(T0):
        _post(client, "c4", T0, txn="tx-c", seq=4)  # arrives first, same second as the rest
        _post(client, "c1", T0, txn="tx-c", seq=1)
        _post(client, "c2", T0, txn="tx-c", seq=2)
        # incremental LAG deltas (-4, 0) would cancel the real gap; the range formula must not
        assert _session(client, "tx-c")["gaps"] == 1


def test_energy_uses_meterstart_from_start_event(client):
    with freeze_time(T0):
        _post(client, "m0", T0, kind="start", txn="tx-m", unit="Wh", kw=9000)  # meterStart register on the start
        _post(client, "m1", "2026-12-04T12:00:10Z", txn="tx-m", unit="Wh", kw=9500)
        _post(client, "m2", "2026-12-04T12:00:20Z", txn="tx-m", unit="Wh", kw=9510)
        # max-min of the rows would bill 10 Wh; the spec bills max - meterStart = 510 Wh (doc §6)
        assert _session(client, "tx-m")["energy_kwh"] == pytest.approx(0.51)
