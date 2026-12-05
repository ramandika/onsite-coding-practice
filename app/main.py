import base64
import hashlib
import hmac
import json
import math
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, field_validator
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import db

app = FastAPI(title="qwello-exam")


class EventIn(BaseModel):
    event_id: str = Field(min_length=1)
    node_id: str = Field(min_length=1)
    ts: str = Field(min_length=1)
    kind: str = Field(min_length=1)
    kw: float | None = None
    payload: str | list | dict | None = None  # dict/list accepted and stored as JSON text (accept-first)
    # optional session/transaction wire fields (contract: txn, seq, offline, unit)
    txn: str | None = None
    seq: int | None = None
    offline: bool = False
    unit: str | None = None  # None = kw already in kW as-is; "W" = watts normalized to kW at ingest; "Wh" = cumulative energy register

    @field_validator("kw", mode="before")
    @classmethod
    def _kw_numeric(cls, v: Any) -> Any:
        # lax pydantic coercion would silently accept "11.0"/true — a bad kw is vendor data, never ours to guess
        if v is None:
            return v
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            try:
                float(v)  # an int beyond float range would otherwise overflow later, uncaught, in the quarantine handler
            except OverflowError:
                raise ValueError(f"kw overflows a float: {v!r}")
            return v
        raise ValueError(f"kw is not numeric: {v!r}")

    @field_validator("event_id", "node_id", "ts", mode="before")
    @classmethod
    def _strip_ids(cls, v: Any) -> Any:
        # strip ids: "  " passes min_length=1 otherwise — " " vs "   " would collide dedup keys,
        # split sessions, and mask real events; whitespace-only collapses to "" and fails validation/ingest
        return v.strip() if isinstance(v, str) else v

    @field_validator("txn", mode="before")
    @classmethod
    def _txn_blank(cls, v: Any) -> Any:
        if v == "" or (isinstance(v, str) and not v.strip()):  # blank/whitespace-only = no txn yet ("  " is not a session)
            return None
        return v

    @field_validator("seq", mode="before")
    @classmethod
    def _seq_integer(cls, v: Any) -> Any:
        # 64-bit bound: a bigger int overflows at the SQLite bind with an uncaught OverflowError (500, nothing kept)
        if v is None or (isinstance(v, int) and not isinstance(v, bool) and -2**63 <= v < 2**63):
            return v
        raise ValueError(f"seq is not a 64-bit integer: {v!r}")


_KINDS = frozenset({"start", "meter", "heartbeat", "fault", "stop"})  # what the sim emits (scripts/sim_nodes.py:44-92); schema.sql pins the same set

NODE_HEARTBEAT_S = 25  # sim heartbeat cadence (fixture constant); a node is online iff its last heartbeat is within 2x this ("2 missed intervals", doc §3/§7)
STALE_SESSION_S = 300  # shortcut: fixed staleness threshold; upgrade to per-site heartbeat/charge cadence from real OCPP config when that lands


def _utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ts_canonical(raw: str) -> str:
    # UTC-Z, fixed width (6-digit fractional) so TEXT ORDER BY ts == time order for any vendor format
    dt = datetime.fromisoformat(raw)  # ValueError on garbage -> caller quarantines
    if dt.tzinfo is None:
        raise ValueError(f"ts has no UTC offset: {raw!r}")
    dt = dt.astimezone(timezone.utc)
    # %Y is platform-inconsistent for year < 1000; zero-pad the year so TEXT ts stays fixed-width
    return f"{dt.year:04d}" + dt.strftime("-%m-%dT%H:%M:%S.%fZ")  # accepted regardless of age (doc §2); skew is a signal on /nodes, not a rejection


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/nodes")
def nodes() -> list[dict]:
    # ordering resolved at read: latest event per node = ORDER BY ts, then rowid (vendor retries)
    with db.connect() as conn:  # type: sqlite3.Connection
        rows = conn.execute(
            """
            SELECT n.node_id, n.site, n.lat, n.lon,
                   e.ts AS last_ts, e.kind AS last_kind, e.kw AS last_kw, e.received_at AS last_received_at,
                   hb.ts AS last_heartbeat_ts, hb.received_at AS last_heard_at,
                   (SELECT MAX(received_at) FROM events WHERE node_id = n.node_id) AS last_seen_at,
                   q.q_seen
            FROM nodes n
            -- acked-but-quarantined traffic (bad kind/ts) is server-received too: that node is alive
            LEFT JOIN (SELECT node_id, MAX(seen_at) AS q_seen FROM quarantine GROUP BY node_id) q
                   ON q.node_id = n.node_id
            LEFT JOIN events e ON e.rowid = (
                SELECT rowid FROM events WHERE node_id = n.node_id
                ORDER BY ts DESC, rowid DESC LIMIT 1)
            LEFT JOIN events hb ON hb.rowid = (
                SELECT rowid FROM events WHERE node_id = n.node_id AND kind = 'heartbeat'
                ORDER BY ts DESC, rowid DESC LIMIT 1)
            ORDER BY n.node_id
            """
        )
        now = datetime.now(timezone.utc)
        # cutoff same text width as received_at (seconds, no fraction): mixed widths would
        # shave up to a second of leniency off the boundary
        cutoff = (now - timedelta(seconds=2 * NODE_HEARTBEAT_S)).strftime("%Y-%m-%dT%H:%M:%SZ")
        out = []
        for r in rows:
            d = dict(r)
            d["last_seen_at"] = max(d["last_seen_at"] or "", d.pop("q_seen") or "") or None  # same text width, both UTC-Z seconds
            # canonical fixed-width ts makes the "seen within window" check a plain lexicographic compare
            # liveness = ANY received traffic, judged by server receive time — a skewed vendor clock
            # cannot fake freshness (doc §6 keeps skew and liveness separate; skew_s below is that signal)
            d["online"] = d["last_seen_at"] is not None and d["last_seen_at"] >= cutoff
            # skew_s = vendor ts - server receive time of that event (negative = vendor clock behind; doc §6)
            if d["last_ts"] is not None:
                d["skew_s"] = round((datetime.fromisoformat(d["last_ts"])
                                     - datetime.fromisoformat(d["last_received_at"])).total_seconds(), 3)
            else:
                d["skew_s"] = None
            out.append(d)
        return out


_EVENT_SIGNATURE_HEADERS = ("X-Event-Signature", "X-HMAC-SHA512-Signature")  # doc §5 names the scheme (HMAC-SHA512 over raw body) but no header; ours first, plus the vendor's alias


def _sig_key_variants(secret: str) -> list[bytes]:
    # a vendor may provision the same secret as a plain string or base64-encoded — try both, ignore undecodable
    keys = [secret.encode("utf-8")]
    try:
        keys.append(base64.b64decode(secret, validate=True))
    except ValueError:  # not valid base64: raw bytes only
        pass
    return keys


def _sig_digest_variants(provided: str) -> list[bytes]:
    digests = []
    for decode in (bytes.fromhex, lambda s: base64.b64decode(s, validate=True)):
        try:
            digests.append(decode(provided))
        except ValueError:  # not this encoding
            pass
    return digests


def _signature_ok(request: Request, raw: bytes) -> bool:
    secrets = [s.strip() for s in os.environ.get("QWELLO_EVENT_SECRET", "").split(",") if s.strip()]
    if not secrets:  # shortcut: no signing contract yet, set QWELLO_EVENT_SECRET when the vendor integration lands
        return True
    provided = next((v for h in _EVENT_SIGNATURE_HEADERS if (v := request.headers.get(h))), "")
    return bool(provided) and any(
        hmac.compare_digest(hmac.new(key, raw, hashlib.sha512).digest(), cand)
        for secret in secrets
        for key in _sig_key_variants(secret)
        for cand in _sig_digest_variants(provided)
    )


_MAX_EVENT_BODY = 1024 * 1024  # shortcut: events are small JSON; a bigger body cannot be buffered safely or kept losslessly


async def _verify_event_signature(request: Request) -> None:
    # contract: HMAC-SHA512 over the exact raw body, compared with hmac.compare_digest; accepted headers are
    # X-Event-Signature or X-HMAC-SHA512-Signature; the digest may be lowercase/uppercase hex or base64;
    # QWELLO_EVENT_SECRET is a comma-separated rotation list whose entries are tried as raw UTF-8 bytes and,
    # when they decode, as base64-decoded bytes
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > _MAX_EVENT_BODY:
        # 413, not quarantine: an oversized body cannot be buffered or stored losslessly (the other never-error exception, like 401)
        raise HTTPException(status_code=413, detail="event body too large")
    raw = await request.body()
    request.state.raw_body = raw.decode("utf-8", "replace")  # kept for quarantine: the vendor's own bytes are the evidence, unknown fields survive
    if len(raw) > _MAX_EVENT_BODY:  # the header can lie or be absent; body is fully buffered by now, so this only stops it here
        raise HTTPException(status_code=413, detail="event body too large")
    if not _signature_ok(request, raw):
        # 401, not quarantine: an unauthentic body is not something redelivery can fix (the one exception to never-error)
        raise HTTPException(status_code=401, detail="invalid or missing event signature")


@app.post("/events", dependencies=[Depends(_verify_event_signature)])
def ingest(request: Request, event: EventIn) -> dict:
    conn = db.connect()
    try:
        return _ingest(conn, event, getattr(request.state, "raw_body", None))
    finally:
        conn.close()


def _ingest(conn: sqlite3.Connection, event: EventIn, raw_text: str | None = None) -> dict:
    # raw_text = the request's actual bytes (set by the signature dependency); quarantine rows keep them so
    # vendor fields we don't model yet survive as evidence — re-serialization drops exactly those (replay path
    # passes the stored raw text straight through)
    try:
        serialized = event.model_dump_json()  # kept with any quarantine row, so replay is lossless (unit/txn/energy included)
    except ValueError:
        # pydantic-core's serializer bails on pathological payloads (e.g. nesting ~300-7000 deep) AFTER the
        # parser accepted them: still ack + quarantine per doc §4 — the vendor's retries can never fix this body
        return _quarantine(
            conn, event.event_id, event.node_id, event.ts, event.kind, event.kw, event.payload, raw_text)
    raw = raw_text if raw_text is not None else serialized
    if not conn.execute("SELECT 1 FROM nodes WHERE node_id = ?", (event.node_id,)).fetchone():
        # doc §4: an unverifiable addressee is acked + kept, never errored — 404 makes the sender retry, then the event vanishes
        r = _quarantine(conn, event.event_id, event.node_id, event.ts, event.kind, event.kw, event.payload, raw)
        r["unknown_node"] = True
        return r
    kind = event.kind.strip().lower()  # near-free: retries of "Meter"/" meter " still dedup
    try:
        ts = _ts_canonical(event.ts)
        if kind not in _KINDS:
            raise ValueError(f"unknown event kind: {event.kind!r}")
        if event.kw is not None and not math.isfinite(event.kw):
            raise ValueError(f"kw is not finite: {event.kw}")
        if event.unit is not None and event.unit not in ("W", "Wh"):
            raise ValueError(f"unknown unit (must be W or Wh): {event.unit!r}")
    except (ValueError, OverflowError):  # malformed = vendor bug, not an outage: ack + keep it (redelivery can never fix it)
        return _quarantine(conn, event.event_id, event.node_id, event.ts, event.kind, event.kw, event.payload, raw)
    # normalize BEFORE the natural-key compare so a W/Wh or dict-payload retry still matches its stored row
    received_at = _utcnow()  # never the vendor ts: lag attribution needs both
    payload = event.payload if isinstance(event.payload, str) else json.dumps(event.payload, sort_keys=True)
    payload_key = _payload_key(event.payload)  # comparisons use the canonical form; storage keeps the vendor's text
    # unit semantics: None = kw already in kW as-is; "W" = watts normalized to kW at ingest; "Wh" = cumulative energy register
    kw_stored, energy_wh = event.kw, None
    if event.unit == "Wh":
        kw_stored, energy_wh = None, event.kw
    elif event.unit == "W":
        kw_stored = None if event.kw is None else event.kw / 1000.0
    # doc §4 natural key: a retried StartTransaction under a NEW event_id must not open a second session —
    # return the old transactionId by treating it as a duplicate. Compare key is (node, start, ts, txn):
    # a retry keeps vendor ts AND txn, while a different session/connector has a different txn.
    # Same key + same content = retry; same key + different content = corrected/buggy start -> quarantine, never silent.
    # shortcut: key lacks connectorId/idTag (no 1.6 fields); a same-second txn-less collision surfaces as conflicting_duplicate
    if kind == "start" and not conn.execute(
            "SELECT 1 FROM events WHERE node_id = ? AND event_id = ?", (event.node_id, event.event_id)).fetchone():
        prior = conn.execute(
            "SELECT * FROM events WHERE node_id = ? AND kind = 'start' AND ts = ? AND txn IS ? LIMIT 1",
            (event.node_id, ts, event.txn)).fetchone()
        if prior:
            if (prior["kw"], _payload_key(prior["payload"]), prior["seq"], int(prior["offline"] or 0), prior["energy_wh"]) != (
                    kw_stored, payload_key, event.seq, int(event.offline), energy_wh):
                _quarantine(conn, event.event_id, event.node_id, event.ts, event.kind, event.kw, event.payload, raw)
                return {"ok": True, "conflicting_duplicate": True, "stored": dict(prior)}
            return {"ok": True, "duplicate": True, "stored": dict(prior)}
    insert_sql = """
        INSERT INTO events (event_id, node_id, ts, kind, kw, payload, received_at, txn, seq, offline, energy_wh)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(node_id, event_id) DO NOTHING
        """
    try:
        cur = conn.execute(
            insert_sql,
            (event.event_id, event.node_id, ts, kind, kw_stored, payload, received_at,
             event.txn, event.seq, int(event.offline), energy_wh),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        # the natural-key partial unique indexes decided the race: a concurrent retry landed first.
        # Resolve exactly like the sequential path — one ack, one winner, never 500, never two start rows.
        conn.rollback()
        prior = conn.execute(
            "SELECT * FROM events WHERE node_id = ? AND kind = 'start' AND ts = ? AND txn IS ? LIMIT 1",
            (event.node_id, ts, event.txn)).fetchone()
        if prior is None:
            raise  # not our constraint: re-raise for the 503/db-busy-style handling above
        prior = dict(prior)
        if (prior["kw"], _payload_key(prior["payload"]), prior["seq"], int(prior["offline"] or 0), prior["energy_wh"]) != (
                kw_stored, payload_key, event.seq, int(event.offline), energy_wh):
            _quarantine(conn, event.event_id, event.node_id, event.ts, event.kind, event.kw, event.payload, raw)
            return {"ok": True, "conflicting_duplicate": True, "stored": prior}
        return {"ok": True, "duplicate": True, "stored": prior}
    if cur.rowcount == 0:  # duplicate: same id + different payload = vendor bug, quarantine it
        stored = dict(conn.execute("SELECT * FROM events WHERE node_id = ? AND event_id = ?",
                                   (event.node_id, event.event_id)).fetchone())
        # compare canonical ts/payload so identical retries match (dedup key must survive retry);
        # unit-normalized kw/energy_wh so a "W"/"Wh" retry matches its normalized row
        if (stored["node_id"], stored["ts"], stored["kind"], stored["kw"], _payload_key(stored["payload"]),
                stored["txn"], stored["seq"], int(stored["offline"] or 0), stored["energy_wh"]) != (
                event.node_id, ts, kind, kw_stored, payload_key,
                event.txn, event.seq, int(event.offline), energy_wh):
            _quarantine(conn, event.event_id, event.node_id, event.ts, event.kind, event.kw, payload, raw)
            return {"ok": True, "conflicting_duplicate": True, "stored": stored}
        return {"ok": True, "duplicate": True, "stored": stored}
    return {"ok": True, "duplicate": False, "stored": dict(conn.execute(
        "SELECT * FROM events WHERE node_id = ? AND event_id = ?",
        (event.node_id, event.event_id)).fetchone())}


def _payload_key(p: Any) -> Any:
    # a vendor may resend the same payload as a dict or as its JSON text: both must compare equal to their stored row
    if not isinstance(p, str):
        return json.dumps(p, sort_keys=True)
    try:
        return json.dumps(json.loads(p), sort_keys=True)
    except ValueError:  # not JSON: compare the text itself
        return p


@app.exception_handler(sqlite3.OperationalError)
async def db_busy(request: Request, exc: sqlite3.OperationalError) -> JSONResponse:
    # doc §4 write-failure rule + §3 overload rule: 503 + Retry-After, never a silent timeout —
    # the vendor's redelivery is the queue (a 500 would send the event into the next retry wave)
    return JSONResponse(status_code=503, content={"detail": "database busy, retry"},
                        headers={"Retry-After": "5"})


def _quarantine(conn, event_id, node_id, ts, kind, kw, payload, raw: str | None = None) -> dict:
    # structurally-invalid observations can carry dicts/lists/None in address fields: coerce to text so the
    # observation is kept — a raw bind would raise InterfaceError -> 503, and the vendor would retry this
    # body forever when the contract (doc §4) says ack + quarantine
    node_id, ts, kind = (v if isinstance(v, str) else str(v) if v is not None else ""
                         for v in (node_id, ts, kind))
    if not isinstance(payload, str):
        try:
            payload = json.dumps(payload, default=str, sort_keys=True)
        except (ValueError, RecursionError):  # deep/unserializable payload: keep a text hint...
            try:
                payload = str(payload)
            except RecursionError:
                payload = ""  # pathological nesting beyond repr depth: the address fields still keep it identifiable
    # idx_quarantine_obs dedups identical retries; different payload for the same event_id still lands
    conn.execute(
        """
        INSERT INTO quarantine (event_id, node_id, ts, kind, kw, payload, seen_at, raw)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(event_id, node_id, ts, kind, payload) DO NOTHING
        """,
        (event_id, node_id, ts, kind, kw, payload, _utcnow(), raw),
    )
    conn.commit()
    return {"ok": True, "quarantined": True}


@app.get("/quarantine")
def quarantine(limit: Annotated[int, Query(ge=1, le=500)] = 50) -> list[dict]:
    with db.connect() as conn:  # type: sqlite3.Connection
        return [dict(r) for r in conn.execute(
            "SELECT * FROM quarantine ORDER BY seen_at DESC, rowid DESC LIMIT ?", (limit,))]


@app.post("/quarantine/replay")
def replay_quarantine() -> dict:
    # Unknown-node events are kept raw; once the node is registered, re-run them through ingest (no data loss).
    replayed = 0
    conn = db.connect()
    try:
        for r in conn.execute("SELECT raw FROM quarantine WHERE raw IS NOT NULL").fetchall():
            try:
                event = EventIn.model_validate_json(r["raw"])
            except ValueError:
                continue  # unattributable/malformed body: nothing re-ingestible
            if conn.execute("SELECT 1 FROM nodes WHERE node_id = ?", (event.node_id,)).fetchone():
                replayed += _ingest(conn, event, r["raw"]).get("duplicate") is False  # count only rows that actually landed in events
        return {"replayed": replayed}
    finally:
        conn.close()


def _quarantine_unattributable(conn, raw: bytes) -> None:
    # unattributable: keep the raw bytes under event_id="" (unique index includes payload, so retries dedup)
    text = raw.decode("utf-8", "replace")
    conn.execute(
        "INSERT INTO quarantine (event_id, node_id, ts, kind, kw, payload, seen_at, raw)"
        " VALUES (?, '', '', '', NULL, ?, ?, ?)"
        " ON CONFLICT(event_id, node_id, ts, kind, payload) DO NOTHING",
        ("", text, _utcnow(), text),
    )
    conn.commit()


@app.exception_handler(StarletteHTTPException)
async def quarantine_unparseable(request: Request, exc: StarletteHTTPException) -> Any:
    # non-UTF-8 body: FastAPI's own parser answers 400 before quarantine_malformed can run; keep the bytes instead
    if exc.status_code == 400 and request.url.path == "/events":
        raw = await request.body()
        if not _signature_ok(request, raw):  # unverifiable bytes still cannot enter quarantine
            return JSONResponse(status_code=401, content={"detail": "invalid or missing event signature"})
        try:
            with db.connect() as conn:  # type: sqlite3.Connection
                _quarantine_unattributable(conn, raw)
        except sqlite3.Error as why:
            return JSONResponse(status_code=503, content={"detail": f"quarantine write failed: {why}"},
                                headers={"Retry-After": "5"})
        return JSONResponse({"ok": True, "quarantined": True})
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=getattr(exc, "headers", None))


@app.exception_handler(RequestValidationError)
async def quarantine_malformed(request: Request, exc: RequestValidationError) -> Any:
    if request.method != "POST" or request.url.path != "/events":  # a bad query param is not a vendor body: normal 422
        return await request_validation_exception_handler(request, exc)
    raw = await request.body()
    if not _signature_ok(request, raw):  # a malformed body does not buy a pass around signature verification
        return JSONResponse(status_code=401, content={"detail": "invalid or missing event signature"})
    try:  # missing/wrong content-type: FastAPI never parsed a valid JSON event (doc §5: sent-once vendors never resend)
        with db.connect() as conn:  # type: sqlite3.Connection
            return JSONResponse(_ingest(conn, EventIn.model_validate_json(raw), raw.decode("utf-8", "replace")))
    except ValueError:  # not an event: quarantine it below
        pass
    except sqlite3.Error as why:
        return JSONResponse(status_code=503, content={"detail": f"quarantine write failed: {why}"},
                            headers={"Retry-After": "5"})
    try:
        obs = json.loads(raw)
    except (ValueError, UnicodeDecodeError, RecursionError):  # pathological nesting: keep the raw text instead
        obs = None
    # structurally invalid bodies: ack + quarantine — 422 would be dropped by the vendor after retries,
    # and redelivery can never fix a malformed payload (doc §4), so even unattributable bodies are kept
    try:
        with db.connect() as conn:  # type: sqlite3.Connection
            if isinstance(obs, dict) and isinstance(obs.get("event_id"), str) and obs["event_id"]:
                kw = obs.get("kw")
                try:  # an int beyond float range cannot be bound; the raw body keeps it
                    kw = float(kw) if isinstance(kw, (int, float)) and not isinstance(kw, bool) else None
                except OverflowError:
                    kw = None
                _quarantine(
                    conn,
                    obs["event_id"],
                    obs.get("node_id") or "",
                    obs.get("ts") or "",
                    obs.get("kind") or "",
                    kw,
                    obs.get("payload"),
                    raw.decode("utf-8", "replace"),
                )
            else:
                _quarantine_unattributable(conn, raw)
    except sqlite3.Error as why:
        return JSONResponse(status_code=503, content={"detail": f"quarantine write failed: {why}"},
                            headers={"Retry-After": "5"})
    return JSONResponse({"ok": True, "quarantined": True})


@app.get("/events")
def events(
    node_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> list[dict]:
    where, params = "", []
    if node_id is not None:  # empty ?node_id= must filter, not return everything
        where, params = "WHERE node_id = ?", [node_id]
    with db.connect() as conn:
        rows = conn.execute(
            f"SELECT * FROM events {where} ORDER BY ts DESC, rowid DESC LIMIT {int(limit)}",
            params,
        )
        return [dict(r) for r in rows]


@app.get("/sessions")
def sessions() -> list[dict]:
    # Settlement is a query, not a stored state: sessions are recomputed from events on every read,
    # so a late stop corrects a stale session by itself (doc §7). Ordering key is event ts, never write time.
    cutoff = (datetime.now(timezone.utc) - timedelta(seconds=STALE_SESSION_S)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with db.connect() as conn:
        rows = conn.execute(
            """
            WITH win AS (
                SELECT txn, node_id, MIN(ts) AS first_ts, MAX(ts) AS last_ts
                FROM events WHERE txn IS NOT NULL AND txn != ''
                  AND kind IN ('start', 'meter', 'stop')
                GROUP BY txn, node_id
                -- an orphan stop (no start/meter under its txn) forms no window: per the CSMS contract an
                -- orphan stop is a reconcile record, never an attach target that captures the node's
                -- offline prefix and bills it under a stranger txn
                HAVING SUM(kind != 'stop') > 0
            ),
            -- sessions that announced their own txn'd start already carry meterStart: feeding them a
            -- foreign txn-less queue (an aborted offline session, doc §4 "may discard") can only corrupt
            -- wh_start/first_ts/gaps — money-corruption class. Attach exists for sessions WITHOUT a txn'd start.
            started AS (
                SELECT DISTINCT txn, node_id FROM events
                WHERE txn IS NOT NULL AND txn != '' AND kind = 'start'
            ),
            merged AS (
                SELECT txn, node_id, ts, kind, energy_wh, seq, received_at, 0 AS own_rows
                FROM events WHERE txn IS NOT NULL AND txn != ''
                  AND kind IN ('start', 'meter', 'stop')
                UNION ALL
                -- offline session shape (doc §2): a transactional event queued before the vendor had the
                -- txn id attaches to the next session that opens on the same node (one session per node at a time)
                SELECT (SELECT w.txn FROM win w WHERE w.node_id = e.node_id AND w.first_ts >= e.ts
                        -- attach cap: a txn-less prefix older than 1 h before the window opens is a dead
                        -- session, not this session's offline queue — its registers would corrupt the bill
                        -- (integer epoch seconds: julianday double math breaks on the exact-1h boundary)
                        AND strftime('%s', substr(w.first_ts, 1, 19)) - strftime('%s', substr(e.ts, 1, 19)) <= 3600
                        AND NOT EXISTS (SELECT 1 FROM started s WHERE s.node_id = w.node_id AND s.txn = w.txn)
                        -- shortcut: an orphan txn-less start with NO intervening started session is indistinguishable
                        -- from a legitimate offline prefix; it attaches (own_start = 0) and n_starts flags it for reconcile
                        AND NOT EXISTS (SELECT 1 FROM win w2 JOIN started s2 ON s2.node_id = w2.node_id AND s2.txn = w2.txn
                                        WHERE w2.node_id = e.node_id AND e.ts <= w2.last_ts AND w2.first_ts < w.first_ts)
                        ORDER BY w.first_ts LIMIT 1), e.node_id, e.ts, e.kind, e.energy_wh, e.seq, e.received_at, 1 AS own_rows
                FROM events e WHERE e.txn IS NULL AND e.kind IN ('start','meter')
                  -- a txn-less stop never attaches: doc §2's queued prefix ends with a txn'd stop, so a stray one
                  -- only closes a foreign session; a lone txn-less meter (start discarded) would poison wh_min
                  AND (e.kind = 'start' OR EXISTS (
                      SELECT 1 FROM events os WHERE os.node_id = e.node_id AND os.txn IS NULL
                      AND os.kind = 'start' AND os.ts <= e.ts))
            ),
            -- the FIRST stop ends the session (doc §2, one session at a time): a second stop row under a new
            -- event_id with a later ts must not widen the exclusion window and readmit post-stop registers
            stops AS (SELECT txn, node_id, MAX(CASE WHEN kind = 'start' THEN ts END) AS start_ts,
                             MIN(CASE WHEN kind = 'stop' THEN ts END) AS stop_ts
                      FROM merged WHERE txn IS NOT NULL AND kind IN ('start', 'stop')
                      GROUP BY txn, node_id),
            tx AS (
                SELECT t.txn, t.node_id,
                       MIN(t.ts) AS first_ts, MAX(t.ts) AS last_ts, MAX(t.received_at) AS last_rx, COUNT(*) AS n_events,
                       SUM(t.kind = 'start') AS n_starts,          -- 0 = orphan stop, kept visible for reconcile (doc §4)
                       SUM(t.kind = 'stop') AS stops,              -- closed the moment any stop landed, whenever it landed
                       MAX(CASE WHEN t.kind = 'start' AND t.energy_wh >= 0 THEN t.energy_wh END) AS wh_start,
                       -- window rule: registers stamped after the stop are not this session's charging (the stop's own
                       -- meterStop is kept). A stop stamped BEFORE the start is a clock-inverted session: the window is
                       -- unusable (every real register would be excluded -> negative bill), so it filters nothing.
                       -- Negative registers are physically impossible and never anchor wh boundaries.
                       MIN(CASE WHEN t.energy_wh >= 0
                                 AND (s.stop_ts IS NULL OR s.stop_ts < s.start_ts OR t.ts <= s.stop_ts)
                                THEN t.energy_wh END) AS wh_min,
                       MAX(CASE WHEN t.energy_wh >= 0
                                 AND (s.stop_ts IS NULL OR s.stop_ts < s.start_ts OR t.ts <= s.stop_ts)
                                THEN t.energy_wh END) AS wh_max
                FROM merged t LEFT JOIN stops s ON s.txn = t.txn AND s.node_id = t.node_id
                WHERE t.txn IS NOT NULL
                GROUP BY t.txn, t.node_id
                UNION ALL  -- txn-less events that attached to nothing: one synthetic row per node (txn ''), never invisible
                SELECT '', node_id, MIN(ts), MAX(ts), MAX(received_at), COUNT(*),
                       SUM(kind = 'start'), SUM(kind = 'stop'),
                       MAX(CASE WHEN kind = 'start' AND energy_wh >= 0 THEN energy_wh END),
                       MIN(CASE WHEN energy_wh >= 0 THEN energy_wh END),
                       MAX(CASE WHEN energy_wh >= 0 THEN energy_wh END)
                FROM merged WHERE txn IS NULL GROUP BY node_id
            ),
            -- mirrors of the txn'd branch above; the guards keep both branches symmetric so a re-enabled
            -- synthetic energy can never anchor on a negative register
            -- shortcut: the synthetic row stays an operator data-quality signal, never billable energy —
            -- its registers span unrelated discarded streams (energy_kwh is forced NULL below)
            -- a register reading lower than the one before it = the meter reset mid-session (reboot); doc §6 says flag it
            reg AS (
                SELECT txn, node_id, energy_wh < LAG(energy_wh) OVER (
                    PARTITION BY txn, node_id ORDER BY ts, seq, received_at) AS reset
                FROM merged WHERE txn IS NOT NULL AND energy_wh IS NOT NULL
            )
            SELECT t.txn, t.node_id, t.first_ts, t.last_ts, t.last_rx, t.n_events, t.n_starts,
                   -- staleness is "no traffic within the window" = server receive time; a skewed vendor clock
                   -- must not make a live session look stale (billing times stay vendor ts)
                   CASE WHEN t.stops > 0 THEN 'closed'
                            WHEN t.last_rx < ? THEN 'stale'
                            ELSE 'open' END AS status,
                   -- shortcut: n_starts > 1 = a reused txn (two starts share one meterStart); energy is then unknowable.
                   -- The synthetic row is reconciler input only: its registers span unrelated discarded streams, so kWh stays NULL
                   CASE WHEN t.n_starts > 1 OR t.txn = '' THEN NULL ELSE
                       (t.wh_max - COALESCE(t.wh_start, t.wh_min)) / 1000.0 END AS energy_kwh,
                   -- energy = max(register) - meterStart, never summed samples; no meterStart sample -> register min fallback
                   -- shortcut: gaps ignore a missing tail/head around [MIN,MAX] of observed seqs — range-based, vendor may not start seqNo at 0
                   g.gaps,
                   (s0.txn IS NOT NULL) AS own_start,   -- 1 = session announced its own txn'd start; 0 = start was only attached
                   COALESCE(r.register_reset, 0) AS register_reset
            FROM tx t
            LEFT JOIN (
                -- gaps over the session's own rows only: an attached offline prefix queues events with a
                -- vendor ts but its own seq stream — mixing streams counts holes that were never missing
                SELECT txn, node_id, (MAX(seq) - MIN(seq) + 1) - COUNT(DISTINCT seq) AS gaps
                FROM merged WHERE txn IS NOT NULL AND seq IS NOT NULL AND own_rows = 0
                GROUP BY txn, node_id
            ) g ON g.txn = t.txn AND g.node_id = t.node_id
            LEFT JOIN (SELECT txn, node_id, MAX(reset) AS register_reset FROM reg GROUP BY txn, node_id) r
                   ON r.txn = t.txn AND r.node_id = t.node_id
            LEFT JOIN started s0 ON s0.txn = t.txn AND s0.node_id = t.node_id
            ORDER BY t.last_ts DESC, t.txn
            """,
            (cutoff,),
        )
        # doc §6 sanity bound: a session cannot bill more energy than its wallclock span could charge at any
        # conceivable rate — a garbled-but-finite register (or the attached-prefix max) beyond that leaves
        # billing unknowable (NULL), the same contract as n_starts > 1
        out = []
        for r in rows:
            d = dict(r)
            if d["energy_kwh"] is not None and d["first_ts"] and d["last_ts"]:
                # the bound's end is clamped to the server's own receive time: a register stamped years ahead
                # must not stretch the wallclock span (the vendor clock cannot prove anything it was not seen
                # sending); past-ts offline queuing keeps its vendor span — min() only trims the future side
                end_ts = min(datetime.fromisoformat(d["last_ts"]), datetime.fromisoformat(d["last_rx"]))
                hours = (end_ts - datetime.fromisoformat(d["first_ts"])).total_seconds() / 3600
                # shortcut: 1000 kW flat-rate bound + 0.1 h floor for sub-minute sessions; upgrade to per-site
                # charger nameplate kW when real config lands
                if d["energy_kwh"] > max(hours, 0.1) * 1000:
                    d["energy_kwh"] = None
            out.append(d)
        return out


@app.get("/")
def dashboard() -> FileResponse:
    return FileResponse(Path(__file__).parent / "dashboard.html", media_type="text/html")
