"""REGRESSION (issue 9): a physically impossible negative Wh register may be stored (vendor
data is kept, accept-first), but it must never anchor session billing: the start fallback is
the non-negative register floor, so the bill reflects real delivery, not (1000 - (-5000)).
"""
from fastapi.testclient import TestClient

from app import db
from app.main import app


def test_negative_wh_register_never_anchors_the_bill(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "verify9.db"))
    db._inited.clear()
    client = TestClient(app)

    def ev(eid, kind, ts, kw, txn=None, **extra):
        body = {"event_id": eid, "node_id": "node-berlin-01", "ts": ts, "kind": kind,
                "kw": kw, "unit": "Wh", **extra}
        if txn is not None:
            body["txn"] = txn
        return client.post("/events", json=body)

    # start carries the negative register as its meterStart; meters climb back to real values
    ev("v9-1", "start", "2026-12-04T10:00:00Z", -5000, txn="v9t", seq=0)
    ev("v9-2", "meter", "2026-12-04T10:01:00Z", 0, txn="v9t", seq=1)
    ev("v9-3", "meter", "2026-12-04T10:02:00Z", 1000, txn="v9t", seq=2)
    s = ev("v9-4", "stop", "2026-12-04T10:03:00Z", None, txn="v9t", seq=3).json()
    assert s["ok"] is True

    # ingest policy: the row is kept (accept-first vendor data), not quarantined
    conn = db.connect()
    rows = conn.execute(
        "SELECT event_id, kw, energy_wh FROM events WHERE event_id LIKE 'v9-%' ORDER BY ts"
    ).fetchall()
    quarn = conn.execute("SELECT COUNT(*) FROM quarantine WHERE event_id LIKE 'v9-%'").fetchone()[0]
    conn.close()
    assert rows[0]["energy_wh"] == -5000.0, rows
    assert quarn == 0, "negative Wh register must NOT be quarantined"

    # billing: impossible meterStart falls back to the non-negative floor -> real delivery 1.0 kWh
    sess = client.get("/sessions").json()
    assert len(sess) == 1
    assert sess[0]["energy_kwh"] == 1.0, sess[0]
    assert sess[0]["register_reset"] == 0  # -5000 -> 0 -> 1000 is a monotone climb, not a reset
