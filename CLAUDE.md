# qwello-exam — final round rehearsal skeleton

Format: ~3h coding + 30 min presentation, AI (Claude Code) explicitly allowed.
Stack (locked, dari riset 2026-11-30): Python 3.12 + uv, FastAPI + uvicorn (sync handlers),
SQLite (sqlite3 stdlib, raw SQL) — swap ke Postgres + psycopg3 HANYA jika brief hint DB sungguhan,
tanpa queue/broker; httpx untuk HTTP client; pytest + freezegun + httpx ASGITransport.

## Commands

- Run all tests: `uv run pytest -q`
- Run one file: `uv run pytest tests/test_health.py -q`
- Dev server: `uv run uvicorn app.main:app --reload`
- Lint/typecheck: tidak ada — jangan install tanpa kebutuhan riil.

## Conventions

- Schema raw SQL di `schema.sql` saat muncul; idempotent ingest via `ON CONFLICT(event_id) DO NOTHING`.
- Urutan event diselesaikan saat baca (ordering key), bukan saat tulis — vendor retry adalah at-least-once.
- Settlement = query, bukan state terpisah.
- Jangan tambah ORM, alembic, Celery, Kafka, Docker, lint config.
- Swap Postgres: psycopg3 + psycopg_pool, schema identik — jangan ubah arsitektur.
