# Laporan P2 D2 Kelas 5A Kelompok 2

Gunakan main.tex dengan pdfLaTeX di Overleaf atau jalankan satu perintah dari folder ini.

    latexmk -pdf main.tex

PDF grafik telah disertakan sehingga kompilasi tidak perlu menjalankan skrip analisis. Paket berisi laporan, data D2 beserta atribusi di kartu data, dan bukti pilihan. Firmware lengkap dan pengujian perangkat di luar paket ini.

## Reproduksi
Gunakan Python 3.12.16, NumPy 2.3.5, scikit-learn 1.8.0, PyYAML 6.0.3 dan gnuplot 6.0.2 pdfcairo. Jalankan dari folder utama setelah mengekstrak ZIP.

    python validasi/ulangi.py
    python audit.py validasi/data/raw
    python validasi/grafik_data.py
    gnuplot grafik.gp

Perintah pertama mengecek hash data, melatih ulang baseline dua kali dalam direktori sementara serta membandingkan hasil dengan arsip revisi. Ridge memakai B5, B6, B7 sebagai batch validasi berurutan. Skrip audit menyimulasikan model.rs dan menulis ulang kasus_batas.csv. Dua sampel tambahan belum diuji di papan. Untuk merekam ulang keluaran audit, arahkan stdout ke berkas teks baru.

## Peta sumber
- Tabel data dan distribusi kelas bersumber dari validasi/data/raw dan bukti/kartu_data_D2.md. Berkas asli D2 menggunakan lisensi CC BY 4.0, A. Vergara, DOI 10.24432/C5MK6M.
- Metrik awal berada di bukti/metrik_P2.json. drift.dat dan matriks.dat disalin dari skor_per_lipatan.csv dan matriks_kerancuan.csv dalam bukti. Grafik tambahan memakai model.dat dari validasi/run1 dan validasi/ridge.csv.
- Hasil pelatihan baru berada di validasi/run1 dan run2. Lingkungan berbeda dari arsip awal. Log verifikasi ada di validasi/verifikasi.txt.
- Simulasi berasal dari bukti/model.rs, bukti/vektor_acuan.csv dan audit.txt. Analisis komunikasi memakai bukti/inference.rs, bukti/ota.rs, berkas gambar M4 sampai M6 serta berita_acara_integrasi.md. Rujukan gambar eksternal dalam berita acara tidak seluruhnya tersedia.
- Bagian 5 dan 6 memuat status dan keterbatasan. Termasuk pemetaan label, urutan commit, batas dan log pengujian fisik, replay, live, skema MQTT, rollback, integrasi I1–I6 dan persetujuan. Halaman pernyataan belum ditandatangani. Jangan memperlakukan catatan simulasi sebagai hasil fisik.
