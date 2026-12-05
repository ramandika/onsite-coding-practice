"""One regression test per verified review finding (2026-12-04)."""
import sys

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app

sys.path.insert(0, "scripts")  # the simulator is a script, not a package
import sim_nodes  # noqa: E402

T = "2026-12-04T{}:00Z"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "test.db"))
    db._inited.clear()  # force (re)init against the temp DB
    return TestClient(app)


def _post(client, eid, ts, kind="meter", node="node-berlin-01", txn=None, unit=None, kw=None):
    return client.post("/events", json={
        "event_id": eid, "node_id": node, "ts": T.format(ts), "kind": kind,
        "kw": kw, "txn": txn, "unit": unit})


def _row(client, txn, node="node-berlin-01"):
    return next(s for s in client.get("/sessions").json() if s["txn"] == txn and s["node_id"] == node)


def test_lone_txnless_meter_does_not_attach_to_the_next_session(client):
    for args in [("a1", "10:00", "start", "SA", 100000), ("a2", "10:05", "meter", "SA", 100500), ("a3", "10:10", "stop", "SA", None),
                 ("o1", "10:15", "meter", None, 500), ("b1", "10:20", "meter", "SB", 300000), ("b2", "10:30", "meter", "SB", 300500)]:
        eid, ts, kind, txn, wh = args
        _post(client, eid, ts, kind, txn=txn, unit="Wh", kw=wh)
    sb = _row(client, "SB")
    assert (sb["first_ts"], sb["n_events"], sb["energy_kwh"]) == ("2026-12-04T10:20:00.000000Z", 2, 0.5)


def test_legitimate_offline_prefix_still_attaches_after_a_closed_session(client):
    for args in [("a1", "10:00", "start", "SA", 100000), ("a2", "10:05", "meter", "SA", 100500), ("a3", "10:10", "stop", "SA", None),
                 ("p1", "11:20", "start", None, 1000), ("p2", "11:25", "meter", None, 1500), ("b1", "11:30", "meter", "SB", 3000)]:
        eid, ts, kind, txn, wh = args
        _post(client, eid, ts, kind, txn=txn, unit="Wh", kw=wh)
    assert (_row(client, "SB")["n_events"], _row(client, "SB")["energy_kwh"]) == (3, 2.0)


def test_unattached_txnless_events_are_listed_as_a_synthetic_row(client):
    _post(client, "b1", "10:00", "start", unit="Wh", kw=1000)
    _post(client, "b2", "10:05", unit="Wh", kw=1500)
    row = _row(client, "")
    # energy stays NULL: the row is a reconcile signal, not billable energy (registers span
    # unrelated discarded streams; see test_hardening_2026_12_05.py)
    assert (row["n_starts"], row["energy_kwh"]) == (1, None)


def test_txnless_stop_does_not_close_the_next_session(client):
    _post(client, "f0", "12:00", "stop")
    _post(client, "f1", "12:10", txn="qTx", unit="W", kw=10000)
    _post(client, "f2", "12:20", txn="qTx", unit="W", kw=10000)
    assert (_row(client, "qTx")["status"], _row(client, "qTx")["n_events"]) == ("open", 2)


def test_register_sample_after_the_stop_is_ignored_but_meterstop_is_kept(client):
    _post(client, "s1", "11:00", "start", txn="tx", unit="Wh", kw=1000)
    _post(client, "s2", "11:15", txn="tx", unit="Wh", kw=1100)
    _post(client, "s3", "11:30", "stop", txn="tx", unit="Wh", kw=1950)  # StopTransaction.meterStop
    _post(client, "s4", "11:31", txn="tx", unit="Wh", kw=2000)
    assert _row(client, "tx")["energy_kwh"] == pytest.approx(0.95)


def test_mid_session_register_reset_is_flagged(client):
    for eid, ts, wh in [("s1", "11:00", 1000), ("s2", "11:01", 1500), ("s3", "11:02", 100), ("s4", "11:03", 400)]:
        _post(client, eid, ts, "start" if eid == "s1" else "meter", txn="dup", unit="Wh", kw=wh)
    _post(client, "s5", "11:04", "stop", txn="dup")
    assert (_row(client, "dup")["register_reset"], _row(client, "dup")["energy_kwh"]) == (1, 0.5)


def test_register_without_reset_is_not_flagged(client):
    _post(client, "s1", "11:00", "start", txn="tx", unit="Wh", kw=1000)
    _post(client, "s2", "11:01", txn="tx", unit="Wh", kw=1500)
    assert _row(client, "tx")["register_reset"] == 0


def test_reused_txn_does_not_report_a_merged_energy(client):
    for eid, ts, kind, wh in [("a1", "10:00", "start", 1000), ("a2", "10:05", "meter", 2000), ("a3", "10:10", "stop", None),
                              ("b1", "11:00", "start", 100000), ("b2", "11:05", "meter", 101000), ("b3", "11:10", "stop", None)]:
        _post(client, eid, ts, kind, txn="dup", unit="Wh" if wh else None, kw=wh)
    row = _row(client, "dup")
    assert (row["n_starts"], row["energy_kwh"]) == (2, None)


def test_blank_txn_means_no_txn(client):
    _post(client, "p1", "10:00", "start", txn="", unit="Wh", kw=1000)
    _post(client, "p2", "10:05", txn="", unit="Wh", kw=1500)
    _post(client, "b1", "11:00", txn="SB", unit="Wh", kw=3000)
    _post(client, "b2", "11:05", txn="SB", unit="Wh", kw=4000)
    assert _row(client, "SB")["energy_kwh"] == 3.0
    assert _post(client, "p1", "10:00", "start", txn=None, unit="Wh", kw=1000).json()["duplicate"] is True


def test_same_payload_as_dict_or_json_text_is_one_event(client):
    body = {"event_id": "e1", "node_id": "node-berlin-01", "ts": T.format("10:00"), "kind": "meter", "payload": {"a": 1}}
    assert client.post("/events", json=body).json()["duplicate"] is False
    body["payload"] = '{"a":1}'
    assert client.post("/events", json=body).json()["duplicate"] is True
    body["payload"] = '{"a":2}'
    assert client.post("/events", json=body).json()["conflicting_duplicate"] is True


def test_quarantined_traffic_keeps_the_node_online(client):
    _post(client, "q1", "10:00", "vibe")
    node = next(n for n in client.get("/nodes").json() if n["node_id"] == "node-berlin-01")
    assert (node["online"], node["last_ts"]) == (True, None)


def test_valid_json_without_content_type_is_ingested(client):
    r = client.post("/events", content=b'{"event_id":"q1","node_id":"node-berlin-01","ts":"2026-12-04T10:00:00Z","kind":"heartbeat"}')
    assert r.json()["duplicate"] is False


def test_non_utf8_body_is_kept_in_quarantine(client):
    r = client.post("/events", content=b'{"event_id":"\xff\xfe"}', headers={"content-type": "application/json"})
    assert r.status_code == 200
    assert [q["event_id"] for q in client.get("/quarantine").json()] == [""]


def test_huge_integers_are_quarantined_not_a_500(client):
    base = '{"event_id":"%s","node_id":"node-berlin-01","ts":"2026-12-04T10:00:00Z","kind":"meter","%s}'
    for eid, field in [("n1", '"seq":9223372036854775808'), ("n2", '"kw":1' + "0" * 400)]:
        r = client.post("/events", content=(base % (eid, field)).encode(), headers={"content-type": "application/json"})
        assert r.status_code == 200 and r.json()["quarantined"] is True


def test_unsigned_malformed_body_is_rejected_even_with_a_secret(client, monkeypatch):
    import hashlib
    import hmac as hmac_module
    monkeypatch.setenv("QWELLO_EVENT_SECRET", "s3cr3t")
    body = b"not json"
    headers = {"content-type": "application/json"}
    assert client.post("/events", content=body, headers={
        **headers, "X-Event-Signature": hmac_module.new(b"s3cr3t", body, hashlib.sha512).hexdigest()
    }).json() == {"ok": True, "quarantined": True}  # a good signature keeps the quarantine path
    kept = client.get("/quarantine").json()  # the signed malformed body is the only row
    assert client.post("/events", content=body, headers=headers).status_code == 401
    assert client.post("/events", content=b'{"event_id":"\xff\xfe"}', headers=headers).status_code == 401
    assert client.get("/quarantine").json() == kept  # the 401s stored nothing


def test_bad_query_limit_is_a_422_not_a_quarantine_ack(client):
    r = client.get("/events?limit=0")
    assert r.status_code == 422 and r.json()["detail"][0]["loc"] == ["query", "limit"]
    assert client.get("/quarantine").json() == []


def test_replayed_counts_only_rows_that_landed_in_events(client):
    _post(client, "bad", "10:00", "meter", kw="11")  # ts without an offset: quarantined, node exists
    assert client.post("/quarantine/replay").json() == {"replayed": 0}


def test_simulator_buffer_cap_never_empties_the_queue():
    node = sim_nodes.NODES[0]
    meter = {"kind": "meter"}
    stop = {"kind": "stop"}
    sim_nodes.BUFFERED[node] = [meter] * sim_nodes.BUFFER_CAP
    sim_nodes.buffer(node, [stop])
    assert sim_nodes.BUFFERED[node] and sim_nodes.BUFFERED[node][-1] is stop


def test_simulator_stop_carries_the_final_register():
    node = sim_nodes.NODES[0]
    sim_nodes.SESSIONS[node]["active"], sim_nodes.SESSIONS[node]["txn"] = True, "tx"
    (stop,) = sim_nodes.tick_session(node, now=10**9)
    assert (stop["kind"], stop["unit"]) == ("stop", "Wh") and stop["kw"] is not None


def test_simulator_offline_case_attaches_its_prefix(client, monkeypatch):
    monkeypatch.setattr(sim_nodes.random, "randrange", lambda n: 4)
    for ev in sim_nodes.tick_chaos(sim_nodes.NODES[0]):
        assert client.post("/events", json=ev).status_code == 200
    row = next(s for s in client.get("/sessions").json() if s["own_start"] == 0)
    assert (row["n_starts"], row["status"]) == (1, "closed")


def test_simulator_late_meter_case_needs_a_real_txn(monkeypatch):
    monkeypatch.setattr(sim_nodes.random, "randrange", lambda n: 6)
    sim_nodes.SESSIONS[sim_nodes.NODES[0]]["txn"] = None  # a node that has never run a session
    assert sim_nodes.tick_chaos(sim_nodes.NODES[0]) == []
