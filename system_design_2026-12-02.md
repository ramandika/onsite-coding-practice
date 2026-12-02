# Qwello System Design — arsitektur sistem lengkap

Rekonstruksi desain end-to-end sistem Qwello dari satu CPO (charge point operator), digabungkan dari: riset `qwello_research_2026-12-02.md`, praktik domain EV charging (OCPP/OCPI), dan stack yang terbukti dari job postings. Ini adalah **desain buatan sendiri** untuk latihan presentasi 30 menit — bukan klaim tentang internal asli mereka.

Pembacaan bukti: **[B]** = bukti publik (postingan/GitHub/news) · **[I]** = inferensi/praktik industri standar.

---

## 1. Scope — siapa adalah siapa

| Aktor | Peran | Sistem |
|---|---|---|
| **Charge Point (EVSE)** | hardware 22 kW AC, CP05–CP22, firmware bawaan | CPO milik Qwello **[B]** |
| **CSMS** (central system) | otak: OCPP server, ingest event, keputusan authorize, sesi | backend Qwello (Python/Rust, AWS) **[B]** |
| **Qwello app / kartu** | eMSP sendiri: find-charge-pay untuk pengemudi direct | backend Qwello **[B]** |
| **Partner eMSP app** | app provider lain; pengemudi mereka tetap bisa charge | pihak ketiga **[B]** |
| **Roaming hub** | clearing CPO↔eMSP (OCPI), satu integrasi → ratusan partner | pihak ketiga (nama = inferensi) **[I]** |
| **PSP / payment** | ad-hoc contactless, Apple/Google Pay, pre-auth | pihak ketiga (nama tak dipublikasi) **[B]** |
| **Pengemudi B2B fleet** | kartu per karyawan, 1 invoice bulanan, volume terms | **[B]** |

Poin struktural kunci: Qwello bermain **dua peran sekaligus** — CPO (memegang charger + tarif) dan eMSP untuk app-nya sendiri. Roaming adalah cara pengemudi *other* provider masuk ke hardware Qwello.

## 2. Big picture

```mermaid
graph TB
    subgraph field["Field — 19.500+ charge points, 8 negara"]
        CP["Charge Point 22 kW<br/>firmware: embedded Linux (Yocto)<br/>+ EVerest (Rust/C++) [B]<br/>MQTT antar modul [B]"]
    end

    subgraph cloud["Cloud — AWS + Terraform, Python + Rust [B]"]
        GW["OCPP WS Gateway<br/>charger = WS client<br/>auth TLS, rate-limit accept"]
        ING["Ingest / Event Store<br/>idempotent, at-least-once aman"]
        CORE["Core Domain<br/>authorize · session ·<br/>availability · tariff"]
        SETTLE["Settlement<br/>CDR generation<br/>(query-based)"]
        OUTBOX["Outbox relay<br/>push CDR/locations"]

        subgraph driverfacing["Driver-facing"]
            APP["Driver APIs<br/>app: availability, price,<br/>reserve 15 min, receipt"]
            AUTHN["Auth service<br/>RFID/app token → decision"]
            PAY["Payment<br/>ad-hoc pre-auth (PSP),<br/>fleet invoicing"]
        end
    end

    subgraph external["External"]
        HUB["e-Roaming hub<br/>OCPI: Locations, Sessions,<br/>CDRs, Tariffs, Tokens"]
        EMSP["Partner eMSP apps<br/>144 kartu/app [B]"]
        PSP["PSP / card scheme"]
    end

    CP -- "OCPP 1.6J / 2.0.1 (WebSocket)" --> GW
    GW --> ING --> CORE
    CORE --> SETTLE --> OUTBOX --> HUB
    HUB <--> EMSP
    CP -- "offline: local auth list + queue ke flash" --> CP
    APP --> CORE
    APP --> PAY --> PSP
    AUTHN -- "decision realtime (OCPP Authorize / OCPI authorize)" --> GW
    CP -. "heartbeat + StatusNotification" .-> GW
```

Prinsip aliran: **charger → CSMS satu arah event; CSMS → dunia luar via outbox.** Tidak ada logika bisnis di charger di luar keamanan offline (auth list + queue).

## 3. Charger & firmware (edge)

**[B]** Firmware = embedded Linux (Yocto) + **EVerest**; tim active upstream contributor; CTO Holger Rapp di EVerest TSC; MQTT antar modul (dari everest-rust README).

Tanggung jawab yang *harus* ada di charger, bukan di cloud:

| Fungsi | Kenapa harus dicharger |
|---|---|
| **Offline authorization** — Local Authorization List (versioned via `SendLocalList`) + auth cache + config `LocalAuthorizeOffline` / `AllowOfflineTxForUnknownId` | koneksi selalu bisa putus; keputusan gratis-vs-tolak adalah kebijakan bisnis yang di-push dari cloud |
| **Queue pesan transaksi ke flash** (bukan RAM) + retry `TransactionMessageAttempts`/`RetryInterval` | reboot/outage jangan hilangkan sesi → "session missing from invoices" |
| **Backoff+jitter reconnect** | `RetryBackOff*` di OCPP 2.0.1; tanpa itu 500 charger reconnect serentak = outage kedua |
| **Event-time timestamps UTC** | semua timestamp = waktu kejadian di charger, bukan waktu kirim |
| **Meter register persistent across reboot** | billing = meterStop − meterStart; register hilang = sesi tak bisa dibill |

EVerest relevan buat pertanyaan "kenapa bukan cloud-only": firmware harus otonom, dan fleet warisan multi-vendor (retrofit 191 EVBox [B], akuisisi Park & Charge) punya perilaku OCPP berbeda → framework yang bisa dinormalisasi.

## 4. CSMS — OCPP gateway + ingest

**Terminologi OCPP 1.6J** (fleet warisan [I]) **dan 2.0.1** (charger baru [I], EVerest mendukung keduanya). Pemakaian OCPP itu sendiri = BUKTI [B]: disebut di postingan EM Embedded ("OCPP, ISO 15118, Eichrecht, smart charging") + stack EVerest yang "mencakup OCPP" (slide CTO / Pionix) — yang tidak diketahui hanyalah versinya.

- 1.6: `BootNotification` → `StatusNotification` → `Authorize` → `StartTransaction` (CSMS assign `transactionId` di jawaban) → `MeterValues` → `StopTransaction`.
- 2.0.1: `TransactionEvent` (Started/Updated/Ended) dengan `seqNo` + `offline` flag — ordering builtin.

**Ingest harus tahan at-least-once** — dua masalah klasik:

1. **Dup StartTransaction** — charger kirim ulang karena connection drop sebelum jawaban. OCPP 1.6 tak mendefinisikan dedup → CSMS idempotent via natural key `(charge_point_id, connectorId, idTag, meterStart, timestamp)` → return `transactionId` lama.
2. **Out-of-order MeterValues** — simpan dengan event-time charger; urutan diselesaikan saat baca: `(transactionId, meter timestamp, arrival order)`; billing = `max(register) − meterStart`, bukan jumlah delta.

```mermaid
sequenceDiagram
    autonumber
    participant CP as Charger
    participant GW as OCPP Gateway
    participant ES as Event Store<br/>(idempotent)
    participant AUTH as Auth Service
    participant SESS as Session Core

    CP->>GW: BootNotification (identity, firmware)
    GW-->>CP: Accepted + heartbeat interval
    CP->>GW: Authorize(idTag)
    GW->>AUTH: realtime check (token valid? fleet? roaming token?)
    AUTH-->>GW: Accepted
    GW-->>CP: Accepted / Blocked / ConcurrentTx
    CP->>GW: StartTransaction(meterStart, timestamp)
    GW->>ES: INSERT (natural key) — ON CONFLICT: return existing txn id
    ES-->>GW: transactionId
    GW-->>CP: StartTransaction.confirmed(transactionId)
    CP->>GW: MeterValues(...) every interval
    GW->>ES: INSERT meter (unique: txn, ts, measurand)
    CP->>GW: StopTransaction(meterStop, reason)
    GW->>ES: INSERT stop → session CLOSED
    Note over ES,SESS: settlement = query atas ES + meter,<br/>bukan state machine terpisah
```

**Keputusan arsitektur ingest (kalimat siap pakai):**

> Di throughput Qwello (~19,5k CP, estimasi ~50–500 msg/s peak — order of magnitude), saya tidak memasang broker. Postgres inbox dengan unique key + `ON CONFLICT DO NOTHING` memberi idempotency dan atomicity dalam satu transaksi. Kafka masuk di 10x scale, multi-consumer replay, atau multi-region — bukan di 50 msg/s.

## 5. Core domain services

Monorepo + Bazel **[B]**, backend Python+Rust **[B]**, serverless di tempat yang cocok **[B]** → modular monolith / kecil-kecil service, bukan microservice farm.

| Service | Responsibility | Titik khas |
|---|---|---|
| **Auth** | token RFID/app/roaming → decision; push Local Auth List ke charger | token roaming = `NEVER` offline → realtime authorize SLA detik |
| **Session core** | sesi: `session_id` (UUID internal) ≠ `transaction_id` (OCPP, hanya unik per charger) → unique `(charge_point_id, transaction_id)` | soal favorit interviewer |
| **Location/availability** | model Location→EVSE→Connector; "Real-Time Availability" — mobil terparkir terdeteksi → status app | mapping OCPP connectorId ↔ EVSE uid perlu tabel (1 EVSE = 1 connector di OCPI) |
| **Tariff** | komponen FIXED / ENERGY (per kWh) / TIME (per menit, anti "nuisance parking", cap 3h/€3,60 [B]) / PARKING_TIME; `step_size` rounding; timezone site, DST per-jam | infra fee Qwello = komponen TIME OCPI langsung |
| **Smart charging/load mgmt** | dynamic load management di lokasi [B], reserve 15 min | backend yang decide, charger eksekusi |

Pemecahan Python vs Rust (**[I]** framing, bukan klaim): Python = velocity (APIs, settlement, integrasi partner); Rust = hot path yang jalan terus di fleet scale (OCPP protocol core, parsing MeterValues) — eksak pola EVerest mereka.

## 6. Settlement & e-roaming (OCPI)

```mermaid
graph LR
    S["Session CLOSED<br/>+ meter values"] --> Q["CDR generator<br/>(query, bukan state terpisah)"]
    T["Tariff snapshot<br/>(bake saat sesi jalan)"] --> Q
    Q --> CDR["CDR<br/>charging_periods[]: TIME/ENERGY/PARKING<br/>total_cost + tariffs[] snapshot"]
    CDR --> OB["Outbox"]
    OB -- "OCPI PUT /cdrs" --> HUB["Roaming hub"]
    OB -- "OCPI Locations patch" --> HUB
    HUB --> EMSP["eMSP partner"]
```

Kaidah OCPI yang penting:

- **CDR = satu-satunya objek billing**, dikirim setelah selesai, berisi **tariff snapshot** + `total_cost` versi CPO → basis dispute. eMSP menambah margin sendiri di atasnya.
- **Charging periods multi-komponen** memungkinkan rekonstruksi harga komponen per komponen — infra-fee per menit Qwello = `PARKING_TIME`/`TIME` di sini (pembeda bisnis → detail teknis OCPI).
- Tariff bisa berubah **setelah** sesi → snapshot dibake saat sesi aktif, bukan saat CDR dibuat.
- **Outbox pattern**: CDR dibuat di transaksi yang sama dengan perubahan session; relay asinkron push ke hub dengan retry idempotent. Settlement = query atas data yang sudah ada — tidak ada tabel billing state machine.

## 7. Payments & billing

Alur ad-hoc **[B]:** contactless/Apple/Google Pay/QR di-station → **pre-authorization/reservasi nominal** → charge → settle actual cost → release pre-auth. Fleet: kartu per karyawan → agregat bulanan → satu invoice + volume terms.

| Aliran | Sumber biaya | Output |
|---|---|---|
| Ad-hoc (kartu/PSP) | CDR direct-customer | charge PSP + receipt (`qwo.bz` [B]) |
| App Qwello (eMSP sendiri) | CDR + margin app | app invoice |
| Roaming pengemudi partner | OCPI CDR → hub → partner eMSP → invoice pengemudi | clearing fee ke hub |

## 8. Data model (inti)

```mermaid
erDiagram
    CHARGE_POINT ||--o{ CONNECTOR : has
    CONNECTOR ||--|| EVSE : "maps 1:1 (tabel mapping)"
    CHARGE_POINT ||--o{ SESSION : "initiates"
    SESSION ||--o{ EVENT : "produces (unique event_id)"
    SESSION ||--o{ METER_VALUE : "has (event-time ts)"
    SESSION ||--|| CDR : "generates (query atas sesi+meter)"
    CDR }o--|| TARIFF_SNAPSHOT : "bakes at session start"
    SESSION }o--o| TOKEN : "idTag ↔ user/fleet/roaming"

    SESSION {
        uuid session_id PK "internal"
        int transaction_id "OCPP — hanya unik per charger!"
        string uk_key "UNIQUE (charge_point_id, transaction_id)"
    }
```

Tabel `events` = tulisan jalan semua domain (ingest idempotent, `ON CONFLICT(event_id) DO NOTHING`); view/tablenya dihitung dari events. Availability, settlement, analytics = pembaca berbeda atas stream yang sama — kalau butuh replay multi-consumer baru broker masuk.

## 9. Skala (order of magnitude, bukan klaim)

- 19.500 CP [B]; asumsi ~10–30% aktif hour puncak, sampling meter per 60s → **~50 msg/s sustained, ratusan di reconnect burst** [I].
- Peak yang membunuh bukan throughput — **reconnect storm** setelah CSMS restart/rollback deploy: 500+ charger retry serentak → mitigasi: backoff+jitter charger-side, server-side rate-limit accept path + `BootNotification` bounded pool + jawab `Pending`+interval saat overload (jangan timeout diam).
- Storage: events immutable, meter per menit → puluhan ribu baris/menit worst-case — satu Postgres modern + partisi + batching cukup *bertahun-tahun*.

## 10. Failure modes → keputusan desain yang menjawabnya

| Kegagalan | Desain yang menahan |
|---|---|
| Charger offline 2h di tengah sesi | queue flash + kirim chronological, CSMS **accept semuanya regardless of age** (StartTransaction 6 jam lalu = normal pasca outage); reject = sesi tak terbilled |
| Dup StartTransaction / connection drop pre-ACK | natural-key idempotency → return transactionId lama |
| MeterValues out-of-order | event-time timestamps; ordering saat baca; bill = max(register) − meterStart |
| Meter reset / reboot mid-session | negatif-delta → flag manual review, tidak pernah bill negatif; clock skew via `currentTime` |
| Token invalid mid-session | tetap record sesinya (`StopTransactionOnInvalidId`) — data billing lebih penting dari keputusan |
| CSMS restart → reconnect storm | jitter (charger) + rate-limit/Pending (server) |
| DST Munich CET↔CEST | taruh durasi in UTC; konversi zona hanya di boundary tarif per jam kejadian |
| Roaming hub down | outbox retention — CDR terpush ulang, hub harusnya juga idempotent |

## 11. Yang tidak diketahui (jujur di presentasi)

DB produksi, broker cloud, nama PSP, nama roaming hub, framework app — **tidak ada bukti publik**. Pemakaian OCPP terbukti [B]; yang tak diketahui versinya (1.6J vs 2.0.1) → desain harus tahan terhadap keduanya. (Klaim "news Qwello menyebut OCPP" terbantahkan — crawl lengkap newsroom 2026-12-02: nol. Bukti OCPP hanya di postingan EM Embedded + slide CTO/Pionix.) Jawaban kredibel: "Qwello terverifikasi AWS + Terraform + Python/Rust + EVerest + OCPP; sisanya tidak dipublikasikan — desain di atas adalah rekonstruksi dari praktik domain."
