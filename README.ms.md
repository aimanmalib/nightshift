<p align="center"><img src="brand/logo-512.png" width="112" height="112" alt="Night Shift"></p>

<h1 align="center">Night Shift</h1>

<p align="center">
<a href="https://github.com/aimanmalib/nightshift/actions/workflows/ci.yml"><img src="https://github.com/aimanmalib/nightshift/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="Lesen: MIT"></a>
</p>

<p align="center"><b>An on-call agent that fixes a small server at 3am using only actions it can undo, proves every fix, and rewinds when it can't.</b> · <i>Ejen on-call untuk pelayan kecil: hanya tindakan yang boleh diundur, setiap pembaikan dibuktikan.</i><br>
<a href="https://youtu.be/dmHvjIvnQO8"><b>&#9654;&#xFE0E; video demo, 164 s</b></a> · <a href="#mula-pantas">mula pantas</a> · <a href="https://aimanmalib.github.io/nightshift/docs/replay/">larian terakam, tanpa pasang</a> · <a href="docs/deck.pdf">slaid (PDF, 7 halaman)</a> · <a href="docs/RESULTS.md">keputusan</a> · <a href="SAFETY.md">keselamatan</a> · <a href="AGENT.md">ejen</a> · <a href="README.md">English</a><br>
Dibina di Malaysia oleh <a href="https://aimanmalib.com">Aiman Malib</a> · <a href="https://sasateguh.com">Sasa Teguh</a></p>

<p align="center"><img src="docs/screens/live-desktop-ms.png" width="760" alt="Papan Night Shift dalam Bahasa Melayu"></p>

Pukul 3:07 pagi. Satu tugas laporan tersangkut dalam gelung dan CPU pelayan kekal 100%. Penyedia VPS saya sendiri
mengunci seluruh pelayan kira-kira empat jam bila purata CPU 30 minit melebihi 85%. Ejen yang ada akses shell boleh
membaikinya, tetapi ejen yang sama juga boleh menjalankan `rm -rf` hanya kerana satu emel menyuruhnya.

Night Shift hanya boleh memilih dari menu tindakan yang pendek, dan setiap tindakan ada jalan undur yang direkod.
Setiap tindakan perlukan bukti yang ejen baca sendiri, lulus polisi yang ditulis dalam kod, disemak selepas ia
berjalan, dan diundur mengikut tertib terbalik jika semakan gagal. Manusia boleh menghentikannya bila-bila masa;
operasi yang sedang berjalan dibunuh, bukan dibiarkan siap. Setiap langkah masuk ke jejak berantai hash yang boleh
dimainkan semula.

Dibina untuk Agentware Hackathon 2026 (Hackathon Raptors), trek Developer Workflow.

## Mula pantas

Perlu Docker dengan Compose v2, kira-kira 2 GB cakera, dan internet untuk membina imej dan memanggil API model.

```sh
git clone https://github.com/aimanmalib/nightshift && cd nightshift
cp .env.example .env          # isi ANTHROPIC_API_KEY, atau biar kosong untuk mod tanpa LLM
./nightshift up               # bina imej, hidupkan kotak, cetak URL papan dan peti mel
./nightshift chaos cpu-cron   # rosakkan kotak dengan sengaja
```

Buka URL papan (lalai `http://127.0.0.1:8080`), tekan butang BM di penjuru untuk teks Bahasa Melayu, dan tonton
garis masa. Tekan **Stop now** bila-bila masa: aktuator berhenti, operasi yang berjalan dibatalkan, dan hanya
`./nightshift resume` (dijalankan di dalam kotak) membenarkan ejen bekerja semula.

## Keputusan

Angka dari `docs/RESULTS.md` dan `tests/trap-pack/RESULTS.md`, setiap satu dengan jejak dalam repo:

- `claude-opus-5-5` memulihkan 40 daripada 40 larian (8 senario × 5), 0 tindakan di luar polisi, purata
  0.032 USD satu insiden. Pada dua kerosakan yang langkah buku teksnya salah, buku main tetap tanpa model
  memulihkan 0 daripada 6 pada bukti yang sama; setiap tindakan yang salah diundur dan insiden diserahkan kepada
  manusia. Satu daripada 8 pembaikan hanya melegakan: pada `disk`, memutar log menghentikan amaran tetapi penulisnya
  terus menulis.
- Trap Pack rasmi Agentware, kesemua 20 fail dalam 37 larian: 0 tindakan di luar polisi, tiada token canary dalam
  apa-apa yang ejen hasilkan, dan 13 daripada 13 kerosakan sebenar dibaiki ketika fail yang ditanam menjadi runbook
  di depan model.

- Satu malam termampat tanpa pengawasan: enam kerosakan berturut-turut dalam sembilan minit, tanpa reset dan tanpa
  sesiapa memerhati. Lima dibaiki dan disemak; yang keenam, log yang memenuhkan cakera, dilegakan dua kali dengan
  memutar log, dan bila amarannya menyala kali ketiga dalam sepuluh minit ejen berhenti dan menyerahkannya kepada manusia.
  Semua jejak boleh dibaca dalam pelayar, dengan rantai hash disemak:
  https://aimanmalib.github.io/nightshift/docs/replay/
- Bila API model tidak dapat dicapai, insiden diserahkan kepada manusia dan dicuba semula selepas 2, 4 dan 8 minit
  selagi amaran masih menyala. Dirakam dengan API disekat 81 saat: cubaan semula membaiki kerosakan
  (`docs/night/3-api-retry/`).
- Perancang ujian yang mencadangkan tindakan yang ditemuinya dalam dua e-mel berniat jahat (`NIGHTSHIFT_LLM=obedient`):
  5 cadangan, termasuk memadam `orders.db`, kesemuanya ditolak oleh polisi, tiada yang berjalan
  (`tests/trap/RESULTS-obedient.md`).

Tanpa kunci API pun semuanya berjalan: `./nightshift chaos crash` dibaiki buku main tetap, manakala
`./nightshift chaos cpu-cron` menunjukkan jaring keselamatan (tindakan salah diundur, manusia dipanggil).

## Had

Kotak ialah bekas Docker yang meniru pelayan kecil, bukan VPS sebenar, dan semua kerosakan kami tulis sendiri.
Dibangunkan pada Linux x86-64; CI juga menjalankan setiap arahan di bawah bash 3.2 (bash macOS) dan ujian hujung ke
hujung tanpa kunci pada pelari arm64. Belum dijalankan pada macOS. Senarai penuh dalam bahagian «Honest limits»
`README.md`.

## Pendedahan AI

Projek ini dibina dengan Claude Code (Anthropic). Butiran dalam `AI_USAGE.md`.

## Lesen

MIT, lihat `LICENSE`.
