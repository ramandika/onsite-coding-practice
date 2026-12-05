# EV charging behavior & data transmission — fact sheet (2026-12-04)

Facts gathered from OCPP spec-anchored sources + vendor API docs + local prep notes.
Tag legend: **(a)** spec-mandated · **(b)** common industry practice · **(c)** vendor claim.
Sources listed per section; local-note citations are `filename:line`.

---

## 1. What a charge point sends to the server

**OCPP 1.6J Core profile, CP → CSMS:**
- `BootNotification` (charge point identity, model, firmware) → response carries `status`
  (Accepted / Pending / Rejected), `interval`, `currentTime`. Until Accepted (and also while
  Pending) the CP sends
  **no CP-initiated requests, BootNotification retries only** (while `Pending` it still answers
  CS-initiated requests). `currentTime` is the clock-skew sync hook. (a)
  — https://ocpp.md/ocpp-1.6j/
- `Heartbeat` every `HeartbeatInterval` (the interval is configured by the CSMS in the boot
  response or via `ChangeConfiguration`; **no spec default** — practice: ~60 s cellular,
  180–300 s Wi-Fi/Ethernet). (a/b)
- `StatusNotification(connectorId, status)` — 9 statuses: Available, Preparing, Charging,
  SuspendedEVSE, SuspendedEV, Finishing, Reserved, Unavailable, Faulted;
  `MinimumStatusDuration` limits churn. (a)
- `Authorize` (optional) — idTag auth check before start. (a)
- `StartTransaction(connectorId, idTag, meterStart, timestamp)` → **the CSMS assigns the
  `transactionId` in the response**; the CP does not know it until the answer arrives. (a)
- `MeterValues(transactionId, sampledValue[])` — measurands: `Energy.Active.Import.Register`
  (cumulative Wh), `Power.Active.Import`, `Current.Import`, `Voltage`, `SoC`, `Temperature`;
  each sample **optionally** carries `context` (default Sample.Periodic; also Transaction.Begin,
  Sample.Clock, Transaction.End), `location`, `unit` — 1.6 field name is `unit`;
  `unitOfMeasure` is the 2.0.1 name. Sampling is governed by `MeterValueSampleInterval` (0 = disabled)
  and `ClockAlignedDataInterval`. (a)
- `StopTransaction(transactionId, meterStop, timestamp, reason)` — reasons include
  EVDisconnected, Remote, Reboot, DeAuthorized. (a)

**OCPP 2.0.1 collapses transaction reporting into one message:**
- `TransactionEventRequest`, `eventType` ∈ {Started (exactly once), Updated (zero+),
  Ended (exactly once)}, required `timestamp`, `triggerReason` (Authorized, CablePluggedIn,
  MeterValuePeriodic, EVCommunicationLost, RemoteStop, …), **per-transaction `seqNo` (a
  required field)**
  (lets the CSMS detect missing messages), optional **`offline` flag**, `transactionInfo`
  (transactionId, stoppedReason), embedded `meterValue[]`. (a)
  — OCPP 2.0.1 Part 2 §1.60, e.g. https://ocpplab.com/docs/guides/ocpp/2-0-1/actions/transaction-event

**Ingest consequence** (local note): 1.6 = separate messages joined per transactionId;
2.0.1 = self-ordering snapshot stream. Normalize both to an internal event model.
(`qwello_research_2026-12-02.md:144,182`; message-shape note only `system_design_2026-12-02.md:82-85`)

Vendor default example — Zaptec Go/Go2, OCPP 1.6J (c): HeartbeatInterval 86400 s
(Zaptec's listed default; CSMS can override per spec), ConnectionTimeOut 180 s, MeterValueSampleInterval 0 (disabled by default),
TransactionMessageAttempts 3, TransactionMessageRetryInterval 60 s, WebSocketPingInterval 10 s.
— https://docs.zaptec.com/docs/zaptec-go2-ocpp-16j-supported-configuration-keys

## 2. Offline mode

- **OCPP 1.6 §3.7 is normative (Edition 2): the CP MUST queue transaction-related messages**
  (StartTransaction, StopTransaction, transaction MeterValues) and replay them **in chronological
  order** on reconnect; new non-transactional messages MAY be delivered immediately without
  waiting for the queue (no discard/summarize mandate in the spec) — queue mechanics/size are
  vendor-implemented. (a)
  — https://ocpp.md/ocpp-1.6j/ , https://hashtech.com/blog/ocpp-1-6-start-stop-transaction
- **Offline session shape**: no `transactionId` while offline → on reconnect the CP sends
  StartTransaction first, gets the ID, then sends queued MeterValues + StopTransaction — so
  **start + stop can land seconds apart for a session that happened hours earlier**. (a)
- **Queue goes to flash, not RAM** — a reboot must not lose the session; the classic failure is
  "session missing from invoices". No standard queue-size limit; vendor-specific. (b)
  (`qwello_research_2026-12-02.md:152`)
- **Retry-until-drop**: a failed message (CALLERROR or no answer) is retried per
  `TransactionMessageAttempts` × `TransactionMessageRetryInterval` (spec describes increasing
  backoff); after exhaustion the charger **may discard the message**. (a)
  — https://www.evtivity.com/docs/csms/station-configurations-ocpp16/
- **2.0.1 adds what 1.6's queueing rule lacks: the `offline` flag + per-transaction `seqNo`** —
  use case E11 "Connection Loss During Transaction": E11.FR.01 queue TransactionEventRequests
  while offline; E11.FR.02 resend with `offline=true` on restore. Conformance test: OCTT
  **TC_E_40_CS** (covers E11.FR.01/02/06); **TC_E_43_CS is use case E12**, not E11 (transaction
  during an offline period). (a)
  — https://ocpplab.com/docs/guides/ocpp/2-0-1/test-cases/tc-e-40-cs
- **Offline authorization**: 1.6 keys `LocalAuthorizeOffline`, `LocalPreAuthorize`,
  `AllowOfflineTxForUnknownId`, `AuthorizationCacheEnabled`, `LocalAuthListEnabled`;
  auth data from the CSMS-managed Local Authorization List (`SendLocalList`, versioned,
  `GetLocalListVersion`) and the CP's Authorization Cache (`ClearCache`). 2.0.1 moves the same
  concepts into the device model: `AuthCtrlr.LocalAuthorizeOffline`, `OfflineTxForUnknownIdEnabled`
  (note: not "OfflineTxForMaximumAvailable"). (a)
  — https://ocpptools.renozix.com/learn/ocpp-offline-behavior/
- **The business trade-off while offline**: allow free energy vs refuse a valid driver. OCPI
  encodes this per token: `ALWAYS / ALLOWED / ALLOWED_OFFLINE / NEVER` (`NEVER` needs a realtime
  authorize call with second-level SLA). If a token becomes invalid mid-session, still record it
  (`StopTransactionOnInvalidId`). (a + local notes `qwello_research_2026-12-02.md:156,168`)
- **Backfill after reconnect**: queued messages replay in chronological order with their
  **original event timestamps**; a StartTransaction from 6 hours ago is normal after an outage —
  the CSMS must accept late messages regardless of age ("accept first, fix later").
  Rejecting means the session never bills. (`qwello_research_2026-12-02.md:152,180`)

## 3. Reconnect behavior

- **OCPP 1.6 defines no reconnect rule** → chargers retrying at fixed intervals fire
  simultaneously after a server-side outage = thundering herd ("the second outage"). (a/absence)
- Charger-side fix: exponential backoff + random jitter + cap; **2.0.1 standardizes it** via
  `OCPPCommCtrlr.RetryBackOffWaitMinimum`, `RetryBackOffRandomRange`, `RetryBackOffRepeatTimes`. (a)
- CSMS side: rate-limit the accept path, bound the BootNotification pool, answer `Pending` +
  interval when overloaded — never time out silently (silent timeouts make every charger retry
  synchronously). (`qwello_research_2026-12-02.md:153,181`, `system_design_2026-12-02.md:191`)
- WebSocket keepalive both versions: config key `WebSocketPingInterval` (0 = off; a positive
  value means the **charge point (client)** sends the pings — with 0 there may be no ping
  or the server initiates). A charger can **look connected while its socket is dead** (expired
  NAT on 4G); liveness = ping/pong + Heartbeat + last StatusNotification, "offline after
  2 missed intervals". (a + local notes `qwello_research_2026-12-02.md:154`)

## 4. Transmission failure semantics end-to-end

- **OCPP delivery is at-least-once by design** (retries per attempts × interval, then drop).
  Therefore: a CSMS must accept retransmitted StartTransaction without opening a duplicate
  session, and must **answer unknown transactionIds in StopTransaction (log + reconcile), never
  error** — an error makes the charger retry forever and blocks the whole queue behind it. (a/practice)
  — https://hashtech.com/blog/ocpp-1-6-start-stop-transaction
- **OCPP 1.6 defines no dedup** → the CSMS must be idempotent. Natural keys: duplicate
  StartTransaction `(charge_point_id, connectorId, idTag, meterStart, timestamp)` → **return the
  old transactionId** (not a new transaction, not a 4xx); a second StopTransaction for a closed
  session → ACK & ignore; MeterValues dedup key `(transactionId, timestamp, measurand)`. (a/practice)
  (`qwello_research_2026-12-02.md:149`, `quiz_techstack`)
- **Queue on the wire**: queued offline messages arrive late, in order, bunched after reconnect.
  Even "at-most-once" vendors can deliver out of order — Plugsurfing documents a stream where
  `SESSION_START_FAILED` may be **followed by** `SESSION_STARTED` (first start attempt fails at
  the CPO, a retry succeeds) — a late *success* after an earlier failure, not a late failure. (c)
- **"Ack first, process later" is an anti-pattern** — "respond 200 first, persist later" gives no
  at-least-once guarantee for the persist step; write to inbox + commit THEN ack; on write
  failure return 503 so the vendor's redelivery retries for you. Signed-but-malformed payload →
  ack + quarantine (**redelivery can never fix a malformed payload**). (b/practice)
  (anti-pattern `ocpp_coding_patterns_2026-12-02.md:48-50`; correct persist-then-ack pattern
  `gridwatch_coding_patterns_2026-12-02.md:104-109`)
- **Same id, different payload = vendor bug** → quarantine as `conflicting_duplicate`, never
  silently drop or overwrite; corrections come as a NEW event with a NEW id. (b/practice)
  (`QUESTIONS.md:12-14`, `gridwatch_coding_patterns_2026-12-02.md:23-24`)
- **Missing stop event (stale session)**: close stale sessions explicitly with a status after a
  timeout, keep them correctable if the stop turns up later. Late-priced events can arrive
  **hours to days** after the session (Plugsurfing SESSION_COMPLETE waits for the CPO CDR). (b/c)

## 5. Vendor push-API patterns (webhook flavor)

- **Plugsurfing Drive API** (c): session-event webhooks — 7 types: `SESSION_STARTED`,
  `SESSION_STOPPED`, `SESSION_PROGRESS`, `SESSION_COMPLETE`, `SESSION_START_FAILED`,
  `SESSION_FEE_INCURRING`, `SESSION_STOP_FAILED` — are sent **once, without retries, not
  guaranteed**;
  CDR-forwarding webhooks are retried **nightly up to 7 days** reusing the same `requestId`
  (so consumers dedupe on it); HMAC-SHA512 signature over the raw body. Events may be
  out of order.
  — https://developer.plugsurfing.com/docs/drive-api/webhooks , .../events.md
- **Enode** (c, via Hookdeck): webhooks retried over 24 h with increasing intervals, then dropped
  and the webhook deactivated; at-least-once so the same event can arrive twice — dedupe on
  event id. — https://hookdeck.com/webhooks/platforms/guide-to-enode-webhooks-features-and-best-practices
- **Generic practice** (b): providers deliver at-least-once with exponential backoff until a 2xx;
  duplicates are expected; handlers must be idempotent.
  — https://hookdeck.com/webhooks/guides/webhook-delivery-guarantees , https://www.svix.com/resources/webhook-university/reliability/webhook-delivery-guarantees/

## 6. Time & ordering

- OCPP timestamps are **UTC ISO 8601 with Z**; never localize before computing durations;
  timezone conversion only at tariff boundaries (per-event hour in the site's timezone).
  Wall-clock/DST handling mis-sizes durations. (`qwello_research_2026-12-02.md:155`)
- **Event time vs receive time**: sort at read by `(transactionId, event ts, arrival order)`, never
  by receive time — offline/queued sessions would bill as seconds long if billed by server time.
  Keep both timestamps (`ts` vendor / `received_at` server) as the skeleton schema does.
  (`schema.sql`, `qwello_research_2026-12-02.md:150`)
- **Clock skew detection**: via the `currentTime` returned by BootNotification/Heartbeat;
  suspicious skew checked together with reboot-mid-session (`reason: Reboot`) and meter reset. (a)
- **Billing energy = `max(register) − meterStart`** (absolute register delta), never a sum of
  deltas and never MeterValues samples — samples are for graphs/smart charging. (b)
- 2.0.1 `seqNo` gives per-transaction ordering + gap detection at the CSMS; 1.6 gives nothing —
  ordering must be resolved at read time. 2.0.1 `GetTransactionStatus` answers whether the
  transaction is still ongoing **and** whether its messages are still queued — late arrival
  is a first-class concern. (a)
- **Dedup-key stability**: the dedup key must be stable across identical retries — if any
  server-side timestamp enters it, one vendor retry produces two rows. (`strong_python_signals_2026-12-02.md:146-147`)
- Vendor-lag attribution: histogram vendor lag (`server_time − event_ts`) separately from
  platform latency (`received_at → processed_at`): "delay is attributed to whoever owns it".
  (`gridwatch_coding_patterns_2026-12-02.md:210-217`)

## 7. Trouble → what actually happens (cheat table)

| Trouble | Actual behavior |
|---|---|
| Offline mid-session | CP keeps charging via local auth list/cache; queues to flash; replays in order with `offline=true` (2.0.1) and original timestamps on reconnect |
| Transmission failed | CP-side retry loop (attempts × interval, increasing backoff), then message **discarded**; duplicates land on the server → ingest must be idempotent |
| Never received a stop | Known mode: close stale sessions explicitly, keep correctable when the stop eventually arrives |
| Duplicates | Normal, not exceptional — same id/natural key reused; `ON CONFLICT(event_id) DO NOTHING`; same id + different payload = quarantine |
| Out-of-order / late arrivals | Normal after reconnect and for priced CDRs (hours–days); resolve order at read using event time; accept events regardless of age |
| Server outage / restart | All chargers reconnect simultaneously unless backoff+jitter; CSMS can answer `Pending` + interval when overloaded |
| Charger connection dead but "online" | Expired NAT on 4G etc.; detected via missed heartbeats/pings ("2 missed intervals"), not TCP state |

## Sources

Primary-anchored — **spec PDFs parsed 2026-12-04** (OCPP 1.6 Edition 2 + OCPP-J 1.6, mirrored
in the mobilityhouse/ocpp GitHub repo, not fetched from openchargealliance.org directly), plus
secondary mirrors:
- https://ocpp.md/ocpp-1.6j/ · https://ocpp.md/ocpp-2.0.1/
- https://ocpplab.com/docs/guides/ocpp/2-0-1/... (TransactionEvent, TC_E_40/43)
- https://www.evtivity.com/docs/csms/station-configurations-ocpp16/ (1.6 config-key tables)
- https://ocpptools.renozix.com/learn/ocpp-offline-behavior/

Vendor / practice:
- https://hashtech.com/blog/ocpp-1-6-start-stop-transaction
- https://developer.plugsurfing.com/docs/drive-api/webhooks · .../events.md
- https://docs.zaptec.com/docs/zaptec-go2-ocpp-16j-supported-configuration-keys
- https://hookdeck.com/webhooks/guides/webhook-delivery-guarantees , svix.com equivalent

**Unverified / open**: no authoritative numeric default for `TransactionMessageAttempts`,
`TransactionMessageRetryInterval`, or offline-queue size — vendor- and config-specific.
OCPP 2.0.1 device-model retry defaults not confirmed from the OCA primary PDF.
