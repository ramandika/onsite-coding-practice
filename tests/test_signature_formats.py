import base64
import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QWELLO_DB", str(tmp_path / "test.db"))
    db._inited.clear()  # force (re)init against the temp DB
    return TestClient(app)


def _body(eid: str) -> bytes:
    return json.dumps({"event_id": eid, "node_id": "node-berlin-01",
                       "ts": "2026-12-04T10:00:00Z", "kind": "meter", "kw": 11.0}).encode()


def _sig(key: bytes, body: bytes, fmt=lambda d: d.hexdigest()) -> str:
    return fmt(hmac.new(key, body, hashlib.sha512))


B64 = lambda d: base64.b64encode(d.digest()).decode()  # noqa: E731  (digest form for the format matrix)


def _post(client, eid: str, headers: dict) -> object:
    return client.post("/events", content=_body(eid),
                       headers={"content-type": "application/json", **headers})


def test_hex_regression_upper_and_lower(client, monkeypatch):
    # backward compat: the original lowercase-hex X-Event-Signature case still works unchanged
    monkeypatch.setenv("QWELLO_EVENT_SECRET", "s3cret")
    r = _post(client, "hex1", {"X-Event-Signature": _sig(b"s3cret", _body("hex1"))})
    assert r.status_code == 200 and r.json()["duplicate"] is False
    r = _post(client, "hex2", {"X-Event-Signature": _sig(b"s3cret", _body("hex2"), lambda d: d.hexdigest().upper())})
    assert r.status_code == 200 and r.json()["duplicate"] is False
    assert [e["event_id"] for e in client.get("/events").json()] == ["hex2", "hex1"]  # /events lists latest first


def test_base64_signature_with_base64_encoded_secret(client, monkeypatch):
    # vendor supplies the secret base64-encoded: the code must try the decoded bytes as a key
    monkeypatch.setenv("QWELLO_EVENT_SECRET", base64.b64encode(b"s3cret").decode())
    r = _post(client, "b64-1", {"X-HMAC-SHA512-Signature": _sig(b"s3cret", _body("b64-1"), B64)})
    assert r.status_code == 200 and r.json()["duplicate"] is False
    assert client.get("/events").json()[0]["event_id"] == "b64-1"


def test_rotation_list_accepts_old_then_new(client, monkeypatch):
    monkeypatch.setenv("QWELLO_EVENT_SECRET", "old," + base64.b64encode(b"s3cret").decode())
    old = _post(client, "rot-old", {"X-Event-Signature": _sig(b"old", _body("rot-old"))})
    new = _post(client, "rot-new", {"X-HMAC-SHA512-Signature": _sig(b"s3cret", _body("rot-new"), B64)})
    assert old.status_code == 200 and new.status_code == 200  # both rotation secrets remain valid
    assert [e["event_id"] for e in client.get("/events").json()] == ["rot-new", "rot-old"]  # latest first


def test_bad_signature_rejected_401(client, monkeypatch):
    monkeypatch.setenv("QWELLO_EVENT_SECRET", "s3cret")
    tampered = {"X-Event-Signature": _sig(b"s3cret", b'{"event_id": "other"}')}  # valid sig, wrong body
    for eid, headers in (
        ("tampered", tampered),
        ("missing", {}),
        ("wrong-format-1", {"X-HMAC-SHA512-Signature": "zz-not-a-signature"}),
        ("wrong-format-2", {"X-Event-Signature": "0" * 127}),  # odd length: neither hex nor base64
    ):
        r = _post(client, eid, headers)
        assert r.status_code == 401, (eid, r.status_code)
    assert db.connect().execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0  # nothing stored
    assert db.connect().execute("SELECT COUNT(*) FROM quarantine").fetchone()[0] == 0  # and not quarantined either


def test_gate_off_without_secret(client, monkeypatch):
    monkeypatch.delenv("QWELLO_EVENT_SECRET", raising=False)
    r = _post(client, "nosig", {})  # no signature header at all
    assert r.status_code == 200 and r.json()["duplicate"] is False
    assert client.get("/events").json()[0]["event_id"] == "nosig"
