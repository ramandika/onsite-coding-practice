# Quiz Prep Qwello Munich — Tech Stack & Arsitektur Domain (Backend)

Sumber tunggal: `qwello_research_2026-12-02.md` (referensi bagian B dan C). Semua jawaban harus bisa ditarik balik ke file riset — kalau tidak ada di sana, jawabannya "tidak ada bukti publik" atau ditandai [extra]. Simulasi onsite: kerjakan open-ended tanpa membuka riset, lalu cek kunci jawaban.

---

## Bagian 1 — Multiple Choice (8 soal, pilih satu)

**1.1** Bahasa yang secara eksplisit disebutkan di job postings backend Qwello:
a) Java dan Kotlin  b) Python dan Rust  c) Go dan Node.js  d) Python dan Kotlin

**1.2** Cloud dan IaC yang disebut di postingan Backend Developer:
a) GCP + Pulumi  b) Azure + Bicep  c) AWS via Terraform  d) AWS via CDK

**1.3** Firmware charge point Qwello dibangun di atas:
a) FreeRTOS + Zephyr  b) Embedded Linux (Yocto) + EVerest  c) Android Things  d) Bare-metal C tanpa OS

**1.4** Status repo publik `everest-rust` di GitHub org Qwello:
a) Aktif, rilis bulanan  b) Fork, bukan repo sendiri  c) Repo sendiri, stale sejak Jul 2023  d) Tidak pernah ada

**1.5** Di OCPP 1.6J, charger mendapat `transactionId`-nya dari mana?
a) Charger generate UUID sendiri saat StartTransaction  b) Dijawab CSMS di response StartTransaction  c) Dari EVSEID  d) Dianggap dari meterStart hash

**1.6** Pembeda utama ingest OCPP 2.0.1 vs 1.6 dari sisi ordering:
a) 2.0.1 punya `seqNo` per transaksi + `offline` flag dalam `TransactionEvent`  b) 1.6 lebih aman karena pesan terpisah  c) 2.0.1 tidak punya meter values  d) Keduanya identik, hanya JSON vs SOAP

**1.7** Satu-satunya objek billing final di OCPI yang dikirim CPO→eMSP setelah sesi selesai:
a) Session  b) Tariff  c) CDR  d) Token

**1.8** Estimasi throughput pesan CSMS untuk mid-size CPO (~10.000 CP): order of magnitude yang benar:
a) ~5.000 msg/s sustained  b) ~50 msg/s sustained, 200–500/s peak  c) 1 msg/menit per seluruh fleet  d) 50.000 msg/s

---

## Bagian 2 — Open-Ended Recall (12 soal)

**2.1** Bedakan `transaction_id` (OCPP) dan `session_id` (internal CSMS). Mengapa `transaction_id` sendirian TIDAK boleh jadi primary key?

**2.2** Mengapa settlement di skeleton = query terhadap session + meter values, bukan state machine/d tabel billing terpisah?

**2.3** OCPP 1.6 TIDAK menjamin dedup. Jelaskan skenario persisnya (connection drop sebelum response StartTransaction) dan apa konsekuensinya untuk CSMS.

**2.4** Charger offline 2 jam di tengah sesi charging, lalu reconnect. Apa yang terjadi dengan pesan-pesan yang diantre? Apa yang CSMS harus lakukan terhadap usia pesan?

**2.5** CSMS restart jumat malam — 500 charger reconnect bersamaan. Sebutkan dua sisi solusi: sisi charger dan sisi CSMS. Kenapa timeout diam dari server itu berbahaya?

**2.6** Sebutkan komponen tarif OCPI (4 tipe) dan jelaskan fungsi `step_size`. Kaitkan dengan struktur tarif Qwello (per kWh + infrastructure fee).

**2.7** Golden rule ordering MeterValues out-of-order: timestamp mana yang dipakai, urutan diselesaikan dimana, dan bagaimana energi dihitung untuk billing?

**2.8** Apa yang terjadi kalau `meterStop < meterStart` (meter reset)? Apa kebijakan yang benar untuk billing?

**2.9** Apa itu "reconnect storm" dan mengapa OCPP 1.6 rentan memicu outage kedua? Sebutkan config keys backoff di 2.0.1.

**2.10** Bedakan modul OCPI: `Locations`, `Sessions`, `CDRs`, `Tariffs`, `Tokens`, `Credentials` — satu kalimat fungsi masing-masing.

**2.11** Hierarchy OCPI `Location → EVSE → Connector`. Ada jebakan mapping terhadap OCPP connectorId — jelaskan.

**2.12** Authorization offline: apa saja mekanisme yang menyelamatkan sesi saat charger tak bisa bertanya ke CSMS? Sebutkan config keys dan satu keputusan bisnis yang terlibat.

---

## Bagian 3 — Desain / Kasus Pendek (masing-masing 5–10 menit kerja nyata di skeleton)

**3.1 Idempotent StartTransaction (dedup natural key).**
Vendor charger retry StartTransaction dua kali karena WS drop sebelum response. Rancang natural key-nya, dan tentukan perilaku handler: apa yang dikembalikan pada retry (transactionId lama, bukan baru)? Implementasi di SQLite: unique index apa + `ON CONFLICT` clause yang persis?

**3.2 Rekonstruksi energi dari MeterValues out-of-order.**
MeterValues datang berantakan (6:05, 6:01, 6:03), satu duplikat. Tulis sketsa query/logika pembacaan yang menghasilkan energi billing deterministik: sort dimana, dedup key apa, rumus billing apa (max(register) − meterStart, bukan jumlah delta)? Kenapa jumlah delta salah?

**3.3 Meter reset & DST.**
Skenario A: sesi berlangsung saat charger reboot (reason `Reboot`), register turun. Skenario B: sesi lintas transisi DST Munich (CET↔CEST) dengan tarif night-rate 22:00–06:00. Jelaskan perlakuan timestamp (kenapa semua UTC ber-Z, konversi hanya di boundary tarif) dan kebijakan negatif delta.

**3.4 "Kapan Kafka?"**
Tantang dirimu dengan pertanyaan interviewer: di Qwello (~19.500 CP, peak reconnect burst 200–500 msg/s) — butuh Kafka? Jawab dengan kriteria konkret: ambang, kondisi (multi-consumer, replay, multi-region), dan apa yang menggantikannya di skala sekarang (inbox/outbox Postgres idempotent). Lalu kaitkan ke skeleton exam kamu: kenapa FastAPI+SQLite + `ON CONFLICT(event_id) DO NOTHING` adalah jawaban yang benar secara arsitektur, bukan hanya "karena brief bilang jangan pakai Docker".

**3.5 Offline reconnect pasca-outage.**
StartTransaction berumur 6 jam datang setelah CSMS kembali. Tulis kebijakan accept/validate pada endpoint ingest: kenapa harus tetap diterima (session missing from invoices = kasus klasik), apa yang divalidasi vs ditunda, dan bagaimana liveness CSMS mendeteksi charger "connected tapi mati" (ping/pong, heartbeat, last StatusNotification).

---

## Bagian 4 — "Tepi Pemahaman" (sinyal senior, bukan hafalan)

**4.1** Database produksi utama Qwello itu apa? Broker cloud mereka (Kafka? RabbitMQ? MQTT di cloud?) apa?
**4.2** Versi OCPP apa yang fleet produksi mereka pakai hari ini?
**4.3** Framework app mobile mereka apa? Nama roaming hub mereka siapa (Hubject? Gireve?)?
**4.4** Latihan metalinguistik: bagaimana cara menjawab 4.1–4.3 di interview dengan elegan — tanpa mengarang, tanpa terdengar tidak tahu, dan malah menunjukkan riset level engineer? Tulis kalimatnya satu kali penuh (framing yang disarankan ada di B.6).

> Jawaban yang benar untuk 4.1–4.3 semuanya adalah bentuk "tidak ada bukti publik" — melihat apakah kamu jujur kalau ditanya di luar cheat sheet.

---

## Kunci Jawaban

### Bagian 1
- **1.1 → b** (B.1): "typically in Python or Rust"; Rust "big plus, willingness to learn it a must".
- **1.2 → c** (B.1): "AWS… via IaC (Terraform)". Bukan CDK/Pulumi.
- **1.3 → b** (B.1, postingan EM Embedded): embedded Linux (Yocto) + EVerest; Rust/Python/C/C++; kontribusi upstream.
- **1.4 → c** (B.2): repo sendiri bukan fork, "Rust implementation of the EVerest framework", stale sejak Jul 2023 — eksperimen publik berhenti, Rust produksi hidup di repo privat.
- **1.5 → b** (C.1): CSMS assign transactionId di jawaban; charger tak tahu transactionId sampai response datang — itulah akar duplikasi.
- **1.6 → a** (C.1): `TransactionEvent` dengan eventType Started/Updated/Ended, `seqNo` per transaksi, `offline` flag.
- **1.7 → c** (C.3): CDR = satu-satunya objek billing; Sessions hanya semi-realtime untuk app.
- **1.8 → b** (C.5): ~3.000 msg/menit → ~50 msg/s sustained, 200–500/s peak/reconnect burst. Flag: estimasi order-of-magnitude, tanpa sumber tunggal.

### Bagian 2
- **2.1 → C.4**: transaction_id = integer kecil OCPP, scope per charger — bisa repeat antar charger. session_id = CSMS internal (UUID). PK internal = session_id; uniqueness = (charge_point_id, transaction_id). Soal favorit interviewer.
- **2.2 → C.3**: CDR digenerate dari session+meter values saat diminta; tabel billing state machine = state kedua yang bisa desinkron dengan event; settlement = query lebih sederhana, auditabel, dan konsisten dengan konvensi skeleton (CLAUDE.md).
- **2.3 → C.2**: charger kirim StartTransaction, connection drop sebelum response — charger tidak tahu apakah CSMS menerima, jadi retry; pesan bisa sampai dua kali. OCPP 1.6 tidak mendefinisikan mekanisme dedup → CSMS wajib idempotent: (charger, connectorId, idTag, meterStart, timestamp) sudah ada → return transactionId lama. StopTransaction kedua untuk sesi closed: ACK & abaikan.
- **2.4 → C.2**: queue di charger (flash, bukan RAM); config `TransactionMessageAttempts`, `TransactionMessageRetryInterval`; habis retry charger boleh buang pesan → "session missing from invoices". CSMS harus menerima telat berapapun usianya — accept-dulu-fix-belakangan.
- **2.5 → C.2**: Charger: exponential backoff + jitter + cap (2.0.1: `RetryBackOffWaitMinimum`, `RetryBackOffRandomRange`, `RetryBackOffRepeatTimes`). CSMS: rate-limit accept path, BootNotification di bounded pool, jawab `Pending` + interval saat overload. Timeout diam = semua charger timeout serentak dan retry serentak = outage kedua.
- **2.6 → C.3 + A.2**: FIXED (start fee), ENERGY (per kWh), TIME (per menit), PARKING_TIME (blocking fee); plus dimension MAX_CURRENT di CDR. `step_size` = pembulatan ke atas (mis. 300 = per 5 menit). Qwello: ad hoc = per kWh + infrastructure fee per menit (anti "nuisance parking", cap 3 jam/€3,60 di DE) — maps langsung ke TIME vs ENERGY di OCPI.
- **2.7 → C.2**: timestamp pesan = event-time di charger, bukan waktu diterima. Urutan diselesaikan saat baca: (transactionId, event timestamp, arrival order). Billing = max(register) − meterStart, bukan jumlah delta.
- **2.8 → C.2**: deteksi negatif-delta → rebase/flag review manusia; jangan pernah bill negatif. Cek clock skew (`currentTime` di BootNotification) dan reboot mid-session.
- **2.9 → C.2**: OCPP 1.6 tanpa aturan reconnect → fixed-interval retry serentak setelah server balik = outage kedua. 2.0.1 standardisasi backoff via `RetryBackOff*` config keys.
- **2.10 → C.1**: Locations = hierarki + status patch realtime; Sessions = PUT semi-realtime (ACTIVE/COMPLETED/INVALID); CDRs = billing final; Tariffs = tarif CPO yang dilihat eMSP; Tokens = push token eMSP (whitelist ALWAYS/ALLOWED/ALLOWED_OFFLINE/NEVER); Credentials = handshake bearer + rotasi.
- **2.11 → C.1 + C.4**: 1 EVSE = 1 connector di OCPI; OCPP chargePointId → connectorId 1..n; mapping OCPP connectorId ↔ evse_uid perlu tabel eksplisit. EVSE punya `evse_id` (mis. `BE-BEC-E041503003`).
- **2.12 → C.2**: Local Authorization List versioned (SendLocalList/GetLocalListVersion — reliable) atau auth cache; config keys `LocalAuthListEnabled`, `AuthorizationCacheEnabled`, `LocalAuthorizeOffline`, `LocalPreAuthorize`, `AllowOfflineTxForUnknownId`. Keputusan bisnis: free energy vs menolak driver valid saat offline. Token invalid mid-session → tetap record (`StopTransactionOnInvalidId`).

### Bagian 3 (rubrik)
- **3.1 → C.2 + C.6#1**: key = (charge_point_id, connector_id, id_tag, meter_start, timestamp) — atau event_id deterministic hash darinya; `ON CONFLICT(event_id) DO NOTHING` + return row lama. Retry mengembalikan transactionId yang sama, bukan error 4xx.
- **3.2 → C.2/C.6#3**: sort saat baca per (txn, timestamp, arrival seq); dedup (txn, timestamp, measurand); billing = max(register) − meterStart karena register kumulatif — jumlah delta salah saat ada sampel hilang/duplikat.
- **3.3 → C.2**: semua timestamp OCPP = UTC ISO 8601 ber-Z; durasi dihitung di UTC, konversi zona hanya di boundary tarif (22:00–06:00) dan per jam kejadian di zona site. Wall-clock lokal melipatgandakan durasi saat DST. Reset → flag/manual review, jangan pernah negatif.
- **3.4 → C.5**: jawaban ideal: "Kafka is the right answer at 10x scale, not at 50 msg/s — Postgres inbox with idempotent keys is enough, and it's testable with pytest + freezegun." Butuh Kafka bila multi-consumer replay / decouple multi-region / buffer burst besar. Skeleton = versi kecil dari pola yang sama (insert events unique key, satu transaksi; outbox untuk push OCPI).
- **3.5 → C.2**: accept semua berapapun usianya (StartTransaction 6 jam lalu = normal pasca outage); validasi yang bisa ditunda, jangan reject. Liveness: WS ping/pong + Heartbeat (offline setelah 2 interval terlewat) + last StatusNotification — charger bisa "connected" padahal socket mati (NAT 4G expired).

### Bagian 4
- **4.1–4.3**: Tidak ada bukti publik untuk DB utama, broker cloud, versi OCPP produksi, framework app mobile, dan nama hub roaming. Yang berbukti: AWS + Terraform + Python/Rust (postingan), firmware Yocto+EVerest (postingan), monorepo+Bazel (2023, bisa berubah), MQTT hanya di sisi charger (README everest-rust). Gireve/Hubject = INFERENSI. (B.4, B.6)
- **4.4 kalimat model** (B.6): "Yang saya lihat terverifikasi publik: kalian di AWS dengan Terraform, backend Python/Rust, firmware EVerest di atas Yocto — database dan broker tidak kalian publikasikan, dan saya tidak mau menebak. Kalau dipilih dari skeleton saya, Postgres-class inbox idempotent sudah cukup di throughput ini — tapi itu pilihan saya, bukan spesifikasi kalian."

---

## Traps — klaim palsu yang harus kamu TOLAK kalau ditawar (atau muncul di jawabanmu sendiri)

| Klaim palsu | Kenapa salah | Rujukan |
|---|---|---|
| "Qwello pakai Kotlin/Java/Node" | Tidak muncul di satu postingan pun; yang disebut Rust/Python/C/C++ | B.1 |
| "Qwello butuh Kafka di throughput mereka" | ~50 msg/s sustained — 1 Postgres + batching cukup; Kafka hanya di 10x scale / replay / multi-region | C.5 |
| "Roaming partner mereka adalah Hubject" | Nama hub TIDAK dipublikasikan; Gireve/Hubject = inferensi, jangan disebut sebagai fakta | B.4, B.6, C.3 |
| "OCPP fleet mereka sudah semua 2.0.1" | Tidak ada klaim publik; fleet lama EVBox retrofit = 1.6J dominan kemungkinan; jangan klaim tanpa konfirmasi | B.4, B.6 |
| "Repo GitHub mereka aktif push minggu ini" | Terakhir aktif Jan 2026 (everest-core fork); everest-rust mati sejak Jul 2023 | B.2 |
| "Mereka pakai Postgres / TimescaleDB" | Tidak ada bukti di manapun — confidence "tidak diketahui" | B.1, B.6 |

---

## Checklist Self-Score

Skor tiap bagian: benar penuh = 2, sebagian = 1, salah/hafal balik = 0.

- [ ] MC 8 soal: ___/16
- [ ] Open-ended 12 soal: ___/24
- [ ] Desain 5 kasus (sketsa jalan ke SQLite/query idiomatik): ___/10
- [ ] Bagian 4 (jawab sempurna "tidak ada bukti" + framing elegan tanpa membaca kunci): ___/8
- Target: ≥50/58. Di bawah 40 = baca ulang sebelum onsite.

## Topik Wajib Baca Ulang Bila Jawaban Salah

| Kamu salah di… | Baca ulang |
|---|---|
| transaction_id vs session_id / natural key | C.4, C.6#1–2 |
| Dedup & at-least-once, offline queue | C.2 |
| Ordering out-of-order & rumus billing | C.2, C.6#3 |
| Reconnect storm / liveness | C.2, C.6#5 |
| OCPI modul, CDR, tarif & step_size | C.1, C.3, C.6#8 |
| Settlement = query | C.3, konvensi CLAUDE.md skeleton |
| Bukti stack (bahasa, AWS/Terraform, firmware) | B.1, B.6 |
| Status repo/OSS & kebijakan "jangan klaim" | B.2, bagian "Kesalahan yang harus dihindari" |
| Skala msg/s & kapan Kafka | C.5, C.6#10 |
| DST/timestamp UTC | C.2 |
