# SAP e-Mobility CS simulator — coding patterns & concepts

Source: https://github.com/SAP/e-mobility-charging-stations-simulator (clone @ `/tmp/sap-cs-sim`, 2026-12-02, `main`).
Charging-station-side OCPP 1.6 + 2.0.1 fleet simulator, TypeScript/Node, ~200 files. Findings from 5 code-reading passes by area (station core, OCPP layer, workers, config, UI server). Line refs valid as of 2026-12-02, will drift.

## A. Transport & protocol layer (most exam-relevant)

1. **Message-id → promise registry** — Outbound CALLs park a pending-response callback in a `Map<messageId, handler>`; inbound CallResult/CallError resolves it; unknown ids rejected, duplicate inbound ids guarded. The universal async request/response correlation pattern. (`ocpp/OCPPRequestService.ts:1373`, `ChargingStation.ts:2834`)
2. **Tagged-tuple dispatch + map-of-handlers** — Wire frames parsed once into `[2|3|4, …]`, routed by type; commands routed through `Map<Command, Handler>` populated in the constructor — command support is data, not if-chains. (`ChargingStation.ts:3538`, `OCPP16IncomingRequestService.ts:346`)
3. **Offline buffer with acknowledged-frame rehydration** — Unsent frames buffer as raw strings and drain on reconnect; frames the transport *accepted-but-ambiguous* are restored on close. An ambiguous delivery is never dropped *nor* duplicated — at-least-once without duplicates. (src/charging-station/ChargingStation.ts:602, :4000, ocpp/OCPPRequestService.ts:871)
4. **Reconnect by close-code semantics, not blanket retry** — Reconnect only if `started && !stopping && !closedByRequest`; exponential backoff **+ jitter**, retry loop re-checks an AbortSignal each iteration so stale retries abort cleanly. BootNotification retry reuses the server-provided `interval`. (`ChargingStation.ts:3463`, `:3689`)
5. **Compile-once schema validation + keyword→error-code mapping** — Table `command → compiled Ajv validator` built at construction; validation is one call per message. JSON-Schema keywords map to typed OCPP error codes (required→OccurrenceConstraintViolation, pattern→PropertyConstraintViolation…). Plus a strict-compliance escape hatch that skips validation for tolerant peers. Python analog: compile jsonschema validators once at import, map keyword→error. (ocpp/OCPPServiceUtils.ts:230, :3179)
6. **Context-scoped state instead of parameter threading** — Incoming handling runs under `AsyncLocalStorage` so any deep await resolves station state; Python analog: `contextvars.ContextVar` in FastAPI middleware. (ocpp/OCPPIncomingRequestService.ts:138)
7. **Builder-as-lookup** — Outgoing payloads filled by per-command switch with conditional-spread defaults (`...(!has(x) && {x: default})`) so caller values win. Cheaper than GoF Builder. (ocpp/1.6/OCPP16RequestService.ts:84)

## B. Concurrency & lifecycle

8. **Abort-loop with ownership handoff** — `while(start && !aborted)` over an `AbortController`; `finally` does teardown only if it still owns the controller entry — guards the stop→start race. Pairs with `interruptibleSleep` (sleep that wakes on abort) and **generation counters instead of timers** for cancellation (a request captures its generation; stale callbacks inert). (src/charging-station/AutomaticTransactionGenerator.ts:314, src/utils/Utils.ts:181, ocpp/OCPPRequestService.ts:58)
9. **Synchronous slot reservation** — Check-then-reserve capacity *synchronously* before any `await`, so concurrent fan-out can't over-allocate between check and response on a single event loop. Asyncio analog: reserve the counter before the first await. (src/worker/WorkerSet.ts:323)
10. **Per-type named async mutex + save coalescing** — Small `runExclusive(type, fn)` registry (flag + FIFO waiters), per-thread only (cross-thread needs path partitioning). File writes coalesce: later callers join the in-flight pending-save promise. (src/utils/AsyncLock.ts:25, ChargingStation.ts:4208)
11. **Jitter everything** — Every configured delay passes through ±10–20% asymmetric jitter against thundering-herd startup of hundreds of stations. (src/worker/WorkerUtils.ts:57)
12. **Graceful shutdown = ordered sequence + re-entrancy guard** — stop-in-flight → terminate workers → flush → persist state, with a `shuttingDown` flag on SIGINT. (src/charging-station/Bootstrap.ts:434)

## C. Durability & persistence

13. **Atomic write primitive** — one shared `write-tmp → fsync → rename` with cleanup-on-failure; *all* persistence flows through it. Corrupt state file ⇒ **delete-and-default** (fail-open) + version quarantine as `.bak`. (src/utils/FileUtils.ts:124, src/charging-station/BootstrapStateUtils.ts:43)
14. **Mutation-version waiter map** — Queue mutations bump a version; a debounced "save owner" commits it and resolves per-version waiters; callers await *exactly the durability of their own mutation* (re-check after enqueue). Alternative to per-write fsync. (ChargingStation.ts:1425, :2289)
15. **Transfer-on-removal** — Bounded-queue eviction moves the removed event's energy interval into a successor event or a carry bucket, so compaction never loses meter arithmetic. "Bounded buffer without data loss." (src/charging-station/TransactionEventQueueUtils.ts:475)
16. **Hash-gated persistence** — Template content-hash stamped into state; persisted sections win only when the hash matches, else the template regenerates. Runtime *status* is preserved either way — the "overwritten vs preserved on change" split. (ChargingStation.ts:2746, :2884)
17. **Hash-deduplicated writes** — Skip the write when the file's content hash is unchanged; single pending-write slot coalesces duplicates. (ChargingStation.ts:4189)

## D. Config & templates

18. **Layered config** — spread defaults ← file ← env, per section. (src/utils/Configuration.ts:230)
19. **Remap→migrate→validate→transform pipeline** — pure functions per file, each phase failing with structured field errors; ordered `$schemaVersion` migration chain; one deprecated-key remap table owned as single source of truth, run unconditionally. (src/utils/ConfigurationValidation.ts:180, src/utils/ConfigurationMigrations.ts:193)
20. **Hot-reload with coalescing + rollback** — rapid edits collapse into ≤2 reloads via reloading/pending flags; bad reload restores the previous snapshot; watch → invalidate cache → re-init. (src/utils/Configuration.ts:328)
21. **Derive-don't-reject validation** — half-specified configs get missing siblings derived; only impossible combinations error with structured field errors. (src/utils/ConfigurationValidation.ts:51)

## E. Multi-transport API

22. **One procedure registry, N transports** — `AbstractUIServer` owns auth/policy/lifecycle; ws/http/MCP subclasses only implement transport hooks. Same `[uuid, procedure, payload]` tuple protocol over every transport; uuid→handler map correlates async completion. (src/charging-station/ui-server/AbstractUIServer.ts:504)
23. **Access control as a decision object** — `allowed: true|false {reason, message}` discriminated union, memoized per request; zero-trust forwarded headers (deny on multi-hop/ambiguous, fail closed), fixed prologue order: access decision → rate limit → verdict; timing-safe credential compare with equal-length padding. (src/charging-station/ui-server/UIServerAccessPolicy.ts:99, src/charging-station/ui-server/UIServerSecurity.ts:27)

## F. Domain simulation concepts

24. **Deterministic stream-split PRNG** — Mulberry32 + FNV-1a label hashing: each random consumer gets its own seeded sub-stream (`deriveSeed(root, 'tx:17', 'INITIAL_SOC')`), so adding a consumer never shifts any existing stream — reproducible, crash-recovery-friendly randomness. (src/charging-station/meter-values/PRNG.ts:63)
25. **Physics-invariant modeling with provable bounds** — the coherent meter-value computer documents invariants as code-adjacent math (P recomputed from rounded V/I; monotone SoC ⇒ P=0 at 100%). (src/charging-station/meter-values/CoherentSampleComputer.ts:1)
26. **Realistic transaction modeling** — ATG: random inter-tx delay, `probabilityOfStart` coin flip, random duration, idTag chosen by pluggable distribution (round-robin/connector-affinity/random) — template for building a load harness. (src/charging-station/AutomaticTransactionGenerator.ts:337)

## Anti-patterns (don't copy)

- **4,800-line `ChargingStation.ts` god class** (WS + routing + transactions + persistence + timers); the newer `meter-values/` module split is the cure — go module-first.
- **~540-line send closure with ~10 mutable boolean flags** (`createPendingSendOperation`) — correct but unreviewable; use an explicit state enum.
- Positional tuple callbacks in Maps and `this as unknown as {...}` casts to reach private fields — self-inflicted type holes.
- Import-time side effects (file checks in `static {}` initializer) and sync IO on hot paths.
- Unbounded waiter queue in the async mutex — fine in a sim, DoS hazard in a request path.
- Deprecated transport kept as a parallel implementation (`UIHttpServer`), and MCP: one `McpServer` instance per *request* is mandatory (SDK `connect()` overwrites a transport field — naive singleton cross-talks under concurrency).

## Exam transfer notes

- **#1–#5** (correlation, dispatch, offline buffer, backoff+jitter, compile-once validation) map 1:1 onto Python asyncio / OCPP-CSMS work.
- **#13–#17** echo the SQLite skeleton conventions: atomic-ish writes, `ON CONFLICT(event_id) DO NOTHING` idempotency, ordering-at-read.
- **#8/#11** (abort-with-generations, jitter) are the two discipline tricks to remember under time pressure.
- Worker-threads mechanics (#9's pool internals, #22's transports) don't transfer to the exam stack.
