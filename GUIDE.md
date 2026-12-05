# GUIDE — Peta ke qwello (format ~3h + 30 min)

Format: ~3 jam coding + 30 menit presentasi, backend feature (FastAPI + SQLite, API + DB).
Distribusi waktu yang riset sarankan:

1. **Edge/boundary correctness + tests sepanjang jalan** — termasuk duplicate-event test,
   karena vendor retry adalah at-least-once (idempotency via `ON CONFLICT(event_id) DO NOTHING`
   — dan tulis test yang membuktikannya).
2. Invariant disebutkan eksplisit: ordering key diselesaikan saat baca (settlement = query,
   bukan state terpisah) = sinyal "stated invariant".
3. **Sisa waktu → cuts jujur di README**: apa yang di-skip, kenapa, plus "what you'd do with
   more time". Cut yang natural: no queue/broker, no ORM, SQLite dulu
   dengan swap-path ke Postgres + psycopg3 yang sudah jalan di desain.
4. **Presentasi — siapkan 3 jawaban standar**:
   - Struktur kenapa begini (raw SQL, sync handlers, settlement sebagai query).
   - Apa yang break di 100x scale (SQLite write contention → Postgres, ingest throughput,
     query settlement di volume besar).
   - Bagaimana menambahkan ommission (queue bila brief berubah, Postgres swap, observability).

**Setiap baris kode harus bisa dibela.** Pengganti: kalau pakai AI/Claude, lo wajib paham alasan
tiap keputusan — presentasi adalah saat itu diuji.
