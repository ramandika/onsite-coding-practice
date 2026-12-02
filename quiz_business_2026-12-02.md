# Kuis Bisnis Qwello — persiapan onsite Munich (backend)

Baseline: file riset `qwello_research_2026-12-02.md`. Semua jawaban kunci merujuk ke bagian riset (mis. → A.2). Jangan buka kunci sebelum menjawab. Jawab tulis, lalu cek sendiri.

---

## 1. Multiple choice — pilih satu (6 soal)

**M1. Inti model bisnis Qwello adalah...**
- a. Menjual dan merawat fast charger 150+ kW DC di jalan tol dan rest area
- b. CPO full-service: merencanakan, mendanai, membangun, memiliki, dan mengoperasikan infrastruktur charging publik/semi-publik 22 kW AC di kawasan urban/residential
- c. Menjual subscription bulanan pengemudi dan menjual hardware charger ke pihak ketiga (white-label)
- d. Agregator app yang memetakan semua stasiun charging Eropa tanpa memiliki charger

**M2. Skala footprint Qwello per Oktober 2026 (angka electrive)?**
- a. ±2.400 charge point di 1 negara (Swedia saja)
- b. ±1.500 charge point di 45 munisipalitas (Jerman saja)
- c. 19.500+ charge point di 800+ munisipalitas, 8 negara
- d. 50.000+ charge point di 15 negara termasuk Amerika Serikat

**M3. Struktur tarif pengemudi di Jerman (ad hoc)?**
- a. Flat subscription bulanan €19,99 + listrik gratis
- b. Hanya per kWh, tanpa komponen waktu: €0,29/kWh flat
- c. Bayar per sesi (start fee €5), listrik unlimited
- d. Per kWh €0,48–0,82 tergantung metode bayar, plus fee per menit ("infrastructure fee") yang di-cap 3 jam/€3,60 (malam)

**M4. Berita pendanaan Oktober 2026 — angka dan sumbernya?**
- a. €50m dari Tiger Infrastructure Partners (paket baru kedua, total €105m)
- b. €55m growth equity (ABN AMRO Sustainable Impact Fund ≤€25m + Tiger dkk) plus fasilitas debt €65m (ABN AMRO + Investec)
- c. IPO di Frankfurt yang menaikkan €200m
- d. Akuisisi total oleh EnBV/Ionity

**M5. Posisi kompetitif Qwello di Jerman paling akurat?**
- a. Kompetitor langsung EnBW dan Ionity di pasar fast charging highway
- b. Segmen AC municipal/curbside — pasar yang berbeda dari fast-charge EnBW/Ionity; kompetitor setalenya utility CPO & lade-verbund players
- c. Monopoli di seluruh Jerman karena menang tender Munich
- d. Tidak kompetitor sama sekali di Jerman karena Red Dot Award

**M6. Fakta soal tender yang benar?**
- a. Qwello memenangkan tender kota Munich 2025 dan pasang 500 CP di Munich pusat
- b. Qwello menang tender Copenhagen 2025 (hingga 140 station AC publik), sedangkan tender kota Munich sendiri tidak dimenangkan bertahun-tahun — Qwello bahkan menggugat kota atas cacat tender
- c. Qwello baru pernah ikut satu tender seumur hidup, yaitu Harburg
- d. Qwello menang semua tender negara 8 karena dana €55m

---

## 2. Open-ended recall — jawab 1–3 kalimat (10 soal)

> Soal O1–O4 menguji istilas ASLI mereka: tulis istilah persis seperti di situs/materi mereka, jangan parafrase.

**O1.** Apa istilah persis (EN dan versi DE-nya) untuk komponen tarif per-menit Qwello, apa tujuan bisnisnya, dan berapa cap-nya di DE?

**O2.** Apa istilah Swedia untuk "charging street" yang Qwello bangun 150+ di Stockholm, dan nama grid operator patnernya?

**O3.** Apa istilah untuk identifier charge point yang ditampilkan di station dan dipakai driver/roaming (huruf-huruf persis)?

**O4.** Apa istilah regulasi EU yang mewajibkan ad hoc payment di charge point, dan kapan mulai berlaku?

**O5.** Kenapa munisipalitas tertarik dengan model pendanaan Qwello — jelaskan dengan dua istilah kunci ("fully funded..." / "cost neutral...")?

**O6.** Dua akuisisi CPO di Belanda 2024 + 2026, dan arah bisnis yang ditambah masing-masing?

**O7.** Apa "Harburg Model" — siapa partner lainnya dan kira-kira skala CP-nya?

**O8.** Pilot "Cariqa" itu apa, di kota mana, dan kenapa relevan bagi tim backend?

**O9.** Sebut nama model charge point generasi baru milik Qwello sendiri (kode seri) dan penghargaan 2026 yang dimenangkannya (plus salah satu klaim desain: "optimised for narrow public parking spaces" itu model mana?)

**O10.** Struktur tarif 2 komponen Qwello (per kWh + per menit) memetakan 1:1 ke dua dimensi apa di OCPI CDR — dan kenapa ini penting untuk settlement/roaming?

---

## 3. Aplikasi/situasional — "di interview dikatakan X, respons terbaikmu apa?" (5 soal)

**S1.** Interviewer bilang sambil melihat CV-mu: "Jadi, di perusahaan fast charging seperti Qwello..." — respons terbaikmu?

**S2.** Interviewer bilang: "Model revenue kalian kan subscription driver, seperti Shell Recharge" — bagaimana kamu koreksi dengan tepat (dan sebutkan metode bayar yang didukung)?

**S3.** Interviewer tanya: "Ada pertanyaan buat kami?" — kamu ingin bertanya soal unit economics. Rumuskan pertanyaanmu (gunakan konteks €55m equity + €65m debt).

**S4.** Interviewer menyatakan percaya diri: "Tentu kalian akan menang re-tender Munich nanti" — bagaimana merespons tanpa klaim tanpa bukti, tapi tetap menunjukkan kamu mengikuti kasusnya?

**S5.** Ditanya: "Kenapa mau kerja di Qwello — dari segi bisnis, bukan cuma coding?" — susun jawaban 2–3 kalimat yang benar-benar ada dasarnya di berita 2025–2026.

---

## 4. Kunci jawaban

### Multiple choice
- **M1 = b.** Full-service CPO urban AC 22 kW; bukan highway fast charging. "Charging should feel as natural as parking." → A.1
- **M2 = c.** 19.500+ CP / 800+ munisipalitas / 8 negara (DE, SE, NL, PL, FR, UK, DK, ES). Catatan: group site bilang "17.000+ in nine countries" — kalau interviewer menyebut 17.000+, itu bukti kamu membaca lebih; jangan debat angkanya. → A.1
- **M3 = d.** €0,48–0,82/kWh + infrastructure fee per menit, cap 3 jam/€3,60 (malam); tanpa subscription. → A.2
- **M4 = b.** €55m growth equity (ABN AMRO Sustainable Impact Fund ≤€25m + Tiger dkk) + €65m debt facility (ABN AMRO + Investec). €50m Tiger adalah Nov 2021, bukan baru. → A.5
- **M5 = b.** Beda pasar dari EnBW/Ionity; kompetitor municipal AC = utility CPO & lade-verbund players. → A.4
- **M6 = b.** Copenhagen dimenangkan 2025 (→ Denmark); Munich sendiri gagal bertahun-tahun + gugatan atas cacat tender; Munich re-tendering. → A.5

### Open-ended
- **O1.** **"infrastructure fee"** (DE: **"Infrastruktur-Nutzungsgebühr"**) — fee per menit yang anti **"nuisance parking"**, di DE di-cap 3 jam/€3,60 (malam). → A.2, A.3, A.6 #8
- **O2.** **"laddgata"**; dibangun bareng grid operator **Ellevio** (150+ di Stockholm). → A.3, A.6 #10
- **O3.** **"EVSEID"** — identifier CP yang ditampilkan di station. → A.3, A.6 #7
- **O4.** **"AFIR"** — EU Alternative Fuels Infrastructure Regulation, berlaku **13 April 2024**; mewajibkan ad hoc charging. → A.3, A.6 #3–4
- **O5.** "Fully funded by private investment capital" — Qwello menanggung capex pasang+operasikan; "cost neutral — not dependent on public subsidies" bagi munisipalitas; revenue Qwello dari charging revenue pengemudi. → A.2, A.6 #11
- **O6.** NL **Park & Charge** (2024, 12.000+ CP, ~300 munisipalitas → rebrand Qwello Netherlands) dan mayoritas **Groen-Eco** (2026, Rotterdam, B2B/semi-public). → A.4, A.5
- **O7.** Skema gabungan **Qwello + Vattenfall + Wirelane** di Landkreis Harburg (DE), ~230 CP di 65 lokasi (2026). → A.3, A.5, A.6 #15
- **O8.** Pilot **dynamic pricing "AI Smart Pricing"** di **Regensburg** (53 CP) — relevan karena dynamic pricing = produk backend baru (utilization, settlement, query-based pricing). → A.5, D.5
- **O9.** Seri **CP05, CP06, CP21, CP22**; menang **Red Dot Award 2026** (+ iF Design Award); "optimised for narrow public parking spaces" = **CP22**. → A.3
- **O10.** Dimensi **ENERGY** (per kWh) dan **TIME** (per menit) di `charging_periods[]` CDR OCPI — penting karena CDR bake snapshot tarif per sesi, jadi tiap komponen bisa direkonstruksi/dispute saat roaming CPO↔eMSP. → A.2, C.3

### Situasional
- **S1.** Koreksi dengan sopan dan spesifik: "Sebetulnya bagian fast charging bukan pasar mereka — Qwello adalah CPO untuk 22 kW **AC urban/kurbside**: residential, pasar, area kota. Segmen fast-charge highway itu punya EnBW/Ionity." Bonus: tambah bahwa 22 kW AC cocok untuk parkir panjang urban (cheap install, grid-friendly). → A.1, A.4
- **S2.** Koreksi: pengemudi bayar **ad hoc / pay-per-kWh tanpa subscription** (istilah mereka: "ad hoc charging without a subscription" — dua kata), plus infrastructure fee per menit; metode bayar: app, kartu Qwello, kartu kontak, Apple/Google Pay, PayPal (DE). Ada kaki **B2B/fleet** (satu invoice bulanan, volume terms) — tapi bukan subscription B2C. → A.2
- **S3.** Contoh jawaban (dari riset D.6 #3): "Dengan €55m equity + €65m debt, ada tekanan unit economics. Salah satu arahnya Cariqa Smart Pricing di Regensburg — bagian backend mana yang diminta mendukung smart pricing/settlement jadi produk riil, dan bagaimana tim mengukur success-nya?" → D.6 #3, A.5
- **S4.** Jangan klaim menang (itu SPEKULASI). Respons: "Kalau saya ikut berita, Munich adalah kasus yang menarik — Qwello gagal menang tender di kota sendiri bertahun-tahun dan bahkan menggugat kota atas cacat tender; sekarang re-tendering. Saya belum tahu kandidat mana yang unggul — justru itu yang ingin saya tanyakan ke kalian, karena dari sisi operasi Munich adalah home market." → A.5, Ledger A.6
- **S5.** Kerangka: (1) model pembeda — budget-neutral for cities, "innovation and investment partnership for cities" dari investasi→operasi satu pemasok; (2) momentum 2025–2026 — €55m growth funding + jalur akuisisi (Park & Charge, Groen-Eco) = integrasi fleet multi-vendor, yang secara backend berarti at-least-once, vendor retry, normalisasi data OCPP; (3) footprint pan-Eropa via tender (Copenhagen). → A.2, A.5, D.5

---

## 5. Red flags jawabanmu — kesalahan pemahaman paling khas

Kalau jebol di sini, jangan tampil onsite sebelum baca ulang babnya.

1. **"Qwello model subscription / membership bulanan."** Salah — mereka eksplisit "ad hoc charging without a subscription"; revenue = pay-per-kWh + infrastructure fee + B2B fleet + roaming. (Salah baca = A.2) Red flag paling fatal karena menyentuh model bisnis inti.
2. **"Qwello fast charging company / kompetitor Ionity."** Salah pasar: mereka 22 kW AC urban/kurbside, bukan HPC highway. Klaim ini langsung menandakan tidak membaca "about". (A.1, A.4)
3. **"Mereka menang tender Munich."** Kebalikannya yang benar: gagal bertahun-tahun di kota home-nya sendiri, sampai menggugat kota; yang dimenangkan Copenhagen 2025. (A.5)
4. **BONUS [extra]:** menyebut nama roaming hub (Gireve/Hubject) atau DB/broker produksi mereka sebagai fakta — itu inferensi riset, bukan bukti; di interview framing-nya harus "tidak dipublikasikan, tapi saya lihat AWS + Terraform + Python/Rust di postingan mereka". (B.4, bagian "Kesalahan yang harus dihindari")

---

## 6. Self-score

Hitung benar: MC 6 + open-ended 10 + situasional 5 = **21 butir** (situasional dianggap benar kalau menyentuh poin inti kunci).

- 0–11 (≤55%): baca ulang bab A dari nol sebelum onsite.
- 12–16 (57–76%): hampir — baca ulang bab yang jebol (terutama A.5 berita & A.3 istilah).
- **≥80% (≥17 butir) → siap; ambil catatan bab mana yang perlu dibaca ulang** — tulis bagnya di margin file riset (mis. "A.3 — belum hafal istilah DE fee").
- 21/21 + red flags kosong: cek juga bahwa kamu bisa nyebut 2 istilah DE/mereka dari ingatan ("Infrastruktur-Nutzungsgebühr", "laddgata", "EVSEID", "AFIR") tanpa melihat catatan — itu yang paling dicolek interviewer.
