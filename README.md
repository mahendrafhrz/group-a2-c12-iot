# IoT 5A Kelompok 2: Inferensi Sensor Gas di ESP32-S3 dan Telemetri MQTT

Repositori tugas Mata Kuliah Teknologi IoT, Kelas 5A Kelompok 2, Departemen Teknik Instrumentasi, Institut Teknologi Sepuluh Nopember. Tugas yang dikerjakan adalah **P2** pada himpunan data **D2** (*Gas Sensor Array Drift Dataset at Different Concentrations*), yaitu klasifikasi enam gas dengan model yang diinferensikan di ESP32-S3 dan dikirim sebagai telemetri MQTT ke platform Kelas 5C.

> **Status:** proyek ini belum selesai. Bagian yang sudah terbukti dan bagian yang belum dijelaskan di bawah. Setiap klaim memiliki berkas bukti di folder `hasil/`.

## Anggota

| Nama | NRP | Peran |
|---|---|---|
| Natasya Tiara Regina | 2042241026 | Kartu data D2, protokol validasi, dokumentasi laporan |
| Ghani Raihan Syakir | 2042241036 | Pelatihan dan kuantisasi model, firmware ESP32-S3, uji MQTT |

Dosen pengampu: Ahmad Radhy, S.Si., M.Si.

## Status Milestone

| Milestone | Status | Bukti |
|---|---|---|
| M1: Data dan lingkungan | Selesai, pemetaan label K4 `[PERLU VERIFIKASI]` | `data/kartu_data_D2.md`, `data/checksums.sha256` |
| M2: Konfigurasi, manifes, dan kontrak | Manifes beku dan terverifikasi. Tanda tangan kontrak `[BELUM]` | `hasil/manifes_uji.json`, `kontrak/` |
| M3: Pelatihan dan evaluasi | Selesai | `hasil/metrik_per_batch_m3.csv`, `hasil/model_P2.pkl` |
| M4: Inferensi di ESP32-S3 | Selesai (100/100 cocok, T-INF-03 median 161 µs) | `hasil/waktu_inferensi.csv`, `hasil/log_t_inf_03.txt` |
| M5: Telemetri MQTT | Sebagian (lihat bagian di bawah) | `firmware_uji/`, `hasil/` |
| M6: OTA dan rollback | `[BELUM]` | - |
| M7: Mode live | `[BELUM]` | - |
| M8: Laporan dan arsip | Laporan disusun, belum final | `dok/laporan.tex` |

## Data

Himpunan data D2 diambil dari UCI Machine Learning Repository (DOI `10.24432/C5MK6M`, lisensi CC BY 4.0). Dataset terdiri dari 13.910 baris dengan 128 fitur, dibagi menjadi 10 batch menurut bulan pengambilan (36 bulan).

Pembagian uji menggunakan protokol **Leave-One-Batch-Out arah maju**: model dilatih pada B1 sampai B7 dan diuji pada B8, B9, dan B10 secara terpisah, dengan jarak batch dan jarak bulan dilaporkan.

Pemetaan kode kelas 1 sampai 6 ke nama gas belum dikonfirmasi dan ditandai `[PERLU VERIFIKASI]` di `data/kartu_data_D2.md`.

## Hasil Utama

**Model (Python):** Macro-F1 per batch uji 0,8837 (B8), 0,7243 (B9), dan 0,7233 (B10). Rerata Macro-F1 antar-lipatan 0,7771. Dua run dengan seed yang sama menghasilkan keluaran identik. Sumber: `hasil/metrik_per_batch_m3.csv`.

**Inferensi di papan:** 100 vektor acuan cocok 100/100 antara ESP32-S3 dan Python. Waktu inferensi 1.000 pengulangan: median 161 µs, p95 175 µs, maksimum 229 µs. Firmware ini adalah firmware benchmark tanpa Wi-Fi (commit `51a14c0`).

**Memori model:** bobot 1.820 byte, penyangga kerja 524 byte.

## Telemetri MQTT (M5): Status Sebagian

Yang sudah terbukti:
- Pesan uji dari PC ke platform Kelas 5C (EMQX Cloud, TLS 8883) masuk ke basis data platform.
- Pesan uji dari PC ke broker Mosquitto lokal (`10.225.238.171:1883`) diterima subscriber.
- Papan ESP32-S3 tersambung Wi-Fi, TCP ke broker lokal, menerima CONNACK, dan mengirim PUBLISH QoS 0 (`firmware_uji/`).

Yang belum terbukti:
- Pesan dari papan ke platform Kelas 5C melalui TLS. Jembatan Mosquitto ke EMQX gagal pada jabat tangan TLS.
- Klien TLS di ESP32-S3. Pustaka `embedded-tls` 0.17 membutuhkan `ring`, yang tidak mendukung target Xtensa. Versi 0.19 membutuhkan stack generasi baru yang belum selesai.
- PUBLISH QoS 1 dengan PUBACK.

## Struktur Repositori

```
data/        Kartu data D2 dan checksum (data mentah tidak di-commit)
src/         Skrip Python: muat, latih, evaluasi, ekspor ke Rust
hasil/       Keluaran pengujian (metrik, log, CSV, manifes)
firmware/    Firmware benchmark M4 (tanpa Wi-Fi), jangan diubah
firmware_uji/ Firmware uji telemetri M5 (Wi-Fi, TCP, MQTT lokal)
kontrak/     Kontrak MQTT dan OTA v1.0 (draf, tanda tangan [BELUM])
dok/         Laporan LaTeX dan gambar bukti
```

## Cara Menjalankan

### Python

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install numpy pandas scikit-learn pyyaml
python src/muat.py
python src/metrik_per_batch_m3.py
```

Data mentah harus diletakkan di `data/raw/` (`batch1.dat` sampai `batch10.dat`). Verifikasi hash dengan `data/checksums.sha256`.

### Firmware (Rust, ESP32-S3)

Prasyarat: toolchain `esp` (`espup`), `espflash`, dan papan dalam download mode (tahan BOOT, tekan RST, lepas BOOT).

```bash
cd firmware_uji
cargo +esp build --release
cargo +esp run --release
```

Kredensial Wi-Fi dan MQTT disimpan di `src/wifi_secret.rs` dan `src/mqtt_secret.rs`. Kedua berkas ini **tidak di-commit** dan harus dibuat secara lokal. Format ada di bagian Keamanan.

## Keamanan

- Berkas `src/wifi_secret.rs` dan `src/mqtt_secret.rs` diabaikan Git lewat `.gitignore`. Jangan pernah menambahkannya ke commit.
- Kredensial broker tidak boleh dibagikan di chat, grup, atau repositori.
- Pesan uji diberi tanda `"synthetic": true` dan tidak dihitung sebagai data pengukuran.

## Kontrak

Topik dan muatan MQTT mengikuti `iot5/{tenant}/{device_id}/{kategori}/{subtopik}` dengan tenant `g02-g12` dan device `g02-b01`. Kontrak lengkap ada di `kontrak/kontrak_mqtt_v1.0.md` dan `kontrak/kontrak_ota_v1.0.md`. Kontrak dinyatakan beku oleh Kelas 5C; tanda tangan Kelas 5A dan dosen pengampu belum dilengkapi.

## Lisensi dan Atribusi

Dataset D2: Vergara et al. (UCI Machine Learning Repository), CC BY 4.0. Lihat `data/kartu_data_D2.md` untuk atribusi lengkap.

Kode di repositori ini dibuat untuk keperluan tugas kuliah.
