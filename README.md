# Qwello Final Round — Preparation Notes

Sumber lengkap (status, strategi, briefing latihan): `/tank/home/pranamulia/research/ai-job-search/documents/applications/qwello_backend_developer/` — `interview_prep_final_round.md`, `prep_repos_2026-11-29.md`, `solutions/rehearsal/README.md`, `qwello_research_2026-12-02.md` (riset bisnis/stack/domain/culture Qwello — fan-out agent) + `quiz_business_2026-12-02.md` & `quiz_techstack_2026-12-02.md` (self-test dgn kunci), `system_design_2026-12-02.md` (arsitektur sistem end-to-end + diagram mermaid), `strong_python_signals_2026-12-02.md` (cara menunjukkan bar "Strong Python programming skills" — 6 sinyal + cuplikan kode per sinyal).

**Format final round (dikonfirmasi Marianna, 2026-11-30):** onsite Munich, ~3 jam coding + 30 menit presentasi; proyek praktis terinspirasi masalah nyata Qwello (bukan algoritma); Claude Code eksplisit diizinkan.

## GitHub repos latihan (terverifikasi live 2026-11-29/30)

### Paket inti — Rehearsal A (full 3-jam run)

| Peran | Repo | Catatan |
|---|---|---|
| Blueprint soal | [thechampsant/gridwatch](https://github.com/thechampsant/gridwatch) | Take-home nyata EV-charging monitoring; tiru bentuk brief-nya, bukan kodenya — event vendor → normalisasi → simpan → status live + settlement harian; tahan duplikat/reorder/meter reset/429-500 |
| Event stream | [mobilityhouse/ocpp](https://github.com/mobilityhouse/ocpp) (1.053★, push 2026-11-28) | Paket PyPI `ocpp`; subclass `ChargePoint` dari `examples/v16` (contohnya hanya sampai BootNotification — skrip StartTransaction → MeterValues → StopTransaction tulis sendiri) |
| Simulator demo | [SAP/e-mobility-charging-stations-simulator](https://github.com/SAP/e-mobility-charging-stations-simulator) (push 2026-11-29) | Alternatif lebih ringan: [solidstudiosh/ocpp-virtual-charge-point](https://github.com/solidstudiosh/ocpp-virtual-charge-point) |
| Kalibrasi format | [deutschebank/coding-exercises](https://github.com/deutschebank/coding-exercises) | Build → present-and-discuss; bukan EV, bukan Python (opsional) |

### Read-only (2 jam)

- [steve-community/steve](https://github.com/steve-community/steve) (1.154★, Java) — schema tabel transaksi CSMS (`transaction_start`/`transaction_stop` di migration SQL); offline-queue TIDAK ada di codebase-nya (bounded async channel, tanpa retensi waktu) — jangan dikutip untuk itu (30 mnt)
- Spec [ocpi/ocpi](https://github.com/ocpi/ocpi) — mod_cdrs + mod_tariffs: model data CDR & session→CDR (30 mnt)
- [Sup3rMar10/data-late-event-windowing](https://github.com/Sup3rMar10/data-late-event-windowing) — watermark + allowed lateness, 40 test pytest; demo windowing event-time dengan data sensor sintetis — bukan billing; rekonstruksi billing-session tulis sendiri (60 mnt) — framing billing-nya kita, bukan repo-nya

### Hedge rate limiter — Rehearsal B (90 menit)

- `throttled-py` (ZhuoZhuoCrayon, 655★) — tiru model hasilnya `RateLimitResult(limited, state=…)` → header 429 + RateLimit-*/Retry-After gampang
- `PyrateLimiter` (vutran1710, v4) — beberapa rate per key sekaligus + sliding-window log (sekaligus LC 933/362)
- [matthews-wong/api-rate-limiter](https://github.com/matthews-wong/api-rate-limiter) — tiru test-nya: FakeClock injectable, tanpa `time.sleep` untuk maju waktu (kecuali 1 test: sleep 0.01 di helper race, bukan penentu rate)

### Machine-coding (opsional)

- [abhaypaswan/lld-python](https://github.com/abhaypaswan/lld-python) (46★) — pilihan Python terbaik: 17 soal + pytest suite per soal
- [pulkitent/parking-lot-lld-oop-ood-assignment](https://github.com/pulkitent/parking-lot-lld-oop-ood-assignment) — rubrik tertulis terbaik (12 poin); varian EV charging spots + tarif; dormant (push 2021)
- [sasrivas25/machine-coding-lld-interview-problems](https://github.com/sasrivas25/machine-coding-lld-interview-problems) (133 soal) — "Message Queue Consumer: Idempotency, Retries, DLQ", reservation-with-expiry

### Pola yang bisa ditiru dari repo kecil (0★ — jangan dikutip sebagai kode terbukti)

- [Vick1213/event-pipeline](https://github.com/Vick1213/event-pipeline) — dedup `SET NX` ("counted, not silently dropped"), late events sebagai metric, malformed → DLQ, noise injection di test
- [Bharath-Bu28/event-ledger-api](https://github.com/Bharath-Bu28/event-ledger-api) — dup `eventId` balik record asli + HTTP 200; retrieval selalu sorted by eventTimestamp

## Tambahan hasil riset deep-research (2026-11-30)

Semua di bawah lolos verifikasi (ada, URL live, isi terverifikasi) tapi **maturity rendah** — 0★, sebagian besar single-burst commits, banyak tanpa lisensi. Pakai sebagai bahan latihan/bentuk soal, BUKAN contoh kode yang bisa dikutip (kecuali sebagai pribadi).

### OCPP / event-stream (Rehearsal A tambahan)

- [tiger19935/ocpp-bench](https://github.com/tiger19935/ocpp-bench) (MIT, Python asyncio) — CSMS test harness + simulator OCPP 1.6J/2.0.1; skenario adversarial built-in ter-pin test: duplicate-start (2× StartTransaction RFID sama), out-of-order-metervalues, reconnect-storm, flapping, slow-consumer, boot-loop, oversized-metervalues; ada CI. Pelengkap langsung mobilityhouse/ocpp (skenario noise-nya sudah dibentuk). Red flag: 0★, history 1 hari (Okt 2026), self-described "not a product"
- [MinuuLakshmi17/mini-stream-processor](https://github.com/MinuuLakshmi17/mini-stream-processor) (MIT, Python 3.10+, zero-dependency) — watermark = max_seen − out_of_order_ms, window close saat watermark ≥ window_end + allowed_lateness, late event drop+count; pytest mengcover persis 5 skenario itu. **Bonus shape baru: checkpoint atomik (fsync + os.replace) + recovery + dedup event-ID saat replay**
- [elephancy/OCPP-Demo](https://github.com/elephancy/OCPP-Demo) — FastAPI + PostgreSQL + Redis, sesi OCPP 1.6 happy-path saja (klaim adversarial dup/malformed + idempotent outbox-nya TERBANTAHKAN verifier — jangan percaya README-nya)
- [escapist001/ocpp-monitor](https://github.com/escapist001/ocpp-monitor) — OCPP 1.6 CSMS + dashboard + simulator; pytest + CI (README Rusia, tanpa lisensi)
- [gbortoni/ev-charger-simulator](https://github.com/gbortoni/ev-charger-simulator) — satu-satunya repo baru yang menyentuh tarif (`get_retail_price_kwh`) + SQLite, TAPI tanpa test, tanpa lisensi, ada bug (rate fix $0.30 meski harga dinamis) — reference shape saja

### Rate limiter (Rehearsal B tambahan)

- [aryui-2902/LLD](https://github.com/aryui-2902/LLD) — 33 soal Python (9/16/8); `problems/medium/rate_limiter` = TokenBucket + SlidingWindow **dengan injectable Clock** terverifikasi di test-nya (paling dekat dengan FakeClock matthews-wong). ⚠️ Solusi referensi disertakan — pakai untuk baca solusi SETELAH attempt, bukan soal ujian murni
- [jeet-43/token-bucket-rate-limiter](https://github.com/jeet-43/token-bucket-rate-limiter) — token bucket stdlib + pytest sungguhan (monkeypatch `time.monotonic`); clock di-hardcode, tanpa injectable — latihan menulis test saja

### LLD problem-source

- [ashishps1/awesome-low-level-design](https://github.com/ashishps1/awesome-low-level-design) (28k★, GPL-3.0) — 25+ brief markdown ber-difficulty; TIDAK ada rate limiter di daftar-nya; brief doang (walkthrough Java) — implement Python sendiri
- [ravip18596/MachineCoding](https://github.com/ravip18596/MachineCoding) (Apache-2.0, aktif s.d. 26 Nov) — ter-maintain dari semua kandidat; **shape baru: `MovieTicketBookingSystem` seat-hold-with-expiry**; campuran Python/Go/Java, tanpa test

## Keputusan stack (fan-out riset, 2026-11-30)

### Exam-time (onsite 3 jam)

| Layer | Pilihan | Kenapa |
|---|---|---|
| Bahasa/tooling | Python + uv | `uv init` + lockfile dalam detik; evaluators tinggal jalankan |
| Ingest API | FastAPI + uvicorn, handler sync | Pydantic di boundary webhook = yang dinilai; ASGI test path bawaan |
| Storage | SQLite (`sqlite3` stdlib) + raw SQL | Zero infra; `ON CONFLICT(event_id) DO NOTHING` = idempotent ingest; transaction = event+state atomik. Kalau brief hint ke DB sungguhan (Gridwatch slice pakai Postgres 17): swap Postgres + psycopg3 sync — schema identik, tanpa ORM/alembic |
| Arsitektur event | TANPA queue/broker: sync handler + upsert; urutan event diselesaikan saat baca (ordering key); settlement = query | vendor retry = at-least-once → ditangkis idempotent apply, bukan broker |
| HTTP client | httpx + retry loop ~15 baris (hormati `Retry-After`, jittered backoff 429/5xx) | Satu dep untuk dua bentuk soal |
| Testing | pytest + freezegun + httpx ASGITransport (+ pytest-asyncio) | Freezegun untuk window settlement; itu set lengkapnya |
| OCPP (sesi charger) | `websockets` polos + pkg `ocpp` | Contoh resmi mobilityhouse v16 begitu caranya; FastAPI nambah glue tanpa nilai penilaian |

**Kafka: TIDAK di exam.** Gridwatch (take-home EV sungguhan) menulis Kafka hanya di arsitektur produksi lalu sengaja menggantinya dengan inbox Postgres + LISTEN/NOTIFY di slice yang dinilai (keputusan D7). Menyebut keputusan itu + tekanan yang akan memaksa Kafka (multi-consumer / replay / throughput > 1 node) terbaca lebih senior daripada memasangnya.

### Showcase (di rumah, portofolio)

- Postgres 16 + psycopg3 sync, raw SQL, `schema.sql` (tanpa alembic), docker-compose — industri CSMS pakai Postgres → kredibel.
- Satu upgrade "jujur": Redis Streams + consumer loop kecil ATAU transactional-outbox relay + paragraf README "di sini Kafka akan masuk di Qwello-scale, dan ini tekanannya". Menunjukkan boundary = judgment; menjalankan Kafka lokal = cargo-cult. Kalau mau pamer Kafka-benar: repo/compose profile terpisah, aiokafka, key = `charger_id` (per-charger ordering).
- Skip: ORM/alembic, Celery, tenacity, Docker di exam, lint config.

## Hindari / tidak untuk latihan

- `github.com/Qwello/*` — fork EVerest, sebagian stale (`everest-rust` bukan fork tapi original, dormant: push 2023-07). Cukup disebut "Rust masuk ke charging stack"
- [EVerest/everest-core](https://github.com/EVerest/everest-core) → ganti nama jadi **[EVerest/EVerest](https://github.com/EVerest/EVerest)** (302★, aktif) + [EVerest/libocpp](https://github.com/EVerest/libocpp) (C++)
- [ltekieli/librecharge](https://github.com/ltekieli/librecharge) — sudah keluar GitHub (404; Gitea self-hosted tidak bisa diverifikasi, domain tidak resolve)
- [NikhilJHA01/Machine-Coding-Round](https://github.com/NikhilJHA01/Machine-Coding-Round) (258★) — BUKAN backend: 22 folder semua React/frontend; nama nabrak [lavakumarThatisetti/Machine-Coding-Round](https://github.com/lavakumarThatisetti/Machine-Coding-Round) (521★, 551 file Java, 0 test, 0 Python — inspiration problem-statement saja, jangan dieksekusi)

## Skeleton repo (siap, 2026-11-30)

`uv` project + FastAPI + `uv run pytest` loop hijau, CLAUDE.md mini (test commands + keputusan stack), `.claude/settings.json` Stop-hook pytest (blok Claude berhenti sampai green), tanpa MCP. 0–1 MCP sengaja: konteks lebih murah. Schema/ingest/settlement = isi rehearsal A, bukan skeleton.

## Gap yang sudah dikonfirmasi

Tidak ada repo publik yang melakukan "dedup event OCPP terlambat/duplikat → sesi billing" end-to-end. Kombinasi latihan paling dekat: ocpp stream → FSM sesi → kWh akhir−awal → tarif.

Gap tambahan hasil riset 2026-11-30: tidak ada take-home brief perusahaan nyata gaya gridwatch yang baru, dan tidak ada repo latihan model data OCPI session→CDR — slot itu masih cuma spec [ocpi/ocpi](https://github.com/ocpi/ocpi).
