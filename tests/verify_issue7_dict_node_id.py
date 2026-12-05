# VERIFY-only test for issue 7 (do not fix): dict node_id on the malformed-body obs-quarantine path
import os

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "test.db"))
    db._inited.clear()  # force (re)init against the temp DB
    return TestClient(app)


def test_dict_node_id_malformed_body_acked_and_quarantined(client):
    # event_id OK, but node_id is a dict -> Pydantic rejects it -> obs-quarantine path binds
    # node_id raw into sqlite. Claim: InterfaceError -> 503 instead of the promised 200 ack.
    r = client.post("/events", json={"event_id": "x", "node_id": {"a": 1}, "ts": "2026-12-04T10:00:00Z"})
    print("STATUS:", r.status_code, "BODY:", r.text)
    rows = [tuple(x) for x in db.connect().execute("SELECT event_id, node_id FROM quarantine")]
    print("QUARANTINE ROWS:", rows)
    # contract: 200 + quarantined row (observation kept, never errored)
    assert r.status_code == 200, r.text
    assert len(rows) == 1 and rows[0][0] == "x"
