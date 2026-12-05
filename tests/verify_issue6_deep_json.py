"""REGRESSION (issue 6): deeply nested JSON bodies must follow the ack-or-quarantine contract,
never a bare 500. The killer range is the pydantic-core SERIALIZER depth cap (~300-7000):
parse+validate succeed, then model_dump_json fails — deep payload bodies are kept in quarantine
(ack 200), and ~10k-deep bodies that the parser itself rejects are quarantined via the 422 handler.
"""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "verify.db"))
    db._inited.clear()
    # raise_server_exceptions=False mirrors a real uvicorn server: unhandled exceptions become 500
    return TestClient(app, raise_server_exceptions=False)


def _deep_body(depth: int) -> str:
    # raw string concat, not json.dumps: json.dumps would hit RecursionError client-side and
    # hide the server behavior being verified
    inner = '{"a":' * depth + 'null' + '}' * depth
    return ('{"event_id":"deep-%d","node_id":"node-berlin-01","ts":"2026-05-10T10:00:00Z",'
            '"kind":"meter","kw":1.0,"payload":%s}') % (depth, inner)


@pytest.mark.parametrize("depth", [300, 1_000, 4_000, 10_000])
def test_deep_nested_body_never_errors(client, depth):
    res = client.post("/events", content=_deep_body(depth),
                      headers={"Content-Type": "application/json"})
    assert res.status_code == 200, (depth, res.text[:200])
    assert res.json().get("quarantined") is True, res.text[:200]
    with sqlite3.connect(str(_db_path(client))) as conn:
        quarantine = conn.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0]
    assert quarantine >= 1


def _db_path(client):  # the fixture monkeypatches QWELLO_DB; read it back through the app
    from app import db as app_db
    return app_db.db_path()
