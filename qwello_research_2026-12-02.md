# Qwello Research Brief — final round Munich (backend)

Sumber: fan-out riset agent, 2026-12-02. 4 lintasan: (A) bisnis & produk, (B) tech stack, (C) arsitektur domain, (D) culture & interview. Semua klaim diberi URL sumber; BUKTI LANGSUNG vs INFERENSI/SPEKULASI dibedakan. Format onsite: ~3h coding + 30 min presentasi, Claude Code diizinkan (terkonfirmasi Marianna — tidak diriset ulang).

---

# A. Bisnis & produk (terverifikasi via web, 2026-12-02)

## A.1 Apa yang Qwello lakukan

**CPO (charge point operator) full-service urban AC**: merencanakan, mendanai, membangun, memiliki, dan mengoperasikan infrastruktur charging publik/semi-publik **22 kW AC** di area padat perkotaan/residential — bukan highway fast charging. Founded 2018 oleh **Henrik Thiele** (CEO). HQ **Munich**, basis operasi kuat Stockholm.
- https://qwello.de/en/about-qwello ("Qwello Deutschland plans, finances, builds, and operates public and semi-public charging infrastructure. Our goal is simple: charging should feel as natural as parking.")
- https://www.tigerinfrastructure.com/portfolio/Qwello

**Skala (Okt 2026):** **19.500+ charge point di 800+ munisipalitas, 8 negara** (DE, SE, NL, PL, FR, UK, DK, ES) — https://www.electrive.com/2026/10/27/qwello-secures-up-to-e55-million-in-growth-funding/. (Group site: "17.000+ in nine countries"). Swedia ~1.600 station/~2.400 CP (https://laddbarometern.se/operator/qwello-sverige-ab). Jerman ~840 site/~2.180 CP (https://ladestatistik.de/betreiber/qwello-germany); milestone berita: 1.500 CP di 45+ munisipalitas DE, Berlin 500 CP.

## A.2 Model revenue — tiga kaki + roaming

1. **Privately-financed municipal/property model (inti, pembeda):** Qwelo investasi modal sendiri ("Fully funded by private investment capital", "Cost neutral — not dependent on public subsidies") pasang+operasikan CP untuk kota/pemilik properti; revenue = charging revenue pengemudi. Pitch: "Innovation and investment partnership for cities" — Investment→Planning→Installation→Operation satu pemasok. (https://qwello.eu/en, https://qwello.se/kommuner-fastighetsagare)
2. **B2C pengemudi:** tanpa subscription — **ad hoc / pay-per-kWh + per-minute infra fee** via app, kartu Qwello, kartu kontak, Apple/Google Pay, PayPal (DE). Harga DE ~**€0,48–0,82/kWh** tergantung metode bayar (https://ladechef.de/tarife/qwello/); transparansi tarif https://tariff.qwello.eu/. Tidak ada tier subscribe bayar yang dipasarkan.
3. **B2B/fleet:** akun "fleet customer", kartu Qwello untuk karyawan, satu invoice bulanan, volume terms (https://qwello.se/en/companies).
4. **e-Roaming:** sebagai CPO terhubung platform e-roaming — pengemudi provider lain bisa charge di CP Qwello dengan tarif roaming; harga direct lebih murah (https://qwello.eu/en/afir). 144 kartu/app roaming diterima (https://www.goingelectric.de/stromtankstellen/anbieter/verbund/Qwello/).

**Struktur tarif (penting buat interview backend):** dua komponen — **per kWh + per menit ("Infrastruktur-Nutzungsgebühr"/infrastructure fee)**, fee waktu = anti "nuisance parking", capped 3 jam/€3,60 malam. Kartu/QR pakai **pre-authorization** (reservasi nominal) yang diselesaikan setelah sesi. (https://qwello.de/de/preise, https://qwello.eu/en/afir) → maps 1:1 ke settlement/CDR problem: komponen TIME vs ENERGY di OCPI.

## A.3 Istilah asli mereka (kutipan)

- "urban. e-charging. redefined." (homepage)
- "charging should feel as natural as parking"
- "charge point operator (CPO)" / "pan-European full-service provider for the planning, financing, construction and operation of public charging infrastructure"
- "ad hoc charging without a subscription" ("ad hoc" dua kata)
- "infrastructure fee" / DE "Infrastruktur-Nutzungsgebühr"
- "nuisance parking" (alasan fee waktu + "Real-Time Availability")
- "super smart charging stations", "modular exchange concept"
- **CP05, CP06, CP21, CP22** — nama model charge point mereka sendiri; CP22 "optimised for narrow public parking spaces"; CP21/CP22 = double chargers; seri generasi baru menang **Red Dot Award 2026** (+ iF Design Award)
- "EVSEID" — identifier CP yang ditampilkan di station
- "e-roaming platforms", "EMSP", "OCPI compatible", backend sendiri "99.9% availability" dengan "real-time heartbeat"
- "Real-Time Availability" — station mendeteksi mobil terparkir → status app berubah
- **"laddgata" (SE) / charging street** — 150+ dibangun di Stockholm bareng grid operator **Ellevio**
- **"AFIR"** — EU Alternative Fuels Infrastructure Regulation (berlaku 13 Apr 2024); halaman compliance utuh, compliance jadi selling point; aksesibilitas DIN 18040-3 / PAS 1899
- "Harburg Model" — skema gabungan Qwello + Vattenfall + Wirelane (Landkreis Harburg, ~230 CP di 65 lokasi, 2026)

## A.4 Posisi kompetitif

- Swedia: operator laddgata lain — **Virta, ChargeNode** (Mer, Fortum juga ada). SPEKULASI urutan peringkat persisnya.
- Jerman: segmen mereka = AC municipal/curbside, beda pasar dari fast-charge EnBW/Ionity. Kompetitor municipal AC: utility CPO & lade-verbund players (SPEKULASI di luar itu).
- NL: akuisisi CPO **Park & Charge** (2024), mayoritas **Groen-Eco** (2026, B2B Rotterdam).
- Konteks konsolidasi: CPO M&A wave Eropa — Qwello jadi acquirer (BCG white paper Okt 2026).

**Differentiators yang diklaim (terverifikasi):** hardware desain sendiri + software backend sendiri (99,9%, OCPI), private financing/budget-neutral untuk munisipalitas, 22 kW AC urban fit, AFIR compliance + terminal kartu kontak, modular swap design, support 24/7 in-house, Red Dot 2026.

## A.5 Berita 2025–2026 (kunci buat presentasi)

| Tanggal | Event | Sumber |
|---|---|---|
| Nov 2021 | €50m **Tiger Infrastructure Partners** | prnewswire.com/news-releases/tiger-infrastructure-announces-50-million-investment-in-qwello-301414362.html |
| 2024 | Akuisisi CPO NL **Park & Charge** (12.000+ CP, ~300 munisipalitas) → rebrand Qwello Netherlands | fleetworld.co.uk |
| 2025 | Tender **Copenhagen** menang (→ Denmark); hak pasang hingga 140 station AC publik | qwello.eu/news |
| Sep 2025 | UK: Nottinghamshire County Council funded EV CP project; Cenex Expo 2025 | cenex-expo.com |
| 2026 | Harburg (DE): ~230 CP dengan **Vattenfall + Wirelane** | electrive.com |
| Okt 2026 | Mayoritas **Groen-Eco** (Rotterdam, 1.400+ CP total klaim electrive / 720 chargers klaim news) → B2B/semi-public | electrive.com/2026/10/05/qwello-acquires-majority-stake-in-groen-eco-in-the-netherlands/ |
| 26 Okt 2026 | **€55m growth equity**: ABN AMRO Sustainable Impact Fund (≤€25m) + Tiger dkk — organic growth + akuisisi; plus €65m debt facility (ABN AMRO + Investec) | qwello.eu/news/qwello-secures-up-to-eur-55-million-…, news.qwello.eu/news/qwello-secures-e65-million-debt-financing-for-growth/ |
| On going | France: financing **Banque des Territoires** (Ille-et-Vilaine) | news.qwello.eu/news/ |
| Konteks | Gagal menang tender kota Munich sendiri bertahun-tahun; menggugat kota atas cacat tender; Munich re-tendering | electrive.com/2026/10/27/… |
| Regensburg | Pilot **Cariqa "AI Smart Pricing"** (dynamic pricing, 53 CP) | qwello.eu/news |

## A.6 Glossary wajib kandidat (EN/DE originals)
1. CPO — Charge Point Operator (peran Qwello: pemilik/pengelola charger)
2. eMSP/EMSP — (e-)Mobility Service Provider (provider app pengemudi)
3. Ad hoc charging — bayar tanpa akun/kontrak (WAJIB di AFIR)
4. AFIR — EU Alt. Fuels Infrastructure Reg. (13 Apr 2024)
5. OCPI — protokol roaming/settlement CPO↔eMSP
6. E-roaming — clearing antar CPO/eMSP (kartu kompetitor jalan di hardware Qwello)
7. EVSEID — identifier publik CP
8. Infrastructure fee / Infrastruktur-Nutzungsgebühr — fee per-menit anti-idle, cap 3h/€3,60 (DE)
9. Nuisance parking / blocking — mobil selesai/ICE'ing menempati CP
10. Laddgata (SE) — charging street; 150+ Stockholm dgn Ellevio
11. Fully funded / budget-neutral model — Qwello menanggung capex munisipalitas
12. Kerbside/urban AC (22 kW) — kategori mereka ≠ HPC/fast charging
13. CDR — Charge Detail Record; implisit di alur pre-authorization→settle (standar industri, tidak dikutip di situs mereka)
14. Concession / municipal tender (Ausschreibung) — cara kota memberi kontrak; kasus tender Munich terkenal
15. Harburg Model — Qwello+Vattenfall+Wirelane

**Ledger:** TERVERIFIKASI = footprint 8 negara & angka CP, HQ Munich & Thiele, funding history, tarif 2-komponen, laddgata/Ellevio, akuisisi, terminologi. SPEKULASI = peringatan kompetitor persis, keberhasilan re-entry Munich, kedalaman operasi PL/ES/DK, qwello.com TLD (yang live terverifikasi: qwello.de,.se,.eu,.uk).

---

# B. Tech stack (BUKTI LANGSUNG dari job postings, GitHub, talks)

ATS: **Lever** — jobs.lever.co/qwello.eu. Posisi engineering Munich: **Senior Software Developer** (team Applications), **Backend Developer** (team Backend), **Engineering Manager Embedded** (team Embedded).

## B.1 Dari postings (akses 2026-12-02)
- Backend services "**typically in Rust and Python**"; web apps + **serverless** code di Rust & Python; "Expert-level **Python** … experience with Rust a big plus; willingness to learn it a **must**" (Senior Software Developer; mirror arbeitnow.com/jobs/companies/qwelloeu/senior-software-developer-munich-bavaria-276552).
- **Backend Developer** (Apr 2025): "backend services (typically in **Python or Rust**)… backend-to-backend systems that connect Qwello's systems to our partners' services"; "AWS… via IaC (**Terraform**)"; "automatic testability, resilience, introspection, and **observability** in mind. Security is important"; junior (2–3 thn). URL: jobs.lever.co/qwello.eu/824dca7b-5e3c-415b-8fdb-6f549e11510d
- **EM Embedded**: "Our firmware is built on **embedded Linux (Yocto) and EVerest**, the open source EV charging stack we actively contribute to upstream. We are working with **Rust, Python, C & C++**". Tim 6–8 orang; firmware release train untuk "thousands of chargers in the field"; sertifikasi **Eichrecht**, EMC labs. URL: jobs.lever.co/qwello.eu/7c624bf8-66f4-47d0-8c03-468a2b6a2dba
- **TIDAK muncul di satu posting pun**: Java, Kotlin, Go, Node, Spring Boot, Ktor, Kafka, RabbitMQ, Kubernetes, Postgres/TimescaleDB. Yang disebut: Rust, Python, C/C++, AWS, Terraform, serverless, distributed systems, observability.

## B.2 GitHub org (github.com/Qwello) — 8 repo, top: C++/Rust/Python
- **everest-rust** (repo sendiri, bukan fork): "Rust implementation of the EVerest framework"; README: "currently unofficial… Qwello wants to use this in production". **Stale sejak Jul 2023** — eksperimen publik dihentikan; Rust produksi kini hidup di repo privat.
- Fork EVerest: everest-core (C++, **update Jan 2026 — masih aktif**), everest-framework, everest-utils, everest-dev-environment, liblog.
- Fork **tide** (Rust HTTP framework, update Mei 2025), sss-cli (Rust, Okt 2025).
- Status klaim lama "Rust masuk charging stack via EVerest": **tetap benar** (posting embedded + fork aktif), tapi repo Rust publik mereka mati.

## B.3 Blog / talks
- Talk CTO: **"Qwello — Taking EVerest to Production"** — Holger Rapp, konf. *Open Source in E-Mobility*, 27 Feb 2024, YouTube `4ZNkOKdzLPk` (37 menit).
- Holger Rapp = full member **EVerest TSC** (Okt 2023) — pionix.com/partners/qwello + qwello.eu/news/qwello-joins-the-everest-initiative-to-revolutionize-e-mobility/ ("contribute support for the Rust programming language into EVerest… In 2024, Qwello wants to run all of their chargers on EVerest").
- Tidak ada engineering blog formal; konten teknis tersebar di LinkedIn: **Bazel adoption at Qwello… monorepo… Python main language… Rust grew to 50% of the team daily; Rust build 50 min → 5 min** (Evgeny Petrov, ex-Qwello, LinkedIn Pulse Aug 2023).
- **LF Energy case study (Q1 2025)**: retrofit 191 charger EVBox di Gelderland (NL) ke EVerest + charge controller **PhyVERSO** (co-develop Qwello × Pionix × Phytec) — PDF di linuxfoundation.org/hubfs/LF%20Energy/25Q1…; rencana deploy EVerest di BE/DE/FR/ES/SE/NL.

## B.4 Sinyal integrasi
- **OCPP**: BUKTI pemakaian — disebut 1× di postingan **EM Embedded** (nice-to-have: "OCPP, ISO 15118, Eichrecht, smart charging"); slide CTO + Pionix (EVerest stack "mencakup OCPP" — retrofit EVBox) konfirmasi. **Re-verifikasi 2026-12-02**: klaim lama "news menyebut OCPP/ISO 15118" TERBANTAHKAN (39 artikel newsroom + sitemap qwello.de 188 URL + JS bundle qwello.eu = nol). README fork everest-core yang menyebut "OCPP 1.6, 2.0.1, 2.1" = teks upstream EVerest, bukan Qwello. **Versi (1.6J/2.0.1) tidak pernah diklaim mana pun** — fleet lama 1.6J / baru 2.0.1 tetap INFERENSI.
- **Roaming**: ada partner roaming ("Through our roaming partners, you can use Qwello charge points with your existing e-mobility provider" — qwello.de/en/drivers); nama hub TIDAK dipublikasikan (halaman Roaming Partners JS-rendered, kosong di HTML). INFERENSI: hub Gireve/Hubject — unverified.
- **Bayar**: contactless di-station, Apple/Google Pay, QR online, pre-authorization ad-hoc, receipt via "qwo.bz"; PSP/terminal tidak disebut.
- **Load management**: smart/dynamic load management di FAQs. App iOS/Android + reserve 15 menit; framework app tidak ada bukti.

## B.5 Tim
LinkedIn ~180 terasosiasi; est. pihak ketiga ~262 (Revelio Labs, Jun 2026) → realistis 180–260. Tim engineering Munich: Applications, Backend, Embedded (6–8). "30+ nationalities", hybrid, 30 hari cuti, lunch & learn.

## B.6 Kemungkinan besar stack produksi (+confidence)
| Komponen | Nilai | Basis | Confidence |
|---|---|---|---|
| Backend | **Python + Rust** | BUKTI: kedua postingan software | Sangat tinggi |
| Firmware | C/C++ + Rust, **Yocto**, **EVerest** (+MQTT antar modul, dari README everest-rust) | BUKTI | Sangat tinggi |
| Cloud | **AWS** (serverless) + **Terraform** | BUKTI | Tinggi |
| Build | Monorepo + **Bazel** | BUKTI (2023; bisa berubah) | Tinggi (dulu) |
| DB utama | — | Tidak ada bukti di mana pun | Tidak diketahui |
| Broker cloud | — | MQTT hanya terbukti di sisi charger | Tidak diketahui |
| OCPP | dipakai: BUKTI (postingan EM Embedded + stack EVerest mencakup OCPP); versi tidak diklaim publik | BUKTI (pemakaian) / INFERENSI (versi) | Tinggi / rendah |
| Roaming | Ada; hub Gireve/Hubject | Adanya BUKTI; nama INFERENSI | Tinggi / rendah |
| App mobile | Native/Flutter/RN | Tidak ada bukti | Sangat rendah |
| Payments | Apple/Google Pay + QR + card + app (PSP tidak diketahui) | BUKTI mechanisms | Tinggi |

**Relevansi buat skeleton exam**: Python backend terbukti cocok stack asli mereka; tema at-least-once vendor retry & settlement-via-query cocok cara mereka operasikan fleet. Narasi: jangan klaim Postgres/Kafka/Timescale mereka; jawab "Qwello terbukti AWS+Terraform+Python/Rust; DB-nya tidak dipublikasikan".

---

# C. Arsitektur domain EV charging (5-menit brief)

## C.1 Alur end-to-end
Pemain: pengemudi+EV → **Charge Point (EVSE)** milik CPO → OCPP WebSocket ke **CSMS** (backend CPO) → app **eMSP** → roaming **OCPI**. CPO pegang hardware+tarif; eMSP pegang pengemudi+pembayaran. Qwello = CPO (+ eMSP untuk app-nya sendiri).

**OCPP 1.6J** (JSON over WS, subprotocol `ocpp1.6`; charger = WS client, CSMS = server):
- `BootNotification` → `Accepted` + interval heartbeat (charger identity, firmware, model).
- `StatusNotification(connectorId, status)` — Available/Preparing/Charging/Suspended/Finishing/Faulted.
- `Authorize(idTag)` — realtime; `idTagInfo.status`: Accepted/Blocked/Invalid/ConcurrentTx.
- `StartTransaction(connectorId, idTag, meterStart, timestamp)` → CSMS assign `transactionId` di jawaban. **Charger tak tahu transactionId sampai jawaban datang** — offline → semua pesan lanjutan menunggu.
- `MeterValues(transactionId, sampledValue[])` — tiap sampledValue: timestamp, `measurand` (Energy.Active.Import.Register, Power…), `context`, unit.
- `StopTransaction(transactionId, meterStop, timestamp, reason)` — reason: EVDisconnected, Remote, Reboot, DeAuthorized.
- CSMS→charger: RemoteStart/RemoteStop, ChangeConfiguration, SendLocalList.

**OCPP 2.0.1:** satu pesan **`TransactionEvent`** (`eventType`: Started/Updated/Ended; `triggerReason`; **`seqNo` per transaksi** — ordering & gap detection; `offline` flag; `chargingState`). MeterValues jadi array dalam event. Implikasi ingest: 1.6 = event terpisah di-join per transactionId; 2.0.1 = stream snapshot dengan ordering builtin. Desain event-store harus wara terhadap keduanya (normalisasi ke internal-event model).

**OCPI (CPO→eMSP, REST/HTTPS):** modul `Locations` (Location→EVSE→Connector hierarchy, status patch realtime), `Sessions` (PUT semi-realtime, ACTIVE/COMPLETED/INVALID), **`CDRs`** (setelah selesai — hasil akhir billing), `Tariffs`, `Tokens` (eMSP push token), `Credentials` (handshake bearer + rotasi).

## C.2 Problema nyata ingest
- **At-least-once & duplikat StartTransaction** (connection drop sebelum jawaban): OCPP 1.6 tak mendefinisikan dedup → CSMS wajib idempotent. Key praktis: (charger identity, connectorId, idTag, meterStart, timestamp) sudah ada → **return transactionId lama**. StopTransaction kedua untuk closed: ACK & abaikan. MeterValues: dedup (transactionId, timestamp, measurand). (mecofe.com/blog/ocpp-16-deployment-best-practices) → = `ON CONFLICT(event_id) DO NOTHING` di skeleton.
- **Out-of-order:** golden rule = timestamp pesan = waktu kejadian di charger (event-time), bukan waktu diterima. Urutan diselesaikan saat baca: (transactionId, event timestamp, arrival order). Billing = max(register) − meterStart, bukan jumlah delta.
- **Meter reset:** deteksi negatif-delta (meterStop < meterStart) → rebase/flag review manusia; jangan pernah bill negatif; komisioning: cek meter register persistent across reboot; clock skew via `currentTime` BootNotification.
- **Offline queue:** OCPP 1.6 hanya "menyarankan"; implementasi vendor; config `TransactionMessageAttempts`, `TransactionMessageRetryInterval`; habis retry → charger **boleh buang pesan** (klasik: "session missing from invoices"). Queue ke **flash bukan RAM**; di CSMS terima telat berapapun usianya (StartTransaction 6 jam lalu = normal pasca outage), accept-dulu-fix-belakangan.
- **Reconnect storm:** OCPP 1.6 tanpa aturan reconnect → fixed-interval retry serentak = outage kedua. Fix charger: exponential backoff + jitter + cap (2.0.1 standardisasi: `RetryBackOffWaitMinimum`, `RetryBackOffRandomRange`, `RetryBackOffRepeatTimes`). CSMS: rate-limit accept path, BootNotification di bounded pool, jawab `Pending` + interval saat overload.
- **Liveness:** WS ping/pong + Heartbeat (offline setelah 2 interval terlewat) + last StatusNotification — charger bisa "connected" padahal socket mati (NAT 4G expired).
- **Timezone/DST:** semua timestamp OCPP = UTC ISO 8601 ber-Z; jangan localize sebelum hitung durasi; conversi zona hanya di boundary tarif (mis. 22:00–06:00) dan per-hjam kejadian di zona waktu site. DST Munich (CET↔CEST) melipatgandakan durasi bila pakai wall-clock lokal.
- **Authorization offline:** Local Authorization List (versioned via SendLocalList/GetLocalListVersion — reliable) atau auth cache; config keys: LocalAuthListEnabled, AuthorizationCacheEnabled, LocalAuthorizeOffline, LocalPreAuthorize, AllowOfflineTxForUnknownId (keputusan bisnis: free energy vs menolak driver). Token invalid mid-session → tetap record (StopTransactionOnInvalidId).

## C.3 Settlement: session → CDR
- **CDR = satu-satunya objek billing** di OCPI; kirim CPO→eMSP setelah selesai. Isi: id, start/stop date_time, auth_id + auth_method (WHITELIST/AUTH_REQUEST), snapshot lokasi, currency, **tariffs[] (snapshot saat itu** — tarif bisa berubah setelah sesi), **charging_periods[]** ({start_date_time, dimensions[{type: TIME/ENERGY/PARKING_TIME/MAX_CURRENT, volume}]}), total_cost/energy/time. (ocpi.fyi/ocpi/2.1.1/spec/mod_cdrs.html)
- **Tarif OCPI** = elements[] → price_components[]; type FIXED (start fee) / ENERGY (per kWh) / TIME (per menit) / PARKING_TIME (blocking fee); `step_size` untuk rounding (mis. 300 = per 5 menit, bulatkan ke atas).
- **Siapa menentukan harga:** CPO pegang tarif bawaan (publish via Tariffs — eMSP bisa lihat harga); eMSP menambah margin/subscription sendiri. Invoice atas CDR = harga CPO; margin eMSP = hitungannya sendiri. CDR harus bake total_cost versi CPO + tariff snapshot → basis dispute (Gireve "Tariff Management in OCPI").
- **Roaming hub:** Hubject, Gireve, e-clearing.net (satu integrasi → ratusan partner). Alternatif bilateral P2P. Qwello Munich praktis akan via Gireve/Hubject — nama partner resmi tidak publik.
- **Settlement = query, bukan state terpisah**: CDR digenerate dari session+meter values saat diminta; tidak perlu tabel billing state machine (= konvensi CLAUDE.md).

## C.4 Model data khas
- OCPI: **Location → EVSE (uid, evse_id `BE-BEC-E041503003`) → Connector (1/2)**. OCPP: chargePointId → connectorId (int 1..n). **1 EVSE = 1 connector di OCPI** → mapping OCPP connectorId ↔ evse_uid perlu tabel.
- **session_id (CSMS UUID) ≠ transaction_id (OCPP, integer kecil, scope per charger — bisa repeat antar charger!)** → kunci unik = (charge_point_id, transaction_id), BUKAN transaction_id sendirian. Soal favorit interviewer.
- idTag = RFID UID / app token; eMSP kelola mapping token↔user via OCPI Tokens (whitelist: ALWAYS/ALLOWED/ALLOWED_OFFLINE/NEVER — NEVER wajib realtime `POST /tokens/{uid}/authorize` SLA detik).

## C.5 Skala & Kafka
- Mid-size CPO: 5.000–20.000 CP. Peak: 30% dari 10.000 CP charging bersamaan → ~3.000 msg/menit → **~50 msg/s sustained, 200–500/s di peak/reconnect burst** (estimasi dari MeterValueSampleInterval 60s; tanpa sumber tunggal — flag).
- Cukup untuk **satu instance Postgres modern dengan batching** — bukan Kafka-mandatory (AWS guidance pakai Kinesis untuk jaringan nasional/multi-tenant, bukan karena throughput).
- Butuh Kafka bila: multi-consumer replay (settlement/analytics/app), decouple ingest dari process multi-region, buffer reconnect burst. Kalau tidak: **inbox/outbox Postgres** — insert `events` (unique key, ON CONFLICT DO NOTHING) satu transaksi; outbox untuk push OCPI CDR ke partner.
- **Jawaban ideal interview:** "Kafka is the right answer at 10x scale, not at 50 msg/s — Postgres inbox with idempotent keys is enough, and it's testable with pytest + freezegun."

## C.6 10 soal interview domain + jawaban satu kalimat
1. *StartTransaction dua kali karena connection drop?* — Idempotent via natural key (charger, connectorId, idTag, meterStart, timestamp): return transactionId lama, bukan transaksi baru.
2. *Beda transaction_id vs session_id?* — transaction_id hanya unik per charger → PK internal session_id (UUID) + unique (charge_point_id, transaction_id).
3. *MeterValues out-of-order di awal?* — Simpan dengan event timestamp charger, sort saat baca per (txn, timestamp, arrival seq), billing = max(register) − meterStart; dedup (txn, timestamp, measurand) di ingest.
4. *Charger mati 2 jam di tengah sesi lalu reconnect?* — Queue flash dikirim chronological dengan timestamp asli: accept semuanya regardless of age; reject = sesi tak jalan/unbilled.
5. *CSMS restart malam — 500 charger reconnect bareng?* — Charger: backoff+random jitter+cap (2.0.1 `RetryBackOff*`); server: rate-limit accept path, BootNotification bounded pool, jawab `Pending`+interval overload — jangan timeout diam (trigger retry serentak = outage kedua).
6. *OCPP 1.6 vs 2.0.1 ingest layer?* — Normalisasi ke satu internal-event model (Started/Updated/Ended + meterValue + ordering + offline flag); 1.6 join per (charger, txn); 2.0.1 seqNo + eventType dalam TransactionEvent.
7. *Meter reset (meterStop < meterStart)?* — Deteksi negatif-delta, flag manual review/rebase, jangan pernah bill negatif; cek clock skew & reboot mid-session (reason Reboot).
8. *Authorization saat offline?* — Local Authorization List versioned (SendLocalList) atau auth cache + LocalAuthorizeOffline/LocalPreAuthorize/AllowOfflineTxForUnknownId; risiko = keputusan bisnis free energy vs menolak driver valid; invalid mid-session tetap record.
9. *CDR vs session — kenapa dipisah?* — session = semi-realtime untuk app (ACTIVE/COMPLETED); CDR = satu-satunya objek billing, dibuat setelah selesai, bake snapshot tarif + charging_periods multi-komponen agar rekonstruksi/dispute bisa.
10. *Berapa msg/s & need Kafka?* — Mid-size CPO (10k CP, ~3k concurrent) → ~50–500/s peak: cukup Postgres inbox/outbox idempotent; Kafka di 10x scale, multi-consumer, atau multi-region.

**Caveat:** angka msg/s = estimasi agent (tanpa sumber tunggal); spec primer (openchargealliance.org, github.com/ocpi/ocpi) dibaca via mirror vendor (ocpp.md, ocpplab.com, ocpi.fyi, mecofe.com, ocpptools.renozix.com).

---

# D. Culture, tim & interview

## D.1 Sinyal interview (semua dari snippet; full-text terblokir Cloudflare)
- Glassdoor: ~7–9 interview reviews, **77,8% positif, difficulty 2,56/5** — proses menengah/mudah (glassdoor.com/Interview/Qwello-Interview-Questions-E7874146.htm).
- Snippet (TA role): diskusi awal **dengan CTO**, lalu onsite, lalu final → pola **CTO-first**.
- kununu (Jul 2023, non-teknis): tahap 2 = **case assignment** ("Für technische Position ist das absolut sinnvoll") → untuk role teknis memang ada case/coding di tahap awal; TA lead (Anca Balan) merespons review balik secara publik.
- Reddit/Blind/Medium: **tidak ada sinyal publik** soal interview engineering. Jangan asumsi pertanyaan algoritma.

## D.2 Employee reviews (kununu ~4,5/5, 11 reviews, 89% recommend — vs industri 3,7)
Dipuji: kolaborasi/WLB, "internationales Team", **weekly standup lintas negara**, homeoffice fleksibel, onboarding IT bagus.
Dikritik (untuk pertanyaan balik): "Komplexe Organisation… Teilweise fehlende Priorisierung" (Sep 2025); "Prozesse und Strukturen… investieren in moderne Software-Lizenzen" (Sep 2025); satu review buruk (Apr 2025). Area terlemah: Karriere/Weiterbildung.

## D.3 Know-your-audience: **CTO = Holger Rapp**
- GitHub SirVer bio sendiri: *"OSS founder: Widelands, UltiSnip. Ex-Googler, did OSS there (Cartographer). Founded Lyft's first international office. Now CTO of Qwello.eu"* — github.com/SirVer.
- Blog sirver.net (era 2015–2019): desain editor/RPC — filosofi "**simplicity, satu konsep inti, semuanya plugin**".
- Penulis UltiSnips (7,7k★, Python). Orang yang hargai kebersihan desain, OSS, solusi minimal → kode interview minimal & idiomatik terbaca baik.
- Nama lain: Henrik Thiele (co-founder/MD, Crunchbase); Nils Gaedt (MD Qwello Swedia, interview Ellevio); Lars Balzer (Qwello Deutschland).

## D.4 Values resmi (verbatim di postings)
*"We design, build, and operate charging infrastructure for the public space. We excel in **simplicity, user focus, and engineering excellence**… the **best products are built by excellent teams, not individual superstars**."* Plus: "**Flat hierarchies** with an efficient decision-making process **without red tape**… 30 nationalities… flexible hybrid… 30 vacation days… in-house **lunch & learn**". (Catatan jujur: kununu menunjukkan "no red tape" sedang dites growth — keluhan struktur/prioritas.)

## D.5 5 hal layak disebut di presentasi 30 menit
1. **EVerest/Rust**: "Saya lihat talk CTO Holger Rapp 'Taking EVerest to Production' dan everest-rust di GitHub — kalian tidak cuma pakai EVerest, kalian menulis ulang frameworknya di Rust." (Riset-level engineer.)
2. **€55M (Okt 2026) + jalur akuisisi** (Park & Charge→Qwello NL, Groen-Eco): akuisisi = integrasi fleet warisan multi-vendor → at-least-once, vendor retry, normalisasi OCPP — persis tema coding-mu.
3. **Tender Copenhagen + pan-Eropa** (DE 1.500 CP/45 kota → NL → DK …) dengan model budget-neutral & Eichrecht — cerita bisnis ↔ arsitektur multi-tenant.
4. **Cariqa Smart Pricing pilot (Regensburg)**: dynamic pricing = produk backend baru (utilization, settlement, query-based pricing) — tunjukkan arah berpikir yang sama.
5. **Persamaan bahasa job spec**: "automatic testability, resilience, introspection, and observability" + "Python or Rust" — nyebut persis itu, lalu tunjukkan bagaimana skeleton memenuhinya (test, idempotent ingest, ordering key saat baca). + "Saya pilih Python karena Qwello sendiri menyebut Python di semua postingan backend-nya."

## D.6 3 pertanyaan balik bagus
1. **Integrasi fleet warisan**: dgn strategi akuisisi + retrofit 191 EVBox via EVerest — bagaimana backend menyatukan OCPP/data vendor & firmware lama, dan strategi saat fleet vendor berhenti support (EVBox)?
2. **Growth vs proses**: karyawan sendiri menulis "komplexe Organisation", "fehlende Priorisierung" — bagaimana tim backend menjaga kualitas & prioritasi saat naik dari ~180 → multi-entitas multi-negara?
3. **Unit economics**: €55M equity + €65M debt = tekanan unit economics — bagian backend mana yang diminta mendukung smart pricing/settlement jadi produk riil, dan bagaimana mengukur success-nya?

---

# Kesalahan yang harus dihindari (kredibilitas)
- Jangan klaim DB/broker produksi mereka (tidak ada bukti) — hanya AWS + Terraform + Python/Rust yang berbukti.
- OCPP **terbukti dipakai** (postingan EM Embedded nice-to-have + stack EVerest yang mencakup OCPP konfirmasi CTO/Pionix) — tapi JANGAN klaim versi (1.6J/2.0.1); tidak ada sumber publik yang menyebutnya. "News menyebut OCPP" = TERBANTAHKAN (crawl lengkap 2026-12-02).
- Jangan sebut nama hub roaming (Gireve/Hubject) sebagai fakta — itu inferensi.
- Angka 50–500 msg/s = estimasi; bila dipakai, framing "order of magnitude".
- Repo publik Qwello terakhir aktif Jan 2026 — jangan klaim OSS push minggu ini.
