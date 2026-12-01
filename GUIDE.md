# GUIDE — Apa yang sebenarnya dinilai di onsite coding test (build-a-feature + presentasi)

Hasil deep research 2026-12-01: 22 sumber, 105 klaim diekstrak, 25 diverifikasi adversarial (18 lolos, 7 gugur).
Konteks lo: final round ~3 jam coding + 30 menit presentasi, backend feature (FastAPI + SQLite, API + DB).

## TL;DR

Interviewer menscore **4 dimensi inti**: communication, problem solving, technical competency, testing —
dengan correctness *necessary but not sufficient*. Sinyal terkuat: boundary/edge-case correctness dengan
invariant yang disebutkan, test berbasis risiko sepanjang build, dan **trade-off reasoning di presentasi**.
Kandidat yang salah optimasi = finishing 100%, over-engineering, polish README. Submission ~70% yang bersih,
tested, dan terjelaskan hampir selalu mengalahkan kandidat yang mengirim 100% lebar dan untested.

## Rubric inti (kredibilitas tinggi)

Ex-Meta interviewer (Tech Interview Handbook) — verbatim, dipakai FAANG/MANGA:

1. **Communication** — clarifying questions, explain approach while coding.
2. **Problem solving** — approach, trade-offs, self-correction.
3. **Technical competency** — seberapa cepat & akurat implementasi, code quality, DRY.
4. **Testing** — common & corner cases tested? bugs di-self-correct?

Skala anchored strong-no → strong-yes (Holloway: excellent = solid yes; fair di soal mudah = solid no).
PracHub: 5 sinyal gabungan — correctness, problem solving, communication, testing, code quality.
Correctness selalu *necessary but not sufficient* di semua sumber terverifikasi.

## Sinyal kuat vs lemah per dimensi

### Correctness — dinilai di boundary, bukan happy path
- **Kuat**: restate contract, sebutkan invariant, verifikasi edge/boundary behavior.
- **Lemah**: jalan di happy path dengan asumsi input tersembunyi.
- Bobot kecepatan implementasi & "syntax errors" ada, tapi cuma 1-of-4, bukan dominan di format multi-jam.
- Di satu rubric reviewer independen: code organization 30% + judgment vs correctness 25% —
  **code quality dan judgment bobotnya lebih tinggi dari raw correctness**.

### Testing — risk-based, sepanjang build
- Pilih tipe test sesuai risiko: normal, boundary, duplicate, adversarial, regression.
- Dilakukan di sepanjang build, BUKAN fase test di akhir; ukuran suite bukan skor.
- **Bug terkirim tidak dihukum berat.** Sinyal negatif yang fatal: tidak bisa menemukan bug sendiri
  saat ditunjuk. Self-corrected bug selama build = sinyal positif. (Holloway, verbatim.)

### Code quality & judgment
- Struktur, naming, function boundaries yang masuk akal **tanpa penjelasan verbal**.
- Reviewer membaca test coverage lo sebagai bagian dari kualitas.

## Yang kandidat salah optimasi (dipenalti)

1. **Over-engineering** (Redis/Kafka/microservices untuk prompt sederhana) → poor pragmatic judgment.
   (2-1 vote: penalized judgment signal, bukan auto-reject — ada counterexample DHH menerima submission
   gold-plated.)
2. **Jawaban "optimal" hafalan tanpa penjelasan** — kalah dari baseline disebut + improvement justified.
3. **Breadth > depth** — 70% bersih/tested/terjelaskan mengalahkan 100% lebar/untested.
4. **README polish menutupi fitur hilang** — tidak bisa. Label "future work" untuk requirement yang
   tidak diimplementasi adalah *reviewer trigger*. Yang diminta: **cuts yang disengaja, didokumentasikan
   jujur** — apa yang di-skip, kenapa, dan bagaimana scale-kan di production size.

Primer langsung: PostHog handbook — "resist the urge to gold-plate", "200 good lines are enough";
Monzo — "no bonus points for additional functionality", "it's not a speed test".

## Bagian presentasi / walkthrough

Dinilai sebagai **trade-off reasoning, bukan feature count**. Khas Monzo/PostHog:

- Kenapa kodenya distruktur begini?
- Apa yang break di 100x scale?
- Bagaimana menambahkan fitur yang di-omit? Apa yang dilakukan dengan waktu lebih?
- Prioritization & design instincts — "reasoned trade-offs" > solusi sempurna.

PostHog: *"If a candidate can't explain and defend their solution, it doesn't matter how polished it
looks"*. Kandidat yang gagal membela submission sendiri di bawah questioning ringan → reject atau
down-level. Ini juga cara submission AI-yang-dicopy gugur — makanya setiap baris kode harus lo pahami.

## Klaim yang GUGUR verifikasi (0-3 vote) — jangan percaya blog prep vendors

- Error handling = hard pass/fail gate → **tidak**. Tetap discore sebagai signal, bukan auto-kill.
  (Struktural error responses tetap disarankan, tapi sebagai weighted signal.)
- README/docs = gate → **tidak**. "Reviewer tidak akan run submission tanpa docs" tidak terbukti.
- "Rubric eksplisit 4 area (documentation/code quality/testing/security)" → tidak terverifikasi.
- "Checklist triage 15-30 menit pertama (time-to-boot, lint, tests, API design)" → tidak terverifikasi.
- "Reviewer eksplisit TIDAK menscore feature count/cleverness/coverage" → ditolak: feature count
  memang tidak dibobot tinggi, tapi klaim "absen dari kriteria" terlalu keras.

## Peta ke qwello (format ~3h + 30 min)

Format ini = format Monzo persis (4h timeboxed + review call). Distribusi waktu yang riset sarankan:

1. **Edge/boundary correctness + tests sepanjang jalan** — termasuk duplicate-event test,
   karena vendor retry adalah at-least-once (idempotency via `ON CONFLICT(event_id) DO NOTHING`
   — dan tulis test yang membuktikannya).
2. Invariant disebutkan eksplisit: ordering key diselesaikan saat baca (settlement = query,
   bukan state terpisah) = sinyal "stated invariant" persis yang rubric cari.
3. **Sisa waktu → cuts jujur di README**: apa yang di-skip, kenapa, plus "what you'd do with
   more time" (wording persis Monzo). Cut yang natural: no queue/broker, no ORM, SQLite dulu
   dengan swap-path ke Postgres + psycopg3 yang sudah jalan di desain.
4. **Presentasi — siapkan 3 jawaban standar**:
   - Struktur kenapa begini (raw SQL, sync handlers, settlement sebagai query).
   - Apa yang break di 100x scale (SQLite write contention → Postgres, ingest throughput,
     query settlement di volume besar).
   - Bagaimana menambahkan ommission (queue bila brief berubah, Postgres swap, observability).

**Setiap baris kode harus bisa dibela.** Pengganti: kalau pakai AI/Claude, lo wajib paham alasan
tiap keputusan — presentasi adalah saat itu diuji.

## Caveat

- Tidak ada rubric primer untuk format timed ~3 jam yang ditemukan — detail rubric ditransfer
  via analogy dari format algorithmic 45-60 menit dan take-home.
- Sebagian besar sumber korroborasi blog-grade; anchor primer terkuat: Monzo, PostHog,
  Tech Interview Handbook, Holloway.
- Bobot antar-company berbeda; daftar dimensi = konvergensi, bukan standar resmi.

## Sumber utama

- Tech Interview Handbook (ex-Meta) — <https://www.techinterviewhandbook.org/coding-interview-rubrics/>
- Monzo backend hiring — <https://monzo.com/blog/demystifying-the-backend-engineering-interview-process>
- PostHog engineering hiring — <https://posthog.com/handbook/people/hiring-process/engineering-hiring>
- Holloway — <https://www.holloway.com/g/technical-recruiting-hiring/sections/building-rubrics>
- LeadDev rubric guide — <https://leaddev.com/hiring/how-create-interview-rubric-actually-works>
- PracHub — <https://prachub.com/resources/what-do-coding-interviewers-evaluate-correctness-communication-testing-and-code-quality>
