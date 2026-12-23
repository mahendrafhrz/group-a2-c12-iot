# Laporan Evaluasi Tengah Semester (ETS) Teknologi IoT — Integrasi Kelas 5A Kelompok 2 dan Kelas 5C Kelompok 12

Laporan ETS gabungan: **`laporan_final/main.pdf`** (sumber `laporan_final/main.tex`).
Platform cloud: [IoT Monitoring & OTA Platform — Class 5C](https://iotproject-production-512c39c2.up.railway.app/) (Railway, EMQX Cloud, Supabase).

## Anggota
| Nama | Kelas | NRP |
|---|---|---|
| Natasya Tiara Regina | 5A | 2042241026 |
| Ghani Raihan Syakir | 5A | 2042241036 |
| Evan Javier Firdausi Malik | 5C | 2042241010 |
| Mahendra Dwi Fahreza | 5C | 2042241023 |

Pembagian kerja lengkap ada di Bab 8 (Pernyataan Integritas).

## Kompilasi laporan (satu perintah)
```bash
cd laporan_final && pdflatex -no-shell-escape main && bibtex main && pdflatex -no-shell-escape main && pdflatex -no-shell-escape main
```
Angka 5C dibangkitkan ulang dengan `python 5C_Kelompok12/dok/alat/analisis_akhir.py` (menulis `nilai_akhir.tex`).
Versi: pdfTeX 3.141592653-2.6-1.40.25 (TeX Live 2023), gnuplot 6.0 (pdfcairo).

## Isi arsip
| Folder | Isi |
|---|---|
| `laporan_final/` | Laporan gabungan: `main.tex`, `nilai.tex` (angka 5A), `nilai_akhir.tex` (angka 5C), `referensi.bib`, grafik dan gambar |
| `5A_Kelompok2/` | Arsip Kelas 5A: data D2, bukti, validasi, skrip grafik, laporan 5A asli |
| `5C_Kelompok12/` | Arsip Kelas 5C `IoT5_5C_12_M8`: platform, rantai laporan M7, hasil, data Supabase, kontrak, laporan 5C asli |

## Susunan laporan
1. Pendahuluan dan ringkasan kedua kelas
2. Arsitektur sistem: keseluruhan, Kelas 5A, Kelas 5C
3. Kontrak MQTT dan OTA v1.0 + lembar pengesahan (tanda tangan keempat anggota)
4. Pekerjaan Kelas 5A
5. Pekerjaan Kelas 5C
6. Integrasi: sesi 21 Desember 2026 dan berita acara I1–I6
7. Kesimpulan dan rekomendasi
8. Pernyataan integritas

Lampiran D berisi dokumentasi presentasi ETS (`laporan_final/dokumentasi/presentasi_ets.jpg`).

## Butir terbuka
- I4: kegagalan OTA tercatat dan tampil di dashboard, tetapi `ROLLED_BACK` belum terjadi; T-OTA-02/03/04/05/07 belum diuji.
- Tanda tangan dosen pengampu pada lembar pengesahan kontrak.

## Kredensial
Arsip tidak memuat kata sandi, token, connection string, maupun kunci privat. `.env` dan `cfg.toml` tidak disertakan.
