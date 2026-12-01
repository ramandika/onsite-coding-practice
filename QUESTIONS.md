# QUESTIONS — Bank pertanyaan prediksi walkthrough (30 menit)

Merged dari 4 persona interviewer independen. Format: **P** = pertanyaan, *sinyal*, jawaban kuat.
Target: implementasi yang akan dibangun pagi exam (repo saat ini skeleton).

## Core — muncul di ≥3 persona (hampir pasti ditanya)

1. **Settlement = query, bukan state. Pertahankan — kapan ini keputusan yang salah?**
   *sinyal:* paham invariant vs hafalan. Kuat: dua sisi; selalu-current + no dual-write drift; salah
   saat agregasi berat → covering index → materialized rollup → read replica, bukan arsitektur baru.

2. **Event retry dengan `event_id` sama tapi payload beda — apa yang terjadi di setiap lapisan?**
   *sinyal:* mengerti idempotency sebagai kontrak, bukan `ON CONFLICT` magic. Kuat: first-write-wins,
   correction = event baru dengan ID baru; payload beda di ID sama = bug vendor, keluarkan, jangan bisukan
   diam-diam; tahu bagian test yang membuktikannya.

3. **Ordering key-nya apa, kenapa benar, dan apa yang break kalau dua event share key?**
   *sinyal:* invariant disebut atau hand-waved. Kuat: sequence/event_time + tie-breaker deterministik
   (atau jujur di-label cut); karena at-least-once, write path tidak boleh andalkan urutan kedatangan.
   Test-nya bound ke kolom ordering, bukan wallclock.

4. **100x volume — apa yang pecah pertama, ceiling-nya berapa, perbaikan urut apa?**
   *sinyal:* tahu edge desainnya sendiri. Kuat: SQLite single-writer → WAL + busy_timeout + batched insert;
   symptom = `database is locked`; lalu Postgres+psycopg_pool. 100x burst = back-pressure, bukan Kafka.

5. **Postgres swap secara konkret: file mana berubah, mana tidak?**
   *sinyal:* swap-path nyata atau kalimat README. Kuat: driver/connection layer berubah; schema.sql,
   handler, settlement query tidak; tabel append-only + dedup + invariant carry over.

6. **Kenapa no queue? Bukan jawaban "brief melarang".**
   *sinyal:* deliberate cut vs scope dodge. Kuat: vendor sudah at-least-once + retry; dedup jalan di DB;
   WAL + transactional insert menutup crash mid-request; boundary keputusan: 100x burst → back-pressure,
   dan kalau brief berubah — ingest endpoint jadi publish, dedup/ordering pindah ke consumer,
   settlement query tetap (seam-nya nyata).

7. **Batch 500 event, 1 invalid — apa yang terjadi dengan 499 lainnya? Atoik per-batch atau per-event?**
   *sinyal:* transaction boundary dipikirkan. Kuat: unit failure dipilih secara sadar, konsisten dengan
   idempotent re-delivery, bisa dipertahankan.

8. **Apa bug yang kamu temukan & perbaiki sendiri hari ini? (bukan teoretis)**
   *sinyal:* self-corrected bug = sinyal positif; bug yang tidak bisa ditemukan saat ditunjuk = fatal.
   Kuat: satu cerita spesifik dengan test yang tertinggal sebagai bukti.

9. **Apa yang kamu pakai AI? Di mana AI salah hari ini, dan bagaimana kamu menangkapnya?**
   *sinyal:* ownership. Kuat: satu koreksi spesifik yang findable di diff + alasannya; "semuanya benar"
   = review belum dilakukan atau build trivial. Setiap baris kode harus bisa dijelaskan saat ditunjuk.

10. **Pada cut-daftarmu: mana yang kamu undo dulu, kenapa, dan apa yang masih tidak akan kamu lakukan?**
    *sinyal:* "future work" tanpa rencana = reviewer trigger. Kuat: satu item dengan paket konkret
    ("middleware + signature check, setengah hari"), trigger condition untuk revisit, plus named non-goal
    ("tetap no Celery — ingest path belum butuh").

## Tests (persona code reviewer)

11. **Test duplicate-mu kirim payload identik. Yang mana yang membuktikan row asli bertahan, bukan
    cuma respons sama?** — kuat: akui gap, tambah case duplikat payload-berubah, keputusan sadar.
12. **Test freezegun-mu validasi apa? Assertion mana yang gagal kalau ordering kolomnya salah?**
    — kuat: dua event, received_at/sequence beda → settlement beda, bind ke kolom, bukan jam.
13. **Test apa yang kamu putuskan TIDAK ditulis, dan kenapa gap itu nyaman?** — kuat: gap nyata
    dengan keputusan di baliknya (no concurrency test masuk akal di SQLite), bukan "semua tercakup".
14. **Mana satu test yang kamu simpan kalau cuma boleh satu, dan bug apa yang ditangkapnya?**
15. **`ASGITransport` itu sekuensial — test apa yang bahkan tidak bisa menjalankan harness itu?**
    — kuat: akui limit transport, verifikasi idempotency logis, SQLite menyerialisasi writer.

## Code quality / API contract

16. **Tanpa penjelasan verbalmu, di mana orang yang baca schema.sql+entrypoint salah baca niatmu?**
    — kuat: menunjuk nama yang sempat dipertimbangkan dan diperbaiki.
17. **Parsing/validation di router — batasan fungsinya apa, kapan kamu extract, kapan tidak?**
18. **Event valid-format dengan amount negatif — 400, 202+flag, atau terima mentah? Settlement jadi apa?**
    — kuat: keputusan bisnis dengan trade-off, bukan reflex 400.
19. **Tunjukkan kasus di mana klaim idempotent `DO NOTHING`mu berbohong.** — kuat: sudah dipertimbangkan
    saat menulis; sengaja drop + test; tahu test duplicate-nya membuktikan apa.
20. **Klien lihat apa saat `database is locked`? Keputusan 500-mu kebijakan atau kebetulan?**
    — kuat: tahu persis di mana 500 bisa muncul; 5xx klien-retryable = policy sadar, ingest at-least-once.

## Serangan langsung (persona adversarial)

21. **Walk me through settlement SQL-nya. Query plan di 10 juta event?**
22. **Vendor replay seluruh batch kemarin, sekarang. End to end, apa yang terjadi?** — kuat:
    trace ke DO NOTHING, recompute settlement = harmless; late correction = event_id baru = fakta baru.
23. **Sync handler + raw SQL: settlement report 8 detik — request berikutnya ke mana?** — kuat:
    akui blokir single-worker; fix urut: index → timeout/LIMIT → rollup → replica.
24. **No ORM — di satu titik mana raw SQL melukaimu?** — kuat: biaya nyata disebut + kenapa tetap
    dipilih; biaya nol = klaim tak diuji.
25. **Input apa yang endpoint ingest terima tapi seharusnya tidak?** — kuat: gap diakui jujur +
    validasi pertama yang ditambahkan + exploit yang ditutup.
26. **Desainmu tadi — di mana dia di kode? Tunjukkan.** (kalau tidak bisa dibuka tanpa ragu = reject pattern)
27. **Kamu bilang "kami handle itu" — test hari ini yang membuktikannya? Jalankan.**
28. **Schema & index: buatanmu atau AI? Index mana yang menggandeng settlement query, dan biaya
    write-nya?** — kuat: setiap index dipetakan ke query penggunanya.
29. **"Pick satu keputusan yang akan kamu ulangi kalau 3 jam mulai lagi — apa yang berubah untuk user?**
    ("tidak ada" = instant down-level; jawab di <20 detik, tahu blast radius-nya.)
30. **Buktikan live: duplicate kemarin tidak korupsi settlement — dari POST kedua vendor ke angka
    settled, sebut tiap tabel/query/transaction.** (pemilik build: 60 detik; agent-output: tersandung)

## Empat "satu pertanyaan" dari persona masing-masing

- **Judge:** pilih satu keputusan yang redo → perubahan user-visible (#29).
- **Architect:** retry, `event_id` sama, payload beda — tiap lapisan & keputusan di situ (#2).
- **Reviewer:** tunjukkan di mana `DO NOTHING` berbohong (#19).
- **Adversarial:** trace live duplicate → settled amount (#30).

## Latihan cara pakai

1. Jawab #1–#10 lisan tanpa lihat kode, masing-masing ≤90 detik.
2. Buka kode sungguhan untuk #26, #28, #30 — jawabannya harus file nyata, bukan abstraksi.
3. Siapkan TIGA cerita: satu self-corrected bug (#8), satu koreksi AI (#9), satu cut dengan rencana (#10).
4. Test yang membuktikan duplicate/out-of-order harus bisa dijalankan bareng (#27).
