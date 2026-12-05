# TEST — TDD di format onsite timeboxed (~3h + 30 min)

Catatan: ini ekstrapolasi/judgment praktis, bukan hasil riset terverifikasi.

## Jawaban singkat

TDD sebagai disiplin penuh itu netral-ke-berisiko di format ini; bentuk ringannya yang dipakai.

## Kenapa bentuk ringan TDD itu menang

Prinsipnya: test dilakukan di sepanjang build (bukan fase test di akhir), dan tipe test
dipilih sesuai risikonya — normal, boundary, duplicate, adversarial, regression.

Loop TDD — tulis test untuk case berikutnya → implement → lanjut — menghasilkan itu secara
alami; testnya mengiringi build, bukan numpuk di akhir.

Prinsip kedua yang ikut: *bugs di-self-correct saat build* itu sinyal positif. TDD memaksakan
siklus kecil yang membuat self-correction terjadi terus-menerus dan terlihat.

## Kenapa TDD dogmatis itu bocor waktu

1. **Red-green-refactor penuh untuk happy path itu mubazir.** Endpoint yang jelas bentuknya
   (mis. `GET /health`) — testnya gak menghasilkan design insight, hanya menunda implementasi.
   Test-after cukup, malah lebih jujur.
2. **Test-first itu buruk buat eksplorasi.** Kalau bentuk solusinya belum kelihatan
   (mis. ordering key diselesaikan di read path), menulis test dulu = mengunci asumsi yang
   mungkin salah. Tulis test dulu *setelah* bentuknya kelihatan, bukan sebelum.
3. **Suite besar bukan skor**. TDD dogmatis
   cenderung menumpuk suite padahal risikonya gak mengimbangi — depth > breadth.

## Praktik untuk hari-H: risk-based TDD, bukan TDD penuh

- **Test-first** untuk semua case yang benar-benar risiko:
  - duplicate event — idempotensi `ON CONFLICT(event_id) DO NOTHING`
  - ordering key di read path (settlement = query)
  - boundary payload, error vendor
  Ini tempat correctness di boundary terlihat.
- **Test-after (atau sekali jalan)** untuk happy path & trivial: health check, CRUD yang
  bentuknya sudah jelas.
- **Satu test per risiko**, bukan satu test per fungsi — sesuai "ukuran suite bukan skor".

Bonus presentasi: kalau ditanya "gimana kamu approach testing?", jawaban
*"test-first untuk boundary cases karena di situlah correctness-nya, test-after untuk
plumbing"* adalah trade-off reasoning yang discore.

## Satu test yang wajib test-first

Test yang membuktikan idempotensi (kirim event yang sama dua kali → tetap satu record)
wajib ada, dan untuk case ini tulis *test-nya dulu sebelum schema* — TDD yang bagian
paling murah dan paling bernilai.
