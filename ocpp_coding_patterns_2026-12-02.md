# ocpp (mobilityhouse) — coding patterns & concepts (reference study, 2026-12-02)

Source: https://github.com/mobilityhouse/ocpp — the de-facto Python OCPP library
(charge point ↔ central system over WebSocket). Python 3.9+ asyncio + dataclasses,
pytest + pytest-asyncio + hypothesis. Code cloned at `/tmp/ocpp-read`; `file:line`
refs are working-tree, not git-anchored.

Same-language caveat: the *code* is asyncio, our exam stack is FastAPI sync handlers
+ sqlite3 — so take the **concepts and shapes**, not the event-loop mechanics.
Portability legend: ✅ ports directly; ⚠️ concept transfers, mechanics change (async→sync);
ℕ library-internal (know it for the presentation, don't replicate).

---

## A. Correlation, ordering, timeouts (async→sync analogs)

### 1. Correlate responses by ticket id, skip foreign ids ⚠️ ℕ
Every inbound response goes into ONE `asyncio.Queue`; the awaiting caller walks it
matching `unique_id` with the *remaining* timeout; mismatched ids are logged and
**discarded, not buffered** (`ocpp/charge_point.py:583-605`, producer at `:405`).

```python
response = await asyncio.wait_for(self._response_queue.get(), timeout)
if response.unique_id == unique_id:
    return response
self.logger.error("Ignoring response with unknown unique id: %s", response)
return await self._get_specific_response(unique_id, wait_until - time.time())
```

- Concept: idempotency key plumbed end-to-end; late/stale responses can never be
  mis-delivered. The discard-not-buffer choice is an explicit at-least-once trade-off.
- `unique_id_generator` is constructor-injectable (`:364`) — exactly the hook we use
  to force deterministic ids in tests.

### 2. Serialize writes with a lock held across send AND response-wait ⚠️
OCPP-J forbids interleaved Calls: one `asyncio.Lock` spans send + full wait, and the
exception message embeds the exact serialized frame (`charge_point.py:553-563`).
Concept: order enforcement lives in the shared lock, not in callers' discipline.
SQLite analog: one writer per connection — `BEGIN IMMEDIATE` as the same instrument.

### 3. Timeout errors are first-class and self-explanatory ⚠️
On timeout it raises `asyncio.TimeoutError(f"Waited {t}s for response on {frame}")` —
the failure carries the evidence (`charge_point.py:560-563`). Raw material for
retry-with-backoff: classify (timeout vs reject) before deciding to retry.

### 4. Post-response side effects = fire-and-forget task ℕ
`@after` hooks run via `asyncio.ensure_future(response)` so the reply never blocks
(`charge_point.py:492-495`). "Respond 200 first, persist later" — with the documented
risk: an unawaited task has no at-least-once guarantee if it dies silently. Good
contrast in the presentation vs our persist-then-ack ingest.

### 5. Consumer must be alive before producer runs ⚠️
`await asyncio.gather(cp.start(), cp.send_boot_notification())`
(`examples/v16/charge_point.py:36-42`) — sequential await would deadlock. Startup
ordering by data flow, not timers; blocks on the handshake *response* before starting
periodic work (`examples/v16/charge_point.py:24-32`), and the server's reply carries
the cadence the client then respects (`interval=10`). Analog: register/confirm before
polling; retry backoff negotiated in-band.

## B. Routing & typing patterns (pure Python, portable)

### 6. Decorator registry without a metaclass ✅ ℕ
`@on`/`@after` only staple metadata onto the function (`_on_action`, `_after_action`)
and append the method *name* to a module-level list; the route map is built later by
scanning instance attrs (`ocpp/routing.py:58-63`, map at `:140-158`). Decorate at
class-definition time, bind at runtime — `getattr(obj, attr_name)` supplies `self`
for free.

### 7. The handler signature IS the configuration ✅ ℕ
Handlers receive payload keys as kwargs, but extra context only if they opt in by
declaring the parameter name (`inspect.signature` check for `call_unique_id`,
`inject_response`) — `charge_point.py:441-447`. Signature-driven DI keeps old
handlers backward compatible when the payload grows. (`**kwargs` absorbs optional
spec fields so payloads evolve without breaking hooks.)

### 8. Duck-typed version injection: 9-line subclasses bind whole modules ℕ
No inheritance between v16/v201/v21 — each version package is:

```python
class ChargePoint(cp.ChargePoint):
    _call = call; _call_result = call_result; _ocpp_version = "1.6"
```

(`ocpp/v16/__init__.py:5-8`) — zero switch statements; adding a version = schemas +
generated modules + one subclass. Same duck-typing for transport: `WebSocket`
Protocol with only `recv`/`send` (`charge_point.py:47-49`) → any client plugs in,
and that minimal protocol is also *why* tests can fake the connection in 9 lines.

### 9. "Not implemented" vs "not supported" distinguished ℕ
Missing handler → re-check the action against the version's enum to pick the
semantically right error (`charge_point.py:274-306`). Plus `except (KeyError,
TypeError)` on dict lookup specifically so a *non-hashable* action from malformed
JSON fails typed, not with a crash (`:421-424`). Anticipating malformed input at
the type level.

### 10. Recursive boundary transforms typed with paired `@overload`s ✅ ℕ
One recursive function per transform (camel⇄snake, `remove_nones`) handling
dict/list/leaf, with overload stubs so dict-in→dict-out type-checks
(`charge_point.py:97-136`, `:254-271`). Full pipeline
`serialize_as_dict → remove_nones → camel` is a textbook adapter: Python-side
snake_case, wire-side camelCase, Nones stripped so optional fields stay *absent*
— a canonical, idempotency-friendly wire form.

## C. Error taxonomy & validation

### 11. Error taxonomy defined once, serialized losslessly both ways ℕ ✅(concept)
Classes declare only `code` + `default_description`; reconstruction from the wire
walks `OCPPError.__subclasses__()` matching `code` — no registry
(`ocpp/messages.py:480-490`). Inverse is free: any raised `OCPPError` becomes a
CallError frame via one try/except (`messages.py:348-363`, `charge_point.py:452-455`).
Custom `__eq__` (description + details) exists so *tests can assert exceptions by
content, not identity*. FastAPI analog: exception → HTTP response mapping driven by
class attributes.

### 12. Structured `details={"cause": ...}` on every raise ℕ
Habit worth taking: every logged failure is self-explanatory without a stack-hunt
(`ocpp/messages.py:92-95` and throughout).

### 13. Validation failures are typed, not generic 500 ℕ
JSON-schema validators cached per `(schema_name, version)`, offloaded to an executor;
schema violation → specific OCPP error picked by `e.validator` keyword
(`ocpp/messages.py:167-283`). Bonus: float-precision workaround — both schema and
payload re-parsed with `decimal.Decimal` so `21.4` passes a "1 decimal" constraint
instead of failing as `21.399999999999995` (`:210-245`). Validation is skippable
per-route (`_skip_schema_validation`, `routing.py:59-61`) — opt-out, opt-in default on.

## D. Code generation from JSON Schema (the offline pattern)

### 14. Generated code committed; generation is offline, deterministic, manual ℕ
Schemas checked in (`ocpp/v201/schemas/*.json`); generators emit dataclass files
that are byte-for-byte regeneratable because every accumulator dedups, sorts by
name before rendering, and separators/imports come from the generator. Nothing
generated at import time. (No CI drift gate — regeneration is manual; the honest
gap.)

### 15. Intermediate IR whose `__str__` IS the code emitter ℕ
Parse → tiny dataclass model (`Attribute`, `NormalClass`) → emit via `str()`. The
entire required/optional policy is one ternary in `__str__`: required fields print
bare, optionals get `= None` and are emitted *after* all requireds (dataclass
ordering constraint) (`scripts/schema_to_dataclass.py:44-72`). v21 modernizes:
`@dataclass(frozen=True)` IR → hash-compare dedup free + fixpoint dependency walker
for transitive type closure (`scripts/v21/json_schema_parser.py:94-108`,
`code_generator.py:127-139`).

### 16. Naming-collision-aware imports ℕ
When an enum name could shadow a message class, the generator falls back to
module-level import (`from ocpp.v21 import enums` + qualification) instead of
`from ... import Reset` (`scripts/v21/code_generator.py:298-343`). Empty datatypes
excluded from imports entirely.

### 17. snake_case conversion: ordered regex pair + hand-hint table ℕ
Two ordered substitutions (`( .)([A-Z][a-z]+)` then `([a-z])([A-Z])`) handle
acronyms; the known digit flaw is documented in-comment, and v21 adds explicit
pre-replacements (`iso15118`→`iso_15118`, `EMAID`→`Emaid`) — accepting that some
identifiers need hand-hinting (`scripts/schema_to_enums_v201.py:16-36`,
`scripts/v21/code_generator.py:420-432`). Lesson: when string heuristics are
load-bearing, ship both the table AND the comment about the flaw.

## E. Testing patterns (pytest, steal directly)

### 18. Fake connection = 9-line fixture, wire-level assertions ✅
Empty class + `AsyncMock` on `send`; tests assert the *exact JSON string* sent
(including `separators=(",", ":")` matching the production encoder) — catches
serialization bugs dict-level asserts miss (`tests/conftest.py:6-14`,
`tests/v16/test_v16_charge_point.py:47-60`). In sync tests, this is just a stub
recording what was "sent".

### 19. Error paths: garbage in → exact error frame out ✅ ℕ
Feed genuinely malformed wire frames (unhashable action `["BootNotification"]`,
unknown type id) and assert the exact CALLERROR frame *including* the
`{"cause": ...}` details dict. No `pytest.raises` where an exact-output assert says
more (`tests/v16/test_v16_charge_point.py:111-192`).

### 20. Assert the aftermath after every expected exception ✅
The timeout test doesn't stop at `pytest.raises(asyncio.TimeoutError)` — it asserts
the internal lock was released afterward, guarding a real deadlock regression
(issue #46) (`tests/v16/test_v16_charge_point.py:196-207`). Our translation: after
error tests, assert DB state is clean/rolled back. (Mirrors the repo's own #46 —
side effects of failure paths are the bug class.)

### 21. Deterministic ids via generator override in fixture ✅
`cs._unique_id_generator = lambda: 1337` inside `base_central_system` — no
monkeypatching time or random at the module level
(`tests/v16/conftest.py:34-43`); fixture layering builds richer mocks *on top of*
the base fixture (`:63-81`). Pairs with #1's injectable generator.

### 22. Handlers carry assertions; counters defeat vacuous passes ✅
Routing tests `setattr` a handler onto the fixture instance, rebuild the route map,
drive `route_message(...)` directly; assertions live *inside* the handler plus a
class-level call counter — otherwise a silently-skipped handler makes inner asserts
pass vacuously (`tests/v16/test_v16_charge_point.py:14-46`,
`tests/test_charge_point.py:385-515`).

### 23. Property-based round-trip fuzzer ✅
`@given(binary())` over `unpack`/`pack` with the invariant "round-trips equal, or a
known domain exception was raised" (`tests/test_messages.py:79-88`). One such test
if we parse anything non-trivial.

---

## Exam-theme map

- **Idempotency / at-least-once**: ticket-id correlation + skip-foreign (#1), injectable
  id generator (#21), canonical wire form with Nones stripped (#10), fire-and-forget
  side-effect risk as the counter-example (#4). What the examples *lack* (reconnect
  backoff, resend idempotency) is exactly what we must add on top — know the gap.
- **Event ordering**: lock spanning send+wait (#2), consumer-before-producer gather (#5),
  handshake-response-gated periodic work (#5).
- **Typed failures**: taxonomy round-trip (#11), typed validation errors (#13),
  details habit (#12), unhashable input anticipated (#9).
- **Presentation ammo**: signature-as-config DI (#7), 9-line version binding (#8),
  decorator registry without metaclass (#6) — small-code-mass arguments.

Companion notes: `gridwatch_coding_patterns_2026-12-02.md` (architecture),
`gridwatch_coding_patterns_part2_2026-12-02.md`, `strong_python_signals_2026-12-02.md`.
