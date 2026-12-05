# Audit Overengineering — 2026-12-05

Hasil fanout review agent (app/schema + tests). Format: ✅ = penting, jangan sentuh. ⚠️ = overengineered.

## Verdict singkat

Arsitektur **benar** (flat module, no ORM/queue, sesuai conventions). Depth-nya yang kelewat
kaku: 3 ronde hardening nambah ~200–230 baris dari 724 (main.py 616 + db.py 55 + schema.sql 53).
Tests bagus (94 test, padat) — yang jelek adalah lapisan `verify_*.py` 541 baris yang **tidak pernah jalan**.

---

## Ingest & signature (`app/main.py`)

| Fitur | Lokasi | Status |
|---|---|---|
| Dedup via partial unique index `(node_id, ts, txn)` + `ON CONFLICT DO NOTHING` | `schema.sql:27,35-36`, `main.py:202-306` | ✅ penting (at-least-once, retry tidak buka sesi dua) |
| Ack (200) untuk bad payload + quarantine, never 4xx | `main.py:202-306` | ✅ penting (redelivery tak bisa fix malformed) |
| 503 + Retry-After saat DB `OperationalError` | `main.py:319-324` | ✅ penting |
| `_ts_canonical` fixed-width UTC (agar TEXT `ORDER BY` kronologis) | `main.py:84-91` | ✅ penting (ordering-at-read) |
| Validator field vendor → quarantine bukan 500 | `main.py:37-71` | ✅ penting (keep) |
| **HMAC variant matrix**: 2 header × hex/base64 digest × raw/base64 key × rotation list | `main.py:145-199` | ⚠️ overengineered — spec cuma 1 HMAC-SHA512 over raw body. ~40 → ~12 baris |
| **Malformed-body salvage**: per-field quarantine columns, re-validate `EventIn` di error handler, RecursionError guard | `main.py:194,206-222,327-351,379-452` | ⚠️ overengineered — spec cukup: simpan raw bytes + ack. ~80 → ~20 baris |
| **Triplicate duplicate resolution** (pre-SELECT + IntegrityError + rowcount==0) | `main.py:254-291` | ⚠️ overengineered — cukup bare `ON CONFLICT DO NOTHING` + 1 resolver. ~30 baris |
| Payload diterima `str\|list\|dict` + `_payload_key` canonicalization | `main.py:30,309-316` | ⚠️ overengineered — 1 bentuk payload yang pernah dikirim. → `str \| None` |
| Double body-size check | `main.py:189-196` | ⚠️ keep 1 saja |
| `/quarantine/replay` endpoint | `main.py:361-376` | ⚠️ borderline — nice demo flourish, tanpa requirement (17 baris) |

## Sessions & settlement (`main.py:471-611`)

| Fitur | Status |
|---|---|
| Window CTE, energy = max−meterStart, gap count, stale/closed, register_reset, synthetic row | ✅ penting — inti brief |
| Attach via epoch subtraction (cap 1 jam) | ⚠️ tidak ada di spec doc |
| Anti-recursion `NOT EXISTS` guards | ⚠️ tidak ada di spec doc |
| Clock-inverted-window special case | ⚠️ tidak ada di spec doc |
| Sanity bound 1000 kW + future-ts clamping (Python side) | ⚠️ diklaim dari spec §6 tapi §6 tidak berisi itu |

Catatan: guard-guard di /sessions ini hasil "verified issue" ronde 3 — kalau brief exam-day
menyinggung jam vendor kacau, mereka kembali relevan. Re-justify saat briefing.

## DB (`app/db.py`, `schema.sql`)

| Fitur | Status |
|---|---|
| WAL / busy_timeout / foreign_keys pragmas | ✅ penting (3 baris, real effect) |
| `ALTER TABLE` migration block untuk DB lama | ⚠️ overengineered — DB exam disposable, schema sudah `CREATE TABLE IF NOT EXISTS` → hapus (db.py:40-47) |
| Schema keseluruhan | ✅ semua kolom/tabel/index terpakai, tight |

## Tests

| Item | Status |
|---|---|
| 11 file `test_*.py` — 94 test, 1192 baris | ✅ bagus, padat, satu behavior per test |
| 11 file `verify_issue*.py` — 541 baris | ⚠️ **tidak pernah dikumpulkan pytest** (hanya match `test_*.py`), dead weight |
| `vcheck2.py`, `vcheck3.py`, `vcheck_future.py`, `vfixprobe.py` (root) | ⚠️ file kosong (0 bytes), tak di-import mana-mana → hapus |
| Duplikasi: offline-attach scenario 3× (test_sessions.py:190, test_attach_guard.py:48, test_review_fixes.py:42) | ⚠️ merge jadi 1 |
| Duplikasi: liveness di 3 file (test_liveness_status.py:55,31 vs test_sessions.py:106, test_coverage_edges.py:82/113) | ⚠️ merge jadi 1 |
| `client` fixture copy-paste 12×, helper `_post`/`_session`/`_berlin` ~9×, tanpa conftest.py | ⚠️ kecil — konsolidasi kalau bersih-bersih |
| `verify_issue4_body_cap.py` (413 body cap), `verify_issue10_whitespace_ids.py` (whitespace id) | 💡 2 skenario ini **tidak ter-coverage** di suite jalan — rename ke `test_*` agar hidup |

## Ringkasan angka

- App: **~200–230 baris dari 724 cuttable** tanpa kehilangan behavior terdokumentasi.
- Tests: **~560 baris deletable** (verify files + strays) + ~20–30 duplikat, **tanpa loss coverage** di 94 test jalan.
- Root cause: hardening ronde 1–3 pakai skrip lempar (`verify_*.py`), bukan test yang tersimpan.

## Urutan cleanup kalau mau (nol loss coverage)

1. Hapus 11 `verify_issue*.py` kecuali rename `verify_issue4_body_cap.py` → `test_body_cap.py`
   dan `verify_issue10_whitespace_ids.py` → `test_whitespace_ids.py`.
2. Hapus 4 file kosong root.
3. Pangkas main.py: HMAC matrix (~#1), salvage machinery (~#2), triplicate dedup (~#3), migration block.
4. Jalankan Docker suite: `docker run --rm -v "$PWD":/app -w /app qwello-exam-test`.
