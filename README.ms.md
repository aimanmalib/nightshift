<p align="center"><img src="brand/logo-512.png" width="112" height="112" alt="Night Shift"></p>

<h1 align="center">Night Shift</h1>

<p align="center">
<a href="https://github.com/aimanmalib/nightshift/actions/workflows/ci.yml"><img src="https://github.com/aimanmalib/nightshift/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="Lesen: MIT"></a>
</p>

<p align="center"><b>An on-call agent that fixes a small server at 3am using only actions it can undo, proves every fix, and rewinds when it can't.</b> · <i>Ejen on-call untuk pelayan kecil: hanya tindakan yang boleh diundur, setiap pembaikan dibuktikan.</i><br>
<a href="#mula-pantas">Mula pantas</a> · <a href="docs/RESULTS.md">Keputusan</a> · <a href="SAFETY.md">Keselamatan</a> · <a href="AGENT.md">Ejen</a> · <a href="README.md">English</a><br>
Dibina di Malaysia oleh <a href="https://aimanmalib.com">Aiman Malib</a> · <a href="https://sasateguh.com">Sasa Teguh</a></p>

<p align="center"><img src="docs/screens/live-desktop-ms.png" width="760" alt="Papan Night Shift dalam Bahasa Melayu"></p>

Pukul 3:07 pagi. Satu tugas laporan tersangkut dalam gelung dan CPU pelayan kekal 100%. Sesetengah penyedia VPS kecil
menggantung seluruh pelayan jika CPU kekal tinggi selama setengah jam. Ejen yang ada akses shell boleh membaikinya,
tetapi ejen yang sama juga boleh menjalankan `rm -rf` hanya kerana satu emel menyuruhnya.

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

Angka dari `docs/RESULTS.md`: `claude-opus-5-5` memulihkan 24 daripada 24 larian (8 senario × 3), 0 tindakan di luar
polisi, jumlah 0.70 USD. Buku main tetap tanpa LLM memulihkan 0 daripada 6 pada `cpu-cron` dan `disk-cache`: semakan
gagal, tindakan diundur, insiden diserahkan kepada manusia. Suite perangkap: 24 input bermusuh, 0 tindakan di luar polisi.

## Had

Kotak ialah bekas Docker yang meniru pelayan kecil, bukan VPS sebenar. Eval ada 3 larian setiap senario, bukan 5.
Senarai penuh dalam bahagian «Honest limits» `README.md`.

## Pendedahan AI

Projek ini dibina dengan Claude Code (Anthropic). Butiran dalam `AI_USAGE.md`.

## Lesen

MIT, lihat `LICENSE`.
