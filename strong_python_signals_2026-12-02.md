# Strong Python Programming Skills

Konteks: bar dari postingan **Backend Developer** adalah "**Strong Python programming skills**" (bukan expert-level — itu kalimat postingan Senior SD). Terjemahan langsung ke stack locked (FastAPI sync + sqlite3 stdlib + pytest; OCPP 1.6 Central System).

---

## 1. Boundary rapi — Pydantic, biarkan FastAPI validasi

Request/response punya model. Error 422 natural dari framework, bukan `if not data: return 400` manual. Timezone-aware dari awal — billing window + timezone adalah spot klasik yang membedakan kandidat.

```python
# app/models.py
from pydantic import BaseModel, Field
from datetime import datetime

class MeterValue(BaseModel):
    event_id: str = Field(min_length=1)
    charger_id: str
    # datetime UTC-aware — invalid string = 422 tanpa kode tambahan
    recorded_at: datetime
    kwh: float = Field(ge=0)   # meter reset / negatif ditolak di gate

    model_config = {"str_strip_whitespace": True}
```

```
POST /events  body salah → 422 dengan isi error yang bisa dibaca vendor
POST /events  body benar → 201, idempotent
```

**Invariant yang diucapkan saat menulis:** semua timestamp internal UTC-aware; konversi lokal cuma di tepi.

## 2. sqlite3 dipakai seperti orang yang pernah memakainya

Tiga sinyal murah: `Row` factory, transaksi via `with conn:`, SQL selalu parametrized.

```python
# app/db.py
import sqlite3

def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row   # akses kolom by name, bukan tuple[3]
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
```

```python
# idempotent ingest — vendor retry adalah at-least-once
def ingest_event(conn: sqlite3.Connection, ev: MeterValue) -> bool:
    with conn:  # commit atomik; rollback otomatis saat exception
        cur = conn.execute(
            """
            INSERT INTO meter_values
                (event_id, charger_id, recorded_at, kwh)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(event_id) DO NOTHING
            """,
            (ev.event_id, ev.charger_id, ev.recorded_at, ev.kwh),
        )
    return cur.rowcount == 1  # True=baru, False=duplikat ditolak diam-diam
```

**Jangan pernah**: f-string SQL, `conn.execute` di route tanpa transaksi, `conn` global tanpa per-request lifecycle.

## 2b. sqlite under concurrency — dibahas sebelum ditanya

`ON CONFLICT` idiom (atas) tetap; yang membedakan: sqlite punya satu writer, dan `database is locked` muncul pada ingest konkuren. Senior yang pernah kena mengucapkan jawabannya tanpa diingatkan.

```python
def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")   # reader tidak menghalangi writer
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn
```

- Transaksi **pendek** (`with conn:`), tanpa I/O jaringan di dalam transaksi — kebijakan, bukan kebetulan.
- **Kalau ditanya "kenapa tidak async":** bukan "karena stack locked", tapi: bottleneck-nya disk, bukan network; event loop tidak menghasilkan apa-apa di handler yang cuma menunggu file; uvicorn tetap punya threadpool untuk sync. Ini harus terdengar seperti pernah memikirkannya, bukan doa.

## 3. Urutan diselesaikan saat baca — ordering key

Vendor retry + reorder → state dihitung dari query saat baca, bukan mesin state saat tulis. Delta per sampel (LAG), karena last-first DAN max-min sama-sama salah saat meter reset (100,105,0,3 → max-min=105, seharusnya 8).

```python
# app/settlement.py
def sessions_between(conn, start, end):
    # Trap (ketemu saat verifikasi dengan data 09:55,10:00,10:01 — meter 100,105,106,
    # window 10:00..10:01, truth 1.0 kWh): jika batas bawah window masuk ke query
    # dalam, LAG(...) IS NULL juga picu pasangan meter_start untuk baris pertama
    # DI WINDOW — session yang mulai sebelum window kehitung 6.0 kWh. Jadi delta
    # dihitung dari data penuh s.d. `end` (batas atas boleh; batas bawah tidak),
    # lalu session difilter di HAVING lewat batas transaksinya.
    rows = conn.execute(
        """
        SELECT charger_id, transaction_id,
               MIN(recorded_at) AS started,
               MAX(recorded_at) AS ended,
               SUM(delta) AS kwh
        FROM (
            SELECT m.charger_id, m.transaction_id, m.kwh, m.recorded_at,
                   CASE
                     WHEN LAG(m.kwh) OVER w IS NULL  -- sampel pertama: pasangkan
                       THEN m.kwh - t.meter_start    -- dengan meter_start (dari StartTransaction)
                     WHEN m.kwh < LAG(m.kwh) OVER w  -- reset: meter kembali ke rendah
                       THEN m.kwh
                     ELSE m.kwh - LAG(m.kwh) OVER w
                   END AS delta
            FROM meter_values m
            JOIN transactions t USING (transaction_id)
            WHERE m.recorded_at <= ?           -- batas atas saja; bawah tidak
            WINDOW w AS (PARTITION BY m.charger_id, m.transaction_id
                         ORDER BY m.recorded_at)
        )
        GROUP BY charger_id, transaction_id
        HAVING MIN(recorded_at) BETWEEN ? AND ?
        ORDER BY started
        """,
        (end, start, end),
    ).fetchall()
    return [dict(r) for r in rows]  # Row → dict untuk response
```

Timestamp dibanding string leksikal (`BETWEEN`, `ORDER BY`): simpan/binding sebagai **satu bentuk kanonik** — `datetime.isoformat()` UTC untuk semua, jangan campur `Z` dengan `+00:00`, urutan leksikal = urutan waktu.

Catatan verifikasi (dijalankan live di sqlite stdlib, 2026-12-02): klaim trap benar — dengan batas bawah di query dalam, hasil 6.0 kWh (delta pertama dipasangkan ke `meter_start`); versi final menghitung delta penuh dengan benar (test reset 100,105,0,3 → 8.0). Semantik yang harus dipahami: `HAVING MIN(recorded_at) BETWEEN` = **atribusi per start session** — session yang menyilang batas bawah window di-skip (energinya masuk penuh di hari session mulai), bukan dibagi per window. Ucapkan ini kalau evaluator tanya "session melewati tengah malam?" — jawabannya query ini tidak memotong; itu pilihan, bukan bug.

Komentar `# why` di sini = makanan presentasi: *"settlement adalah query, bukan state terpisah; delta per sampel tahan meter reset dan reorder."*

## 3b. Keputusan disertai alternatif yang ditolak

Setiap keputusan disertai satu kalimat "alternatif + kenapa ditolak", di kode ATAU di presentasi.

```python
# Alternatif yang ditolak:
# 1. State transaction terpisah (INSERT/UPDATE saat ingest) — harus di-reconcile
#    saat reorder/snapback vendor; 3 jam ini tak tertest-kan. Event log + query saat
#    baca membuat urutan tak pernah korup di data permanen.
# 2. Agregat incremental (running totals table) — penghematan tak terasa di
#    ukuran data exam; minatnya muncul saat 10x. (Diucapkan saat presentasi.)
```

> Kalau datanya 10x, saya materialisasi per-hari dan invalidate saat ingest; batasnya: 1 tulisan/hari/charger, ~10^5 baris/hari — masih aman di sqlite.

Dan idempotency di kedua tepi: `ON CONFLICT` di DB (§2) + **dedup key diturunkan dari kebenaran transport** — `(transaction_id, timestamp)`, sama persis di kedua attempt vendor retry. Invariant sebagai kalimat uji:
> "Key-nya harus stabil terhadap retry yang identik. Kalau ada timestamp server ikut, vendor retry dua kali menghasilkan dua baris — test dedup menangkapnya."

## 4. Test sebagai bukti — sepanjang build, bukan fase akhir

Satu fixture di `conftest.py`, `parametrize` untuk adversarial cases, `freezegun` untuk window. Endpoint selesai → test jalan sebelum lanjut.

```python
# tests/conftest.py
import pytest
from fastapi.testclient import TestClient  # via ASGITransport

@pytest.fixture()
def client(tmp_path):
    from app.main import create_app  # app factory menerima path DB
    app = create_app(f"sqlite:///{tmp_path}/test.db")
    with TestClient(app) as c:
        yield c
```

```python
# tests/test_ingest.py — duplicate-event test yang MENDAPAT idempotency
import pytest

@pytest.mark.parametrize("payload", [
    {"event_id": "e1", "charger_id": "cp1",
     "recorded_at": "2026-12-01T10:00:00+00:00", "kwh": 5.0},
])
def test_vendor_retry_is_idempotent(client, payload):
    assert client.post("/events", json=payload).status_code == 201
    r = client.post("/events", json=payload)          # retry yang sama
    assert r.status_code == 201
    # bukti: settlement tidak berubah
    settled = client.get("/settlement?date=2026-12-01").json()
    assert settled["kwh_total"] == 5.0  # bukan 10.0
```

```python
# window settlement — freezegun, clock injectable via freeze_time
from freezegun import freeze_time

@freeze_time("2026-12-02T00:05:00Z")
def test_daily_window_closes_after_utc_midnight(client):
    ...
```

**Pola test = risiko**: normal → happy path; boundary → tepi window/reorder; adversarial → duplicate/malformed/meter-reset; regression → bug yang barusan difix.

## 4b. Dua test yang biasanya tak ditulis

**Concurrency** — dua thread ingest event-id sama persis → satu insert baru, satu duplikat, settlement tak pernah 2x (ini yang membuktikan §2b, bukan klaim di README):

```python
def test_concurrent_ingest_is_idempotent(tmp_path):
    # satu conn per thread: sqlite3 tidak thread-safe share koneksi
    ...barriers + ThreadPoolExecutor...
    assert sum(inserted) == 1
```

**Dedup-key stability** — kalimat invariant di §3b dijadikan test: dua attempt dengan key yang sama → satu baris; key dengan timestamp server → dua baris (regression net saat key "diperbaiki").

## 4c. Self-correct satu bug dan biarkan terlihat

Bug yang ketemu via test sendiri lalu difix = sinyal rubric eksplisit. Contoh kalimat presentasi yang jujur dan dinilai positif:

> "Attempt pertama saya hitung `kwh` pakai `last - first`; test meter-reset menangkapnya — dua segmen dicampur jadi satu. Diganti delta per sampel (`LAG` window, satu `CASE` untuk reset), test hijau."

**Jangan** sembunyikan history commit; **jangan** juga dramatisasi — satu cukup. Level senior: tambah satu *design* yang berubah — "awalnya saya pakai state terpisah; test reorder menangkapnya; balik ke event-log." Dua sinyal di satu kalimat.

## 5. Sisi charger — OCPP: arah pesanan harus benar

Di OCPP 1.6, **charger yang mengirim** BootNotification / StartTransaction / MeterValues / StopTransaction (`cp.call(...)`), dan **Central System yang menerima** lewat `@on`. `@on(Action.start_transaction)` di sisi charger tidak pernah terpicu — itu bug arah. Tidak ada `POST /transactions` dari charger: spesifiknya, **Central System yang assign `transaction_id` di `StartTransaction.conf`**.

Dependensi: `uv add ocpp websockets` di menit pertama — keduanya tidak ada di pyproject skeleton. API di bawah mengikuti **ocpp 2.x** (yang dipasang `uv add ocpp` hari ini): enum members snake_case — `Action.BootNotification` sudah tidak ada.

Central System hidup di aplikasi FastAPI (websocket route) dan menulis ke sqlite langsung — tidak perlu HTTP-to-self:

```python
# app/ocpp.py — CS side: @on untuk pesan yang MASUK dari charger
from datetime import datetime, timezone

from ocpp.routing import on
from ocpp.v16 import ChargePoint, call_result
from ocpp.v16.enums import Action, RegistrationStatus

class Central(ChargePoint):
    @on(Action.boot_notification)
    async def boot(self, **kw):
        return call_result.BootNotification(
            # string ISO, bukan datetime: jalur ocpp pakai json.dumps — datetime
            # object tidak serializable (terverifikasi TypeError di ocpp 2.2.0)
            current_time=datetime.now(timezone.utc).isoformat(), interval=10,
            status=RegistrationStatus.accepted)

    # JANGAN beri nama handler `start` — menimpa ChargePoint.start() (recv loop
    # bawaan); CS mati begitu StartTransaction masuk (ketemu saat verifikasi).
    @on(Action.start_transaction)
    async def start_transaction(self, connector_id, id_tag, meter_start, timestamp, **kw):
        tx = open_transaction(conn, self.id, timestamp, int(meter_start))  # assign tx id di sini
        return call_result.StartTransaction(
            transaction_id=tx, id_tag_info={"status": "Accepted"})

    # ocpp 2.x (2.2.0 terverifikasi) konversi camelCase→snake_case REKURSIF:
    # 'sampledValue' datang sebagai 'sampled_value'. Dan schema menolak
    # 'timestamp' di dalam sampledValue (additionalProperties: false) — timestamp
    # yang dipakai adalah milik elemen meterValue (luar).
    @on(Action.meter_values)
    async def meter(self, transaction_id, meter_value, **kw):
        mv = meter_value[0]
        for s in mv["sampled_value"]:
            ingest_event(conn, MeterValue(
                event_id=f"{transaction_id}:{mv['timestamp']}",  # dedup key
                charger_id=self.id, transaction_id=int(transaction_id),
                recorded_at=mv["timestamp"], kwh=float(s["value"]) / 1000.0))
        return call_result.MeterValues()

    @on(Action.stop_transaction)  # snake_case: Action.StopTransaction tidak ada di 2.x
    async def stop(self, meter_stop, timestamp, transaction_id, **kw):
        close_transaction(conn, int(transaction_id), timestamp, int(meter_stop))
        return call_result.StopTransaction(id_tag_info={"status": "Accepted"})
```

Di `app/main.py`, tampilkan sebagai route websocket — wrap FastAPI `WebSocket` jadi interface send/recv kecil (~10 baris) karena `ocpp` butuh `.send()`/`.recv()`, lalu `asyncio.create_task(Central(cp_id, ws).start())` per koneksi.

```python
# charger/sim.py — KLIEN yang mengirim; butuh cp.start() jalan (recv loop)
import asyncio, websockets
from ocpp.v16 import ChargePoint, call

async def session(cp: ChargePoint):
    await cp.call(call.BootNotification(charge_point_model="qwl", charge_point_vendor="qwello"))
    tx = await cp.call(call.StartTransaction(connector_id=1, id_tag="vendor",
                                             meter_start=0, timestamp=now_iso()))
    tx_id = tx.transaction_id                       # CS yang menentukan nilainya
    for kwh in (1, 2, 3):
        # connector_id wajib — tanpa ini konstruksi gagal TypeError (schema juga required)
        await cp.call(call.MeterValues(connector_id=1, transaction_id=tx_id, meter_value=[
            {"timestamp": now_iso(),
             "sampledValue": [{"value": str(kwh * 1000)}]}]))
    await cp.call(call.StopTransaction(meter_stop=3000, timestamp=now_iso(),
                                       transaction_id=tx_id))

async def main():
    async with websockets.connect(
        "ws://localhost:8000/ocpp/cp-001", subprotocols=["ocpp1.6"]
    ) as ws:
        cp = ChargePoint("cp-001", ws)
        await asyncio.gather(cp.start(), session(cp))   # start() = recv loop

asyncio.run(main())
```

Sinyal yang terlihat di sini: arah pesanan benar (`@on` di CS, `cp.call` di charger), `transaction_id` di-assign CS sesuai spec, dedup key tetap `(transaction_id, timestamp)` untuk retry MeterValues, dan simulator jadi *bukti hidup* di presentasi — jalankan skripnya, tampilkan settlement berubah.

## 6. Python depth — terlihat dari 2–3 hal yang tepat, bukan banyak fitur

| Pilih | Jangan |
|---|---|
| `contextlib.contextmanager` untuk satu resource pattern (conn lifecycle) | Class hierarchy / Protocol untuk satu implementasi |
| typing yang benar di tepi (pydantic, response_model) | `from __future__ import annotations` di file yang tak punya tanda tangan |
| `datetime` UTC-aware end-to-end; uji `timezone.utc` vs naive di test | "konversi nanti" — bug klasik |
| sqlite `Row` → dict di tepi API; domain tetap tuple/namedtuple | ORM / dataclass 3 layer |
| generator untuk export/batch, bukan build list raksasa | `fetchall()` semua baris lalu for |
| `dataclasses.field(frozen=True)` hanya untuk value object nyata | 1 dataclass per tabel untuk gaya |

Penalti senior justru lebih tajam: satu file tanpa error handling yang berarti jauh lebih kelihatan pada level senior; kode harus terbaca seperti kode tim, bukan latihan kata.

## 7. Performance sebagai pengukuran + EXPLAIN, bukan optimasi

- Index nyata: unique `(event_id)` (dedup terpaksa) + composite `(charger_id, transaction_id, recorded_at)` (settlement); satu kalimat "yang lain biarkan dulu — ukur, bukan tebak".
- `EXPLAIN QUERY PLAN` dibawakan di terminal saat presentasi, 10 detik, nilai tinggi.
- Pagination di read API (`LIMIT/OFFSET` atau keyset — pilih satu, jelaskan kenapa itu cukup di 3 jam): LIMIT lebih pendek; keyset dibahas lisan sebagai jawaban kalau dikritik.
- Jangan benchmark buatan; satu test yang menyentuh ukuran data (misal 1000 event) cukup.

Verifikasi kode 2026-12-02: §1 (pydantic 422×3 + 201), §2 (ON CONFLICT rowcount True/False), §3 (SQL trap + reset di sqlite stdlib), §4b (2 thread, conn-per-thread, 1 insert baru), §5 **end-to-end** melawan ocpp 2.2.0 + websockets 17.4 (BootNotification → StartTransaction CS-assign tx → 3× MeterValues → StopTransaction → settlement 3.0 kWh). Bug di snippet lama yang dibenahi: `Action.StopTransaction` → `stop_transaction`; `sampledValue` → `sampled_value` (konversi snake_case rekursif); timestamp per-sample tidak valid di schema — dipakai timestamp meterValue.
