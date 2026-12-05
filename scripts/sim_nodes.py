"""Demo simulator: 10 nodes across Germany sending vendor events to the ingest API.

Run (server in one container, sim in a --network host container on colima):
  docker run --rm -p 8000:8000 -v "$PWD":/app -w /app qwello-exam-test python -m uvicorn app.main:app
  docker run --rm --network host -v "$PWD":/app -w /app qwello-exam-test python scripts/sim_nodes.py
Modes (combinable, all default off):
  --storm SECONDS     all nodes offline together for SECONDS, then all reconnect at once, repeating
  --lossy PCT         at-most-once vendor: each send silently dropped with this % chance before the call
  --clock-skew SECS   shift every emitted ts by this constant offset (negative allowed)
  --chaos             inject one weird vendor behavior every ~10 s (unknown node, malformed kind,
                      duplicate resend, conflicting duplicate, txn-less offline session shape)
Target API: QWELLO_API (default http://localhost:8000)
"""

import argparse
import os
import random
import time
import uuid

import httpx

BASE = os.environ.get("QWELLO_API", "http://localhost:8000")
NODES = [
    "node-berlin-01", "node-hamburg-01", "node-muenchen-01", "node-koeln-01",
    "node-frankfurt-01", "node-stuttgart-01", "node-duesseldorf-01",
    "node-leipzig-01", "node-hannover-01", "node-nuernberg-01",
]

HEARTBEAT_S = 25    # contract: one heartbeat every 25 s per node while online; heartbeats don't happen offline (doc §2: only transactional messages queue)
BACKOFF_CAP = 30.0  # ceiling on send-retry / reconnect-backoff sleeps
BUFFER_CAP = 500    # shortcut: 500-event queue (~1 h outage at the sim cadence), raise for multi-hour drills
MAX_ATTEMPTS = 5    # retry budget per message before the charger discards it (doc §2 retry-until-drop)

# mode knobs, filled from argv in __main__ (defaults keep the plain demo behavior)
STORM = 0.0        # >0: synchronized outage cycle — SECONDS offline, then the whole herd reconnects
LOSSY_P = 0.0      # >0: at-most-once vendor class — drop each send before the HTTP call
CLOCK_SKEW = 0.0   # constant seconds added to every emitted ts (skew-detection food for the server)
CHAOS = False      # --chaos: inject documented weird-vendor cases so a demo run shows quarantine/attach/conflict handling

NEXT_HB = {n: random.uniform(0, HEARTBEAT_S) for n in NODES}  # staggered start, then exact 25 s per node
TXN_SEQ: dict[str, int] = {}                                  # per-txn seq counter — only txn events carry a seq
CUM = {n: 0.0 for n in NODES}                                 # cumulative Wh register per node (a charger's register never resets per session)
LAST: dict[str, dict | None] = {n: None for n in NODES}       # last event each node emitted — feeds --chaos resend/conflict cases
# per node: charge curve (as the old demo), plus txn id, cumulative Wh register and sample due-times
SESSIONS = {n: {"active": False, "txn": None, "target": 0.0, "kw": 0.0,
                "end": random.uniform(0, 60), "next_meter": 0.0, "next_wh": 0.0}
            for n in NODES}
OFFLINE_UNTIL = {n: 0.0 for n in NODES}  # 0 = online (not used in storm mode)
BUFFERED = {n: [] for n in NODES}        # oldest first; replayed in this order on reconnect
RETRY_AT = {n: 0.0 for n in NODES}       # reconnect backoff: no sends before this time
FAILS = {n: 0 for n in NODES}            # consecutive burst failures, drives the exponential
SKEW = {n: 0.0 for n in NODES}           # per-node clock offset (each node varies around --clock-skew)
SKEW_STEP = {n: 0.0 for n in NODES}      # backward re-sync applied when that node reconnects (doc §6)
WAS_OFFLINE = {n: False for n in NODES}  # reconnect transition detector
ATTEMPTS: dict[str, int] = {}            # per-message send count, for the retry-until-drop budget


def make_event(node: str, kind: str, txn: str | None = None, kw: float | None = None,
               unit: str | None = None, payload: str | None = None) -> dict:
    # genuinely new event: new event_id + per-txn seq bump (None outside a txn); retries and replays reuse this exact dict
    seq = TXN_SEQ[txn] = TXN_SEQ.get(txn, 0) + 1 if txn else None
    ev = {
        "event_id": uuid.uuid4().hex,
        "node_id": node,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                            time.gmtime(time.time() + SKEW.get(node, CLOCK_SKEW) + SKEW_STEP.get(node, 0.0))),
        "kind": kind,
        "kw": kw,
        "payload": payload,
        "txn": txn,
        "seq": seq,
        "offline": False,
    }
    if unit:
        ev["unit"] = unit  # meter events only: "W" (watts, was kW) or "Wh" (register); heartbeat/fault stay unit-less
    if node in NODES and kind in ("start", "meter", "heartbeat", "fault", "stop"):
        LAST[node] = ev  # only kinds the server stores; a quarantined "vibe" must not seed a fake conflict
    return ev


def tick_chaos(node: str) -> list[dict]:
    # each pick is a documented weird-vendor case (doc §2/§4); the server must ack + handle, never 4xx/5xx
    i = random.randrange(7)
    if i == 0:
        return [make_event("node-unknown-01", "meter", kw=11.0, payload="unknown node")]
    if i == 1:
        return [make_event(node, "vibe", payload="malformed kind -> quarantine")]
    if i == 2:
        last = LAST[node]
        if not last:
            return []
        if last["kind"] == "start":
            # retried Start under a NEW event_id (same ts+txn): natural-key dedup, never a second session
            return [dict(last, event_id=uuid.uuid4().hex)]
        return [dict(last)]  # same event_id resend = plain duplicate
    if i == 3:
        return [dict(LAST[node], kw=(LAST[node]["kw"] or 0) + 1)] if LAST[node] else []  # same id, different payload = conflicting_duplicate
    if i == 4:
        # txn-less offline session shape (doc §2): queued start+meter before the vendor has a txn id, then the
        # txn'd meter+stop sent once it does -- the server attaches the prefix to them (own_start = 0)
        tx, wh = uuid.uuid4().hex, round(CUM[node], 3)
        return [make_event(node, "start", kw=wh, unit="Wh", payload="offline start, no txn id yet"),
                make_event(node, "meter", kw=wh + 500, unit="Wh"),
                make_event(node, "meter", txn=tx, kw=wh + 1500, unit="Wh"),
                make_event(node, "stop", txn=tx, payload="session stopped")]
    if i == 5:
        # StopTransaction for an unknown transactionId (doc §4: ack + keep visible for reconcile, never error)
        return [make_event(node, "stop", txn=uuid.uuid4().hex, payload="stop for unknown txn")]
    if not SESSIONS[node]["txn"]:
        return []  # no txn to be late for: a random id would fabricate a session that never happened
    # late success (doc §4): a meter stamped a minute ago lands after newer events on the same node
    ev = make_event(node, "meter", txn=SESSIONS[node]["txn"], kw=7000.0, unit="W", payload="late success")
    ev["ts"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(
        time.time() + SKEW.get(node, CLOCK_SKEW) + SKEW_STEP.get(node, 0.0) - 60))
    return [ev]


def tick_session(node: str, now: float) -> list[dict]:
    # one metering session per node: start (carries the cumulative register = meterStart) -> W samples
    # + occasional cumulative Wh register -> stop
    s = SESSIONS[node]
    if not s["active"]:
        if now < s["end"]:
            return []
        s.update(active=True, txn=uuid.uuid4().hex, target=round(random.uniform(7, 22), 1),
                 kw=0.0, end=now + random.uniform(120, 300), next_meter=now, next_wh=now)
        # OCPP 1.6 StartTransaction carries meterStart — sent as the register Wh sample so settlement can use max - meterStart
        return [make_event(node, "start", txn=s["txn"], kw=round(CUM[node], 3), unit="Wh", payload="session started")]
    if now >= s["end"]:
        s.update(active=False, kw=0.0, end=now + random.uniform(30, 120))  # idle gap before the next session
        reboot = CHAOS and random.random() < 0.3
        if reboot:
            CUM[node] = random.uniform(0, 2000)  # meter register resets across a reboot (doc §6)
        # OCPP 1.6 StopTransaction carries meterStop: without it the energy since the last Wh sample is never billed
        return [make_event(node, "stop", txn=s["txn"], kw=round(CUM[node], 3), unit="Wh",
                           payload="Reboot" if reboot else "session stopped")]
    evs = []
    s["kw"] = max(0.5, min(s["target"], s["kw"] + (s["target"] - s["kw"]) * random.uniform(0.2, 0.4) + 0.3))
    CUM[node] += s["kw"] / 3.6  # kW held for this 1 s tick -> Wh; the node register is cumulative across sessions
    if now >= s["next_meter"]:
        s["next_meter"] = now + random.uniform(8, 12)
        evs.append(make_event(node, "meter", txn=s["txn"], kw=round(s["kw"] * 1000), unit="W"))
    if now >= s["next_wh"]:
        s["next_wh"] = now + random.uniform(20, 40)
        evs.append(make_event(node, "meter", txn=s["txn"], kw=round(CUM[node], 3), unit="Wh"))
    return evs


def tick_node(node: str, now: float) -> list[dict]:
    # heartbeat on the exact 25 s cadence, ~1 fault per 50 s (faults carry no txn/unit), then the session
    evs = []
    if now >= NEXT_HB[node]:
        NEXT_HB[node] = now + HEARTBEAT_S
        evs.append(make_event(node, "heartbeat", payload="heartbeat ok"))
    if random.random() < 0.02:
        evs.append(make_event(node, "fault", payload=random.choice(
            ["reconnect", "boot", "comms timeout"])))
    return evs + tick_session(node, now)


def deliver(client: httpx.Client, ev: dict):
    """one send. True = 2xx, False = gone (lossy drop or non-retryable answer), None = transient failure."""
    if LOSSY_P and random.random() < LOSSY_P / 100:
        # at-most-once: the event is dropped before the wire — no retry, no timeout, simply gone
        print(f"{ev['node_id']:<22} LOSSY drop  {ev['kind']:<10}{ev['event_id'][:8]} ({LOSSY_P:.0f}%)")
        return False
    try:
        r = client.post(f"{BASE}/events", json=ev)
    except httpx.HTTPError as e:
        print(f"{ev['node_id']:<22} error {e.__class__.__name__}: {ev['event_id'][:8]}")
        return None
    if r.is_success:
        j = r.json()
        tag = " (dup, replayed)" if j.get("duplicate") else " (conflicting -> quarantine)" if j.get("conflicting_duplicate") else " (quarantined)" if j.get("quarantined") else ""
        print(f"{ev['node_id']:<22} {ev['kind']:<10}{tag}")
        return True
    if r.status_code == 429:  # rate-limited: transient; the backoff ladder already exceeds Retry-After
        return None
    print(f"error {r.status_code}: {r.text[:120]}")
    return False if r.status_code < 500 else None  # 4xx = the server said no in a way retrying never fixes


def flush(client: httpx.Client, node: str, now: float) -> None:
    # burst the offline buffer oldest-first (chronological replay, original timestamps and seq);
    # a transient failure keeps the suffix and schedules a jittered exponential-backoff retry
    events = BUFFERED[node]
    for i, ev in enumerate(events):
        out = deliver(client, ev)
        if out:
            ATTEMPTS.pop(ev["event_id"], None)
            continue
        if out is None and not LOSSY_P:
            tries = ATTEMPTS[ev["event_id"]] = ATTEMPTS.get(ev["event_id"], 0) + 1
            if tries >= MAX_ATTEMPTS:
                # doc §2 retry-until-drop: the vendor's budget ran out, this message is discarded
                ATTEMPTS.pop(ev["event_id"], None)
                print(f"{node:<22} retries exhausted, discard {ev['kind']:<10}{ev['event_id'][:8]}")
                continue
            BUFFERED[node] = events[i:]  # at-least-once: same events, same event_ids, retried later
            RETRY_AT[node] = now + min(BACKOFF_CAP, 2.0 ** min(FAILS[node], 10)) + random.uniform(0, 2)
            FAILS[node] += 1
            return
        # LOSSY mode treats any failure as final: advance, the event is simply gone
    BUFFERED[node] = []
    FAILS[node] = 0
    if events and not LOSSY_P and random.random() < 0.3:
        deliver(client, random.choice(events))  # vendor retry mid-burst: same event_id, exercises dedup


def buffer(node: str, evs: list[dict]) -> None:
    # append + cap; on eviction the head is cut back to a clean 'start' so a replay never opens mid-transaction
    b = BUFFERED[node] + evs
    if len(b) > BUFFER_CAP:
        b = b[-BUFFER_CAP:]
        dropped = len(BUFFERED[node]) + len(evs) - len(b)
        # keep at least one event: popping until a 'start' used to empty the whole queue (stop included)
        while len(b) > 1 and b[0]["kind"] != "start":
            b.pop(0)
        print(f"{node:<22} buffer cap, dropped {dropped} queued events")
    BUFFERED[node] = b


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="10 charging nodes -> /events (QWELLO_API, default localhost:8000)")
    ap.add_argument("--storm", type=float, default=0.0, metavar="SECONDS",
                    help="repeating synchronized outage: ALL nodes offline SECONDS, then all reconnect at once")
    ap.add_argument("--lossy", type=float, default=0.0, metavar="PCT",
                    help="at-most-once vendor: drop each send with this %% probability before the HTTP call")
    ap.add_argument("--clock-skew", type=float, default=0.0, metavar="SECONDS",
                    help="shift every emitted ts by this constant offset (negative allowed)")
    ap.add_argument("--chaos", action="store_true",
                    help="inject one weird vendor behavior every ~10 s (unknown node, malformed kind, duplicate/conflict resend, txn-less offline session)")
    args = ap.parse_args()
    STORM, LOSSY_P, CLOCK_SKEW, CHAOS = args.storm, args.lossy, args.clock_skew, args.chaos
    for n in NODES:
        SKEW[n] = CLOCK_SKEW * random.uniform(0.5, 1.5)  # per-node magnitude, same sign as the flag

    with httpx.Client(timeout=5) as client:
        print("simulating against", BASE)
        while True:
            now = time.time()
            for node in NODES:
                evs = tick_node(node, now)
                if STORM:
                    # first half of every cycle = one synchronized outage -> all nodes buffer, then herd
                    offline = now % (2 * STORM) < STORM
                elif random.random() < 0.02:  # ~1 outage per 50 s per node, 1-3 min each (as before)
                    OFFLINE_UNTIL[node] = now + random.uniform(60, 180)
                    print(f"{node:<22} OFFLINE")
                    offline = True
                else:
                    offline = now < OFFLINE_UNTIL[node]
                if offline:
                    WAS_OFFLINE[node] = True
                    # doc §2: only transactional messages queue during an outage; heartbeats simply don't happen,
                    # and the reconnect tick below emits a fresh one the moment the node is back
                    for ev in evs:
                        if ev["kind"] in ("start", "meter", "stop"):
                            ev["offline"] = True  # only events that really sat in the offline queue are replays
                            buffer(node, [ev])
                    continue
                if WAS_OFFLINE[node]:
                    WAS_OFFLINE[node] = False
                    if random.random() < 0.5:
                        SKEW_STEP[node] = random.uniform(-30, 0)  # clock re-syncs backwards on reconnect (doc §6)
                buffer(node, evs)
                if now < RETRY_AT[node]:
                    continue  # reconnect backoff: buffering keeps going, sends wait out the jittered window
                if CHAOS and random.random() < 0.01:  # ~every 10 s across the herd
                    for ev in tick_chaos(node):
                        deliver(client, ev)
                flush(client, node, now)
            time.sleep(1)
