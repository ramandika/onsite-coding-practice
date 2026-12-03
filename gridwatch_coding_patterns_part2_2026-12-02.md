# GridWatch — coding patterns, part 2 (second fan-out pass, 2026-12-02)

Continues `gridwatch_coding_patterns_2026-12-02.md` (#1–24). Four targeted reads over
`/tmp/gridwatch` (ingest edge, billing deep pass, API/ops surface, tests/infra). Same legend:
✅ maps to Python 3.12 + sqlite3; ⚠️ adapt; ❌ Postgres-only (idea only).

---

## G. Ingest edge & wire handling

### 25. Multi-secret HMAC verification = zero-downtime key rotation ✅
`src/csms/signature.ts:22-32`, `webhook.ts:52-53`, `archive/aws.ts:35-43` (SecretsManager
`{current, previous}` → try both). Verify against a *list* of secrets, accept if any matches; new
secret added before old retired. Rotation is operational, not a code event — no 401 storm during
rotate. Test: `test/unit/signature.test.ts:24-27`.

### 26. Fail-closed signature decoding: strict grammar before compare ✅
`signature.ts:12-20` — strip optional `sha256=` prefix; hex must be exactly 64 hex chars, base64
exactly 43 (+padding) decoding to exactly 32 bytes; anything else → `null` → 401. Length gate
guards the timing-safe compare. Never "try hex, then base64".

### 27. Dual timestamp: UTC instant for logic, raw vendor string kept forever ✅
`ingest/normalize.ts:13-18,128-137` — `Base {ts, tsRaw}`: canonicalize to UTC once at the
boundary; keep the original offset string in the domain model; `localTimeLabel` re-renders
"14:32:11 +05:30" for display. Logic sees one timezone-free instant; audit trail is lossless.
Python: `ts` aware datetime/epoch + `ts_raw` TEXT column.

### 28. Offset-required timestamp grammar ✅
`csms/schemas.ts:7-13` — ISO regex requires explicit `Z` or `±HH:MM` (fractional seconds ≤9
digits) + refine that it parses. Naive `2026-06-09T14:32:11` is **rejected**, not guessed as UTC —
the vendor sends charger-local offsets; assuming UTC shifts every event.

### 29. Rejection taxonomy with identity salvage ✅
`normalize.ts:29-67` — rejections are structured data, not bare `false`:
- machine reason: `malformed_event` (structural) vs `unknown_event_type` (unsupported kind);
- human `detail`: zod issues flattened to `field.path: message` joined by `;`;
- **identity salvage**: `partialOf` reads whatever type-valid fields exist off the raw object
  (`charger_id` "still attributable for the ingestion log") even when nothing validated.
Python: `Rejected(reason, detail, partial)` dataclass.

### 30. Unknown vendor event types: gated at dispatch, never guessed ✅
`normalize.ts:74-81,125` — check `type` against a `KNOWN_TYPES` allowlist before any per-type
schema; session branch also rejects unrecognized `event` sub-literals. A new vendor type in
production degrades to a logged, attributable rejection, not a parse crash or silent coercion.
Adding a type = one schema + one branch + one allowlist entry.

### 31. Two-level discriminators + wire-name/internal-name boundary ✅
`schemas.ts:43-86` — session events carry a second discriminator (`event:
'session.start'|'session.stop'` under `type:'session'`); shared fragments (`ids`, `wh`) composed
into each schema by spread — one definition of `charger_id/connector_id/ts` per vendor contract.
Vendor snake_case converted to internal names exactly once at the parse boundary
(`normalize.ts:102-125`); `eventTypeOf` maps back for display.

### 32. Every terminal vendor interaction journaled: machine outcome + human handling ✅
`webhook.ts:26-41`, `poll-store.ts:17-25` — each webhook outcome (401/202-accepted/202-
quarantined/503) writes a `csms_calls` row with `outcome` (stable code for querying) **and**
`handling` (one sentence, e.g. "Signed but not JSON: acknowledged (redelivery cannot fix it)") +
delivery_id + duration. This journal is the only place a redelivery storm becomes visible.
Secondary pattern: the audit insert is `.catch(log)` (`webhook.ts:41`) — journaling failure can
never 500 the request. Python: same `calls` table; insert in `try/except → log`.

### 33. Defensive truncation at every raw-payload storage boundary ✅
`poll-store.ts:88`, `webhook.ts:67` — quarantine writes slice raw bytes/text to 100_000 before
insert: forensics retained without DB row bloat. Python: `raw_text[:100_000]`.

---

## H. Poller / queue mechanics (beyond #5, #6)

### 34. Lease-based due-work claiming ⚠️
`poll-store.ts:43-68`, release at `:111-143` — single UPDATE claiming due sites
(`next_poll_at <= now()`, un-leased, past min-interval) `FOR UPDATE SKIP LOCKED`, stamping
`lease_owner`/`lease_until`; every terminal path clears the lease. Multiple workers, no
double-poll; crashed workers self-heal at lease expiry. SQLite: SKIP LOCKED drops (single-writer
makes the claim atomic) but keep owner+expiry columns for crash recovery.

### 35. Durable append + wakeup in one atomic statement ❌
`poll-store.ts:76-81` (`WITH ins AS (INSERT … RETURNING) SELECT pg_notify(…)`) — payload is the
row id, fires only at commit, so the processor can never wake for an unfetched row.
SQLite: no LISTEN/NOTIFY — invariant to carry is just "announce only after commit".

### 36. Poll cadence driven by business activity + hashed reconciliation phase ✅
`poll-store.ts:100-109`, `poller.ts:49`, `test/unit/poller.test.ts:188-215` — 30 s poll while a
connector is charging or a session is open, 120 s idle: spend vendor calls where data moves.
Deep reconciliation scheduled at a per-site hash phase so 47 sites provisioned in the same minute
spread across the hour (≤4 due/minute) — the test literally asserts the spread.

---

## I. Billing (beyond the covered blocks)

### 37. Never-re-bill is a two-latch check ✅
`apply.ts:274-278` — skip `finalizeSession` when `billing_status === 'voided'` **or**
`energy_method === 'manual_review'`. The second latch matters: after an operator bills a held
session, `billing_status` returns to `charged`, so status alone can't distinguish "billed
normally" from "billed by override" — `energy_method` is the durable marker of operator intent.
Late facts still merge (times/registers written first, `apply.ts:243-271`) and return `applied`
with reason "not re-billed" (`review.test.ts:93-103`). Conflicting corrections on merged fields
 quarantine upstream (`apply.ts:230-232`).

### 38. Operator decisions = append-only history rows with an override snapshot ✅
`migrations/009_session_review.sql:13-28`, `review.ts:86-89` — `session_reviews` stores
`previous_status`/`previous_reason` (the exact state the decision replaced), `reviewed_by`, a
forced note (`CHECK length BETWEEN 5 AND 500`), and a cross-field invariant
`CHECK ((action='bill') = (energy_wh IS NOT NULL))` — a bill decision can't exist without an
amount. No UPDATE/DELETE grant + `FORCE RLS`. All portable as table shape + CHECKs.

### 39. One-decision gate: second concurrent review gets 409 ✅
`review.ts:54-59`, test `review.test.ts:112-118` — single-decision enforced under row lock
(`FOR UPDATE OF se`); SQLite equivalent: `UPDATE … WHERE billing_status='needs_review'` +
affected-rows check, or `BEGIN IMMEDIATE`. Error model `ReviewError`: 403/404/400/409 distinct —
another operator gets **404** ("no such session on your network"), not 403, so existence doesn't
leak across tenants.

### 40. Review commits first; statement re-issue is best-effort, one-way ✅
`server.ts:357-379` — after the review returns, re-issue the day's statement only if one exists,
catching settlement errors into `{status:'error'}` in the payload; never fails the request. The
decision is committed and stands on its own; a settlement problem can never undo operator work.
Two-transaction choreography, deliberately one-way. (Note: re-issue only when a statement already
exists — `force=false` until after grace.)

### 41. Settlement readiness gated by a data watermark, not wall clock ✅
`settlement.ts:64-78` — typed `not_ready` with a specific reason per check: local day end +
grace; zero sites with NULL high-water mark; **`min(high_water_mark)` across all poll-state rows
past local midnight** — that last one is "the data for that day is actually in". `force` bypasses
for operator-triggered re-runs (which is how a review can re-issue immediately).

### 42. Concurrent settlement serialized on a scope-string advisory lock ❌ (idea)
`settlement.ts:50` — `pg_advisory_xact_lock(hashtext('settlement:' + operator + ':' + date))`,
transaction-scoped, auto-released. Paired with the checksum short-circuit, a redundant concurrent
run returns `unchanged` instead of double-issuing. SQLite: `BEGIN IMMEDIATE` suffices; carry the
scope-string key idea for the Postgres swap.

### 43. Held and voided contribute counts, never amounts ✅
`settlement.ts:87-104,23-34,143-160`, test `review.test.ts:52-53` — held/voided queried and
counted separately from charge totals; a day with 0 charge lines and 2 held sessions still gets a
v1 statement with `heldCount: 2` — the ledger never silently omits a day or pretends money-
complete. Void moves held→voided counts in v2; re-run returns `unchanged`.

---

## J. API / ops surface

### 44. Stateless token; revocation = TTL; streams enforce exp server-side ✅
`auth.ts:12-27,43-47`, `server.ts:485-489` — JWT with `sub`/`role`/`operator_id`; `operator_id`
from the token is the only tenancy source. No jti/blacklist/refresh: TTL 8h, and the one active
enforcement is SSE streams checking `exp` → send `expired` event and close. `/dev/token` mint
endpoint gated by `DEMO_MODE`. Portable as a per-request claims dict feeding query filters.

### 45. Inverted newest-N window + global counts, dedicated review filter ✅
`server.ts:408-433,296-302` — no offset pagination: select newest N DESC in a subquery, re-sort
ASC for display, plus `total` and per-status counts over the whole population (long logs never
freeze the UI). `?status=needs_review` exists so a busy network can't push the review queue out
of the newest-N window. Limit clamp: `Math.min(Math.max(Number(q.limit ?? 200) || 200, 1), 1000)`
— NaN-proof via `|| default`. Verbatim-portable SQL.

### 46. Fail-fast typed env config, split per DB role ⚠️
`config.ts:1-30` — `str/num/bool` helpers throw on missing/non-numeric at first use; defaults
declared as dev-only. Three separate DB URLs (ingest BYPASSRLS / api without / owner) make the
privilege split structural at connection level, not per-query flags. Python: 15-line helpers.

### 47. Geocoding failure is a human queue, not retries ✅ (adapted)
`geocoder.ts:38-44,142-171`, `server.ts:552-592` — no backoff/async enrichment: first-hit-wins
chain at bootstrap (manual override → cache → provider → postal gazetteer), every result carries
`precision`/`source`/`confidence`/`note` surfaced in the API. Failure sets
`geocode_status='unresolved'` with a readable reason: site stays monitored + billed, just never
on the map. Human pin = single-transaction upsert into both tables.

### 48. False-precision refusal in the geo model ❌ (carry the decision)
`coverage.ts:7-31,225-231,249-261` — density endpoint refuses H3 resolutions finer than
~36 km² with the error size of the pin as the message (postal pin ±2 km ⊂ finer cells = fake
precision); cells flagged `uncertain` when the distance verdict depends on pin accuracy near the
threshold; static gap vs live gap (nearest-charger-available) distinguished; disclaimers "supply
side only, no demand data".

### 49. Migration runner: advisory lock, one tx per file, applied-names table ✅ (partially)
`db/migrate.ts:7-41` — forward-only sorted `.sql` files, each its own BEGIN…COMMIT, name recorded
in `schema_migrations`; concurrent runners serialized by session advisory lock. No checksums, no
down path. Role passwords provisioned outside migrations (no secrets in SQL files);
`pauseTelemetryPolicies` so retention jobs can't delete demo data. SQLite: `PRAGMA user_version`
or applied-names table; single-writer replaces the lock.

### 50. Archiver: cursor column, deterministic keys, stop-on-first-error ⚠️
`archiver.ts:9-38` — batches 50 rows with `processed_at IS NOT NULL AND archived_at IS NULL`,
S3 put under deterministic key `raw/{source}/{conn}/{yyyy}/{mm}/{dd}/{inbox_id}.json` then marks
`archived_at` per row (at-least-once-safe, no dead-letter), runs **outside** the apply path (S3
outage can't delay ingest), and on storage trouble `break`s instead of hammering per-row
retries. Cursor = flagged column, not offset. Portable: same key as a file path.

### 51. Error-envelope discipline + path-fuzzing-resistant auth + honest 404s ✅
`server.ts:78-86,632-649` — every failure is `{error: string}` JSON with a fix-it message
("send {action:…}; the note (5-500 characters)…"). Auth matches framework-matched routes, not raw
URLs (case-insensitive, url-decoded variants can't slip past a `startswith('/v1/')` gate); the
not-found handler still demands auth on unknown /v1 paths; 404 separates JSON API paths from
HTML dashboard redirects. FastAPI: one dependency matching `request.scope["route"]`.

### 52. Shutdown order: end SSE subscribers before stopping the change feed ⚠️
`bin/api.ts:30-37`, `server.ts:56,480` — SIGTERM: `app.close()` **then** `changes.stop()`, with a
preClose hook terminating open streams (open streams prevent process exit). Also: SSE
backpressure guard — `writableLength > 1MB → drop client`. Uvicorn gives signal shutdown but you
must register your own lifespan teardown for StreamingResponse.

---

## K. Fake vendor & fixtures

### 53. Identity-hashed randomness — determinism by construction ✅
`fake-csms/live.ts:113,174-176` — choices keyed by what they're about:
`hash01([seed, ...parts])` (sha256) for out-of-stream choices (batch index, event id), per-
connector `mulberry32(hashSeed(seed, id))` for session physics. Re-deriving `advanceTo()` from a
restarted process yields identical output. Plus honest fake: register baseline grows with
calendar time so a fake restart "can never look like a meter reset"
(`live.ts:99-102`), nothing back-dated (`:215-224`, `fake-live.test.ts:139-141`).

### 54. Scripted-scenario / live-sim split with a completion handshake ✅
`server.ts:82,126-177` — pilot sites replay fixtures from a poll counter + `script` flags;
synthetic sites get the LiveSim; live webhooks start only after scripted webhooks finish (waits
for stub poll pages to be consumed); live sim never touches pilot sites — the 16-outcome
acceptance test stays stable with or without load. `/healthz` exposes script state so the demo
waits for completion instead of sleeping (`scripts/demo.sh:19-29`).

### 55. Realistic vendor failure shaping in the simulator ✅
`live.ts:179-213,272-293` — webhooks batched into 15 s event-time windows held 5-45 s, shuffled
within batch, occasionally duplicated 10-40 s later, occasional malformed event, 2-5% poll-only
late arrivals (rates via compose env, `docker-compose.yml:126-136`). Receiver outage: capped
queue (`MAX_QUEUED_BATCHES=200`, `MAX_IN_FLIGHT=4`), 5 backoff attempts then drop — poll path
still carries every event. Honest 429s with computed Retry-After, cursor continuations exempt,
scripted failures excluded from the rate-limit counter. **Nothing** in the vendor is accidentally
unfair; every unfairness is deliberate and configurable.

### 56. Synthetic catalog adversarial by design ✅
`seed/synthetic-pilot.json:2-4`, `seed/gazetteer.json` — deterministic expansion to 50 sites/220
chargers around real postal codes with **no coordinates** (geocoder must do work); exactly three
sites unresolvable on purpose. Geocoder test asserts `/false precision/` on `?res=7`
(`coverage.test.ts:53-63`).

---

## L. Tests, migrations, docs

### 57. Volume test = correctness under accumulation, not a benchmark ✅
`volume.test.ts:25-91` — small load (minute-apart events, 300:1 synthetic noise) but the claims
are behavioral: `limit=50` page shows exactly the newest rows; `total > 300` with counts
summing; pilot evidence intact by default; scripted 429/500 stay visible in "notable" against
the flood. The `synthetic` flag is a row column (`010_live.sql:2-8`: "the flag lives on the row
rather than in a join on every query") so views filter noise by index.

### 58. Latency SLI ownership encoded in a test ✅
`latency.test.ts:42-58` — pipeline-latency histogram observes only fresh-path events; a
reconciliation-recovered event increments `reconciliationMissed` instead, so a routine re-read
can't inflate latency or page anyone; `/v1/freshness` applies the same rule. Enabler:
`processed_at DEFAULT clock_timestamp()` (010_live.sql:9-10). Python: record wall-clock at the
write, explicitly.

### 59. Route-contract tests at the HTML/JSON boundary ✅
`routes.test.ts:26-99` — case-insensitive page paths, unknown pages redirect to dashboard while
API/system paths keep JSON 404, token check fires *before* the 404 on `/v1/*`, route params NOT
case-folded (`/webhooks/csms/CSMS-MAIN` → 404). Behavioral, not spec-derived. Note: FastAPI
matches case-sensitively by default — reproduce case-insensitivity only if you adopt the same
HTML/JSON split.

### 60. Alert rules unit-tested in CI ✅ (only if /metrics ships)
`ops/prometheus/rules.test.yml` + CI job — each alert asserted to fire with exact labels and to
stay silent when idle, including the `le="1"` vs `le="1.0"` bucket-label spelling bug. Adopt
symmetric with metrics: `/metrics` day one → rules-test file day one.

### 61. Migration constraint vocabulary worth lifting into raw sqlite3 ✅
- Cross-column CHECKs: `(geocode_status='resolved') = (location IS NOT NULL)` (002); 
  `(action='bill') = (energy_wh IS NOT NULL)` (009).
- Exactly-once via `UNIQUE (connection_id, session_id)` **plus composite FK** to the parent
  (005_billing.sql:31-33) — the DB-side twin of the uniqueness test.
- Partial index `ON csms_inbox (inbox_id) WHERE processed_at IS NULL` (003:20-24) — sqlite3
  supports partial indexes.
- Enum evolution = drop-and-recreate the named CHECK constraint (009:4-6).
- Append-only by grants with re-grant on later migrations (006, 009:27-29,39) — in SQLite this
  becomes the separate ingest-vs-API code-path discipline.
- sqlite3 note: `PRAGMA foreign_keys=ON` required — FKs are off by default.

### 62. Side-effect injection makes timing code deterministic ✅ (extends #19)
`poller.test.ts:96-110` — inject `clock` (fixed NOW), `sleep` (collected into `sleeps[]` and
asserted — the 429 test asserts `sleeps` is *empty* to prove no retry burst, backoff test bounds
`sleeps[0]` to jittered <500 ms), `random` (pinned), `fetchFn` (scripted queue). Timing and
jitter become exact. Python: constructor-inject `clock`, `sleep`, `random`, httpx transport.

### 63. KPI docs as floor-vs-ownership table ✅
`docs/01-architecture.md:371-389,512-535` — per signal: target, "vendor floor (event→receipt)",
"GridWatch budget (receipt→screen)", "Achievable end-to-end?" — refusing to promise the vendor-
batched P99.9, vendor lag split as a separate renegotiation metric, "show data age on every
tile". SLI table with an Owner column; claims only what the slice ships; browser render beacon
uses a monotonic clock to avoid clock-offset math. Presentation portable as-is.

---

## M. Checked and NOT found (don't invent these, and mention their absence)

- No replay protection in the signature scheme (no nonce/timestamp header; idempotency lives in
  the inbox layer). No signature-result taxonomy beyond 401.
- No `schema_version` field on vendor envelopes; no envelope round-trip spec test.
- No ETags/conditional requests; no cursor pagination with next-links (newest-N only).
- No rate limiting beyond the (simulated) vendor's own 429; no idempotency-key headers on writes.
- No security headers (HSTS/CSP) on the API.
- No energy-conservation reconciliation (statement totals == charges, but never independently
  re-verified in a test); no statement↔charge drift check at read time.
- No un-billing/credit-note path — only `needs_review` can be voided; wrongly billed normal
  sessions stay billed. No partial-settlement or site-level statements; no tax/FX (declared out
  of scope).
- No review idempotency distinct from the one-decision constraint (replay → 409).
- No mid-session tariff proration (single point-in-time lookup).
- No property-based/fuzz tests; no fixture builders (verbatim wire JSON stubs); no snapshot
  tests; no CI matrix; no Testcontainers-style lifecycle (fixed shared DB, drop/recreate,
  `fileParallelism: false`).
- No healthz deeper than readyz checking the DB; no request-logging middleware (framework
  logger); no checksum verification of applied migrations.

## Priority for qwello (part 2 — ordered, post-#24 list)

1. **#29 + #30 + #27/#28** — rejection taxonomy with identity salvage, gated unknown types,
   dual ts (UTC + raw) with offset-required grammar. Cheap, high signal in ingest.
2. **#37 + #38 + #39** — two-latch never-re-bill, append-only review history with CHECK
   invariants, 409 one-decision gate, 404-vs-403 tenant hygiene.
3. **#10** (main list HWM) + **#41 + #43** — watermark-gated settlement with typed not_ready;
   held/voided as counts.
4. **#25 + #26 + #32 + #33** — secret-list HMAC, strict decode grammar, vendor-call journal
   (outcome + handling, non-blocking insert), 100 KB truncation.
5. **#45 + #51** — newest-N window + global counts + review filter; `{error}` envelope +
   route-aware auth.
6. **#53–#56** — deterministic fake vendor: identity-hash randomness, scripted/live split,
   shaped failures. This is what makes the permutation tests (#20) meaningful.
7. **#61** — sqlite3 migration vocabulary: cross-column CHECKs, composite FK, partial indexes,
   `PRAGMA foreign_keys=ON`.
8. **#62** — inject clock/sleep/random into the poller; assert on collected `sleeps`.

## Future work (qwello build — ringkasan sederhana)

1. **Vendor jangan dipercaya** — data sama bisa datang 2×, telat, atau acak. Natural-key PK +
   `ON CONFLICT DO NOTHING`; merge pakai event-time yang hanya maju.
2. **Reject dengan penjelasan** — event rusak disimpan sebagai structured data: alasan mesin,
   detail manusia, potongan ID (charger attribution). Tidak pernah buang diam-diam.
3. **Duit jangan dobel & jangan nebak** — 1 charge per sesi lewat UNIQUE constraint di DB
   (bukan di kode); energi yang melanggar fisika ditahan untuk review; keputusan operator =
   riwayat append-only dengan snapshot yang dioverride; never-re-bill dua latch.
4. **Settlement = watermark + checklist** — settle hanya jika high-water mark semua site lewat
   local midnight; held/voided muncul sebagai count, bukan amount.
5. **Ujian yang membuat beda** — event dijalankan di semua urutan (permutation convergence),
   golden outcome ledger, fake vendor deterministik (identity-hashed seed) supaya test never
   flaky.
6. **Dokumentasikan yang TIDAK ada** (section M) — replay protection, ETag, un-billing — jadi
   batas solusi bisa dijelaskan di presentasi.

Semua pola punya padanan Python 3.12 + FastAPI + sqlite3; ikuti urutan prioritas di atas
(part 1) dan daftar part-2 ini.

## Known limits of this pass

- Four parallel agents, each scoped to its file list; billing agent read apply.ts/processor.ts
  but not poller internals; ingest agent's lease mechanics come from poll-store.ts + tests
  (mid-pagination lease renewal unconfirmed); SSE backpressure got one line from the API agent.
- The main study's caveats still stand (vendor-config tuning unaudited, migrations beyond 003/004
  unverified by the first pass — #61's constraint citations come from this pass and were read
  directly).
