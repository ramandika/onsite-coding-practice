# qwello-exam — final round rehearsal skeleton

Format: ~3h coding + 30 min presentation, AI (Claude Code) explicitly allowed.
Stack (locked, dari riset 2026-11-30): Python 3.12 + uv, FastAPI + uvicorn (sync handlers),
SQLite (sqlite3 stdlib, raw SQL) — swap ke Postgres + psycopg3 HANYA jika brief hint DB sungguhan,
tanpa queue/broker; httpx untuk HTTP client; pytest + freezegun + httpx ASGITransport.

## Commands

Mesin lokal ini tidak punya uv/pytest — semua test jalan di Docker (colima daemon, image `qwello-exam-test`):

- Run all tests: `docker run --rm -v "$PWD":/app -w /app qwello-exam-test`
- Run one file: `docker run --rm -v "$PWD":/app -w /app qwello-exam-test python -m pytest tests/test_health.py -q`
- Dev server: `docker run --rm -p 8000:8000 -v "$PWD":/app -w /app qwello-exam-test python -m uvicorn app.main:app` (atau `python -m venv .venv && pip install -e .` bila butuh lokal)
- Rebuild image setelah deps berubah di `pyproject.toml`: `docker build -t qwello-exam-test --target test-runner .`
- Simulators (pilihan lewat `--target`, kode tetap di-mount):
  - HTTP vendor-event sim (gridwatch-style, skrip di `scripts/`): jalan dalam `qwello-exam-test`
  - OCPP charge-point sim: `docker build -t qwello-ocpp-sim --target ocpp-sim .` (ocpp==2.2.0 + websockets==17.4, pypi pkg mobilityhouse/ocpp)
- Kode app SELALU dari mount (`-v "$PWD":/app`) — edit kode tidak butuh rebuild; image hanya pin Python+deps.
- Kode app SELALU dari mount (`-v "$PWD":/app`) — edit kode tidak butuh rebuild; image hanya pin Python+deps.
- Infra juga di-container (sudah di-pull, tidak di-install lokal):
  - Postgres 17: `docker run --rm --name qwello-pg -p 5432:5432 -e POSTGRES_PASSWORD=qwello postgres:17-alpine`
  - Redis 7: `docker run --rm --name qwello-redis -p 6379:6379 redis:7-alpine`
- Lint/typecheck: tidak ada — jangan install tanpa kebutuhan riil.

Catatan: pilihan Docker itu **hanya harness lokal mesin ini** — exam-day tetap direncanakan pakai uv (lihat README "Keputusan stack"). "Tanpa Docker" di conventions di bawah berati arsitektur app tidak bergantung Docker (tanpa compose/multi-container), bukan tanpa image test-runner ini.

## Conventions

- Schema raw SQL di `schema.sql` saat muncul; idempotent ingest via `ON CONFLICT(event_id) DO NOTHING`.
- Urutan event diselesaikan saat baca (ordering key), bukan saat tulis — vendor retry adalah at-least-once.
- Settlement = query, bukan state terpisah.
- Jangan tambah ORM, alembic, Celery, Kafka, lint config.
- Swap Postgres: psycopg3 + psycopg_pool, schema identik — jangan ubah arsitektur.
