# GridWatch — coding patterns & concepts (reference study, 2026-12-02)

Source: https://github.com/thechampsant/gridwatch — an EV-charger monitoring take-home submission
(vendor CSMS → ingest → store → live status, daily settlement). Code cloned at `/tmp/gridwatch`;
`file:line` refs are working-tree, not git-anchored.

Stack of the original: TypeScript/Fastify + Postgres (TimescaleDB, PostGIS, H3) — **not** our
Python/SQLite stack, so take the architecture, not the code. Portability flags below.

**Portability legend:** ✅ maps directly to Python 3.12 + sqlite3; ⚠️ needs adaptation; ❌ Postgres-only
(equivalent discipline noted).

---

## A. Correctness under at-least-once, unordered delivery

### 1. Natural-key PKs make idempotency free ✅
`meter_readings PK (charger_id, connector_id, ts)` — the timestamp is *inside* the key, so vendor
redelivery (at-least-once delivery semantics) becomes a database no-op:

```sql
INSERT ... ON CONFLICT DO NOTHING
-- apply.ts:56; PKs at migrations/004_telemetry.sql:26,42,54
```

- `rowCount === 0` → classified as `duplicate` outcome, not an error.
- A duplicate with a *different* value (same key, different Wh) → **quarantine as
  `conflicting_duplicate`**, first value stays, divergence is surfaced, never silently dropped
  (`apply.ts:114`).
- Concept: idempotency keyed on event identity (charger, connector, event time), not delivery identity.

### 2. Event-time-guarded upserts on live state ✅
Live-state rows move only forward in event time, with a deterministic tie-break for equal
timestamps (`apply.ts:78`, `migrations/004:27`):

```sql
ON CONFLICT ... DO UPDATE SET ...
WHERE cs.status_ts IS NULL
   OR EXCLUDED.status_ts > cs.status_ts
   OR (EXCLUDED.status_ts = cs.status_ts AND status_rank(EXCLUDED.status) > status_rank(cs.status))
```

- `status_rank()` is an SQL enum scorer (Faulted=90 → Available=10): the most severe status wins a
  tie, so arrival order cannot change the final live state. A CRDT-ish "max-register" in SQL.
- Meter/last-seen use the same ts guard or `GREATEST(cs.last_seen_at, EXCLUDED.last_seen_at)`.
- Concept: merge is by *logical* clock (event time), not wall clock.

### 3. Commutative session merge under a row lock ✅ (SQLite: use BEGIN IMMEDIATE)
Sessions merge out of order, converging to the same state from any arrival order
(`apply.ts:200`, `:233-239`):

- Both start and stop: `INSERT ... ON CONFLICT DO NOTHING` then `SELECT ... FOR UPDATE` on
  `(connection_id, session_id)` → racing processors serialise.
- Each event fills only its own holes: stop-arrives-first backfills the start register via
  `coalesce(start_meter_wh, ?)` and marks `awaiting_start`; the late start merges and settles.
- Duplicate ts+register → `duplicate`; differing facts → quarantine (same rule as #1).
- Operator-resolved sessions (voided / manually reviewed) accept late facts but **never re-bill**.
- Claimed convergence for all 24 orderings of the out-of-order stub batch (docs/01-architecture.md).

### 4. Content-checksum versioning of derived artifacts ✅
Settlement re-runs are safe without a state machine (`settlement.ts:115`, `migrations/005:31`):

- SHA-256 over the ordered `{lines, held, voided}` JSON.
- Same checksum as the latest stored version → return that version unchanged.
- Different → append version n+1 (late data re-issues the statement as v2; earlier versions kept).
- `settlement_statements PK (operator_id, business_date, version)` — append-only, never edited.
- Detail: voided IDs join the checksum only when non-empty, so pre-review statements keep theirs.

---

## B. Ingest pipeline mechanics

### 5. Durable checkpointed pagination ✅
The poll cursor survives failure *without* re-reading everything, and the window re-reads when it
must (`poller.ts:115`, `poll-store.ts:127`):

- **429**: persist `saved_cursor` + `saved_since` + `next_poll_at = now + Retry-After`; do **not**
  touch the high-water mark. Next cycle resumes from the *same page*, not page 1.
- **5xx/timeout exhaustion**: cursor intentionally *cleared* — the whole overlap window re-reads.
  Rationale in code: "duplicates are harmless, gaps are not."
- **High-water mark** (`vendor server_time`) advances only after every page is durably in the
  inbox; next poll reads `hwm − overlap_seconds`, never advancing by arrival time.

### 6. Inbox queue with per-row savepoints (poison-pill isolation) ✅ (SQLite: SAVEPOINT works)
Batch-level claims, row-level failure isolation (`processor.ts:55`, `migrations/003:8`):

- Claim a batch `FOR UPDATE SKIP LOCKED`; per row: `SAVEPOINT inbox_row` → apply →
  `RELEASE`, or `ROLLBACK TO SAVEPOINT` + `attempts++`.
- A poison payload never blocks the rest of its batch, and a crash leaves failed rows pending
  (other processors retry them).
- After `maxAttempts`: dead-letter to `quarantine` with
  `UNIQUE (inbox_id, event_index)` — the dead-letter store itself is idempotent under replay.
- Concept: transactional outbox/queue with poison-message isolation inside one batch transaction.

### 7. Result-type HTTP client (never throws for vendor behavior) ✅
Discriminated union instead of exceptions for *expected* vendor behavior (`csms/client.ts:5`):

`ok | rate_limited | server_error(+request_id) | client_error | invalid_page | timeout | network_error`

- The page itself is validated at the edge (envelope schema + `site_id` must match the requested
  site) → `invalid_page` — the *poller*, not the processor, decides what to do with garbage pages.
- `Retry-After` parsing handles delta-seconds, HTTP-date, and a body field.
- Same doctrine elsewhere: envelope schema loose (`events: array(unknown)`), each event strict.

### 8. Ack-after-durable-write, with redelivery-aligned status codes ✅
`webhook.ts:79-97`:

- Signature fail → 401, nothing stored (verify over **raw bytes** — body parsed as Buffer before any
  JSON processing, so re-serialization can't break the signature).
- Inbox INSERT + commit → **then** 202. Write failure → 503, so the vendor's at-least-once
  redelivery does the retrying for us.
- Signed-but-not-JSON → 202 + quarantine: redelivery can never fix a malformed payload, so ack it
  and park it instead of inviting an infinite retry loop.

---

## C. Billing

### 9. Physics-derived plausibility bound ✅
`energy.ts:79` — never bill a guess:

- Energy (computed any way) may not exceed `max_kw × duration × 1.1` (tolerance).
- Zero/negative duration → `invalid_duration`.
- Over-limit → `review` verdict with the computed average kW in human-readable detail.
- The **same formula re-validates operator-entered amounts** at review time — a reviewer can't
  override physics either.

### 10. Meter-reset reconstruction with a bounded-gap trust rule ✅
`energy.ts:115` (`reconstructAcrossReset`) — a cumulative register that wrapped around zero can
still be billed if, and only if, bracketing readings are close enough:

- Series: `[startMeter@startTime, ...interval readings by ts, stopMeter@stopTime]`.
- Positive adjacent steps → summed as energy. Negative step (reset) → contributes the *post-reset
  reading* (register restarted at 0) — but only if the two readings around the reset are within
  `resetMaxGapSec`; otherwise the whole session returns `unbracketed` → held for review.
- Concept: rebuilding a monotonic register across a wrap using bracketing samples + an explicit
  trust radius instead of blind trust.

### 11. Verdict-typed decision function, persistence as interpreter ✅
The cleanest pattern in the repo (`energy.ts:39`):

```text
evaluateSessionEnergy(session, readings) ->
  | incomplete  (what it is still waiting for)
  | billable    (energyWh, method: register_delta | reset_reconstructed)
  | review      (reason, detail, provenance note)
```

Pure function, no side effects; the DB layer just switches on `verdict.kind` (`apply.ts:325`).
Concept: decision logic as an algebraic data type, persistence as a separate interpreter. In
Python: a small Enum/union return or tuple with a `kind` field.

### 12. One charge per session by constraint, not by code ✅
`charge.ts:18`, `migrations/005:14`:

- `charges UNIQUE (connection_id, session_id)` + FK to sessions.
- Single write path: one `INSERT ... SELECT` joining sessions→sites and a `LATERAL` tariff lookup
  (`valid_from <= X < valid_to`, `ORDER BY valid_from DESC LIMIT 1`) with
  `ON CONFLICT (connection_id, session_id) DO NOTHING` — a redelivered stop can't make a second
  invoice line regardless of the caller.
- Money in NUMERIC, rounded half-up in SQL.
- Local business day is derived in SQL *at write time*
  (`(stopped_at AT TIME ZONE st.timezone)::date`) and re-derived the same way at settlement —
  operator timezones 02:00 IST ≠ Berlin midnight never cross day boundaries.

---

## D. Data layer (Postgres-heavy — port selectively)

### 13. Row-level security, fail-closed ❌ (SQLite equivalent: tenant-filter discipline)
`pool.ts:52`, `migrations/006:36`:

- Every API query runs in a transaction that first does `set_config('app.operator_id', ?, true)`; RLS
  policies call `app_operator()` which reads `current_setting(...)` — unset setting returns NULL →
  **zero rows**. A forgotten WHERE clause cannot leak; it fails closed.
- Two roles: an ingest role with `BYPASSRLS` (writes every tenant), an API role with `NOBYPASSRLS`.
- Platform tables (inbox, quarantine, vendor-call log) get admin-only policies; an operator token
  sees no quarantine rows at all.
- **For us:** SQLite has no RLS, so the rule to carry is "tenant comes from the verified token only,
  `?operator_id=` in the URL is never read, and every query filters by it."

### 14. Column-granular GRANTs as the write API ❌ (carry the idea)
`migrations/006:28`, `009:42`:

- The API role can `SELECT` only on whitelisted tables, `INSERT` on `audit_log`, and — the review
  workflow — `UPDATE (billing_status, energy_wh, energy_method, updated_at) ON sessions`: a column
  list. The API *physically cannot* alter identity columns; direct SQL by another operator changes
  nothing (tested).
- `audit_log` and `session_reviews`: INSERT grant, no UPDATE/DELETE grant → append-only by
  privileges, not by application discipline.
- Cross-tenant admin reads are themselves logged (audit-on-read wrapped centrally).

### 15. Commit-visibility notifications + at-least-once signal stream ❌ (carry the idea)
`stream.ts:9`, `db/changes.ts:41`:

- `pg_notify` fired *inside* the writing transaction → a change is announced only if it commits
  (a rolled-back savepoint announces nothing).
- SSE pushes IDs only, never data: a screen that hears a change re-reads through the normal API,
  where the tenant scoping applies. Tenancy stays in the read path.
- Disconnect handling: on reconnect every subscriber gets a `resync` event — while disconnected,
  changes were missed → screens re-read everything. At-least-once signal + full-resync
  compensation, not exactly-once streaming.

### 16. `clock_timestamp()` vs `now()` ⚠️ (timing bug class)
`migrations/010_live.sql:14`: `processed_at DEFAULT now()` measured the *batch transaction's* start
time, so every latency metric read the batch age; fixed to `clock_timestamp()` (real row-write
time). One-line fix, whole metric table wrong before. In Python: `datetime.utcnow()` inside a
transaction-shaped batch — measure at the actual write, not the loop start.

---

## E. API + freshness accounting

### 17. Vendor vs platform latency attribution ⚠️
`observability/metrics.ts:26`, `api/freshness.ts:7`:

- Two histograms: vendor lag (poll: `server_time − event_ts`; webhook: `receipt − event_ts`) vs
  platform latency (`received_at → processed_at`). Delay is attributed to whoever owns it.
- SLI population defined by exclusion rules: only outcomes `applied|held|stale` count (dedupes
  excluded — "re-reads say how often we asked, not vendor age"); reconciliation-recovered events
  are excluded from platform latency and counted as *missed* instead.
- KPI verdicts come from contract reasoning, not percentiles: the 60 s webhook batching floor makes
  the original 5 s target unreachable at the source, so the commit is "receipt → screen ≤ 2 s" and
  the vendor lag is reported separately for renegotiation.
- Guard rails: webhook lag > 24 h is flagged as replay (stub replays would look catastrophic
  otherwise); tile KPI needs ≥ 1000 browser samples before it can be "met".
- Concept: reframe an unmeetable KPI into measurable halves + evidence; measurement-validity guards.

### 18. Explainable empties ✅
`server.ts:216`:

- Nearest-charger returns `skippedCloser: [{siteId, reason}]` and `nearestBeyondRadius` instead of
  silently dropping stale/faulted/ungeocoded sites.
- Query shape: KNN first (`ORDER BY location <-> point LIMIT 500`, index-backed) then business
  filtering in the app — index-ordered candidate set + application-level filter, keeping the
  "why is this site missing" evidence.

### 19. `as_of` read-time travel + injectable clock ✅
`server.ts:101`, `clock.ts:15`:

- Every staleness computation takes an `asOf: Date`; `?as_of=` is read-only, 400s on garbage.
- Tests run at fixed instants because the clock is an injected dependency.
- Related: hash-phased batch spreading — `sha256(siteId) % window` puts sites that restarted
  together at different deterministic offsets, so their re-reads never arrive as a stampede
  (`poller.ts:49`).

---

## F. Test design (all portable to pytest)

### 20. Permutation convergence ✅
`test/integration/ingestion.test.ts:110`: all 24 orderings of the 4-event out-of-order batch must
reach the *identical* final state — in one batch, as separate deliveries, and with two racing
processors on the same session. In Python: `itertools.permutations` over the events, one expected
end-state object.

### 21. Replay-changes-nothing (idempotence-by-state-hash) ✅
`ingestion.test.ts:93`: snapshot (row counts + `string_agg` of live state), reset
`processed_at = NULL` + delete outcome rows, re-drain, snapshot must be byte-identical.

### 22. Golden outcome ledger ✅
`ingestion.test.ts:47`: the stub scenario asserts an exact 16-row expected-outcome list with
per-line reasons (`'status C-IN-0007-A/1 applied'`), in stable order, plus a matching end-state
test. The acceptance table *is* the test.

### 23. Production-shaped fixture, not a mocked repository ✅
`test/integration/db.ts`: fresh test DB via real migrations, three role-scoped pools mirroring prod
users, `enqueue()` writes inbox rows exactly as webhook/poller would, `drain()` loops the processor
to completion. Authorization is tested at the DB: bypass the handler and expect a permission
failure / zero rows.

### 24. Bounded-polling temporal assertions ✅
`push.test.ts:53`: hand-rolled SSE client + `until(pred, 3000ms)` polling instead of sleeps —
deterministic and fast under CI jitter.

---

## Priority for the qwello final (Python 3.12 + FastAPI + raw sqlite3)

Directly portable, highest value first:

1. **#1 idempotency via natural key + ON CONFLICT** — and quarantine `conflicting_duplicate` rather
   than dropping it. (This is literally the CLAUDE.md convention, extended with an outcome ledger.)
2. **#11 verdict-typed pure `evaluateSessionEnergy`** — decide, then persist; test the function alone.
3. **#9 plausibility gate + #10 reset reconstruction** — hold-for-review, never negative, never a guess.
4. **#5 checkpointed poll cursor + HWM after full batch**, and **#8 ack-after-durable-write** with the
   202/503/quarantine-202 split.
5. **#4 checksum-versioned settlement** — settlement stays a query; re-run returns the same statement,
   late data appends v2.
6. **#20–22 test shapes**: permutation convergence, replay hash, golden outcome ledger, freezegun clock.
7. **#3 commutative session merge** — sqlite3 single-writer (or `BEGIN IMMEDIATE`) replaces
   `FOR UPDATE`; stop-before-start fills `awaiting_start`.

Adapt (idea only): #13 tenant discipline (token-only, query-level filtering), #14 append-only by
grant idea → separate ingest vs API code paths, #15 commit-visibility (SQLite transactions already
give it — writes are visible only after commit), #18 explainable empties.

Skip (no honest equivalent without fake infra): SKIP LOCKED leases, RLS, LISTEN/NOTIFY, PostGIS KNN,
Timescale policies. KNN in SQLite = load sites + haversine in Python (fine at exam scale).

## Known limits of this study

- Did not verify the migration chain beyond 003/004, run tests, or read Terraform/CI/fake-csms/dashboard JS.
- The reset-reconstruction and merge-convergence claims depend on vendor-config tuning
  (`resetMaxGapSec` etc.) that was not audited.
- One brief correction: `as_of` is read-only time travel; tenant overrides are refused because the
  token is the only tenant source, not because of `as_of`.
