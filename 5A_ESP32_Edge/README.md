<div align="center">

# Kelas 5A — Model D2 &amp; Firmware ESP32 (Edge)

### Klasifikasi Enam Gas Dataset D2, Inferensi Rust di ESP32, MQTT TLS &amp; OTA A/B

![python](https://img.shields.io/badge/python-3.12-blue)
![sklearn](https://img.shields.io/badge/scikit--learn-1.8-F7931E)
![rust](https://img.shields.io/badge/rust-no__std%20%2B%20std-orange)
![esp-idf](https://img.shields.io/badge/ESP--IDF-5.3.2-red)
![esp32](https://img.shields.io/badge/ESP32--S3%20%2B%20ESP32-OTA%20A%2FB-green)
![mqtt](https://img.shields.io/badge/mqtt-EMQX%20TLS%208883-purple)
![report](https://img.shields.io/badge/report-gnuplot%20%2B%20pdflatex-0B7285)

**Kelas 5A Kelompok 2 — Teknologi IoT, Semester 5, 2026**

| Nama | NRP | Peran |
| :--- | :---: | :--- |
| Natasya Tiara Regina | `2042241026` | Data card D2, protokol validasi Leave-One-Batch-Out, dokumentasi |
| Ghani Raihan Syakir | `2042241036` | Training dan kuantisasi model, firmware Rust, uji inferensi, MQTT TLS, OTA |

[**Laporan 5A (PDF)**](Laporan_5A_Kelompok2.pdf) &nbsp;·&nbsp;
[**README utama**](../README.md) &nbsp;·&nbsp;
[**Platform 5C**](../5C_Dashboard_Cloud/README.md) &nbsp;·&nbsp;
[**Laporan Final (PDF)**](../Laporan_Final/Laporan_Final_ETS_5A_5C.pdf)

</div>

---

## Daftar Isi

- [Overview](#overview)
- [Arsitektur](#arsitektur)
- [Fitur Utama](#fitur-utama)
- [Technology Stack](#technology-stack)
- [Hasil Utama](#hasil-utama)
- [Screenshots](#screenshots)
- [Struktur Folder](#struktur-folder)
- [Cara Menjalankan](#cara-menjalankan)
- [Status Milestone](#status-milestone)
- [Kebijakan Kredensial](#kebijakan-kredensial)

---

## Overview

Bagian **edge** dari sistem P2. Kelas 5A melatih model regresi logistik untuk enam gas (`Ethanol`, `Ethylene`, `Ammonia`, `Acetaldehyde`, `Acetone`, `Toluene`) pada dataset **D2** (*Gas Sensor Array Drift Dataset at Different Concentrations*, A. Vergara, UCI, DOI `10.24432/C5MK6M`, CC BY 4.0). Bobotnya dikuantisasi ke INT8 dan diekspor otomatis ke Rust.

Ada dua jalur firmware:

- **Benchmark M4** (`firmware/`): Rust `no_std` di ESP32-S3, menguji inferensi model D2 128 fitur sebanyak 1.000×.
- **Firmware utama** (`firmware_esp32/`): Rust `std` + ESP-IDF 5.3.2 di ESP32 `g02-b01`. Firmware ini menangani Wi-Fi, SNTP, MQTT TLS ke EMQX Cloud, payload sesuai kontrak v1.0, dan agen OTA dengan partisi A/B ke [platform Kelas 5C](../5C_Dashboard_Cloud/README.md).

---

## Arsitektur

![Arsitektur Kelas 5A](../docs/arsitektur_5a_v2.png)

Posisi 5A di sistem keseluruhan:

![Arsitektur keseluruhan](../docs/arsitektur_keseluruhan_v2.png)

---

## Fitur Utama

| Bagian | Fitur |
| :--- | :--- |
| Data | Hash SHA-256 B1–B10, jumlah baris dihitung sendiri (13.910), data card D2 |
| Validasi | Leave-One-Batch-Out maju: training B1–B7, uji B8/B9/B10; `StandardScaler` hanya di-fit pada data training; manifes uji dibekukan |
| Model | Regresi logistik (seed `20262027`) + pembanding Ridge; metrik per batch dan confusion matrix |
| Ekspor | `ekspor_rust.py` membangkitkan `model.rs` (bobot INT8, skala global, mean/scale FP32) dan 100 vektor acuan |
| Firmware M4 | `esp-hal` 0.22 `no_std`, inferensi 128 fitur, benchmark 1.000× dengan `black_box` |
| Firmware utama | `msg_id` `{device}-b{boot_id}-{counter}` di NVS, LWT 3 state, `telemetry/inference/raw/health`, OTA 10 state (chunk + SHA-256, anti-downgrade, `SELF_TEST`, `CONFIRMED`, rollback) |

---

## Technology Stack

| Lapisan | Teknologi |
| :--- | :--- |
| Training | Python 3.12, NumPy, scikit-learn, PyYAML |
| Grafik | gnuplot 6 (`pdfcairo`) |
| Firmware M4 | Rust `no_std`, `esp-hal` 0.22, `esp-hal-embassy` 0.5, target `xtensa-esp32s3-none-elf` |
| Firmware utama | Rust `std`, `esp-idf-svc` 0.51, ESP-IDF 5.3.2, target `xtensa-esp32-espidf` |
| Board | ESP32-S3 (8 MB, 240 MHz) untuk M4; ESP32 rev v3.1 (4 MB, 160 MHz) untuk integrasi |
| Komunikasi | MQTT TLS 8883 ke EMQX Cloud, `esp-x509-crt-bundle` |

---

## Hasil Utama

| Metrik | Nilai |
| :--- | :--- |
| Macro-F1 B8 / B9 / B10 | 0,8837 / 0,7243 / 0,7233 |
| Akurasi B8 / B9 / B10 | 0,9150 / 0,7362 / 0,7244 |
| Akurasi gabungan (Python / simulasi INT8) | 73,85% / 73,81% |
| Ukuran parameter model / buffer kerja | 1.820 byte / 524 byte |
| Waktu inferensi ESP32-S3 (median / p95 / maks, 1.000×) | 161 / 175 / 229 µs |
| OTA di ESP32 sampai `CONFIRMED` | 1.1.3, 1.5.0, 1.8.0 (slot A ↔ B) |

<p align="center">
  <img src="../docs/grafik_drift_5a.png" width="52%">
  <img src="../docs/grafik_confusion_5a.png" width="40%">
</p>

---

## Screenshots

**1. Inferensi firmware Rust di ESP32-S3 (M4)**

![M4](laporan_5a/M4.jpeg)

**2. Hardware M4: ESP32-S3 terhubung ke host**

<p align="center"><img src="laporan_5a/M4%20POTO%20HARDWERE.jpeg" width="60%"></p>

**3. Firmware utama: Wi-Fi, SNTP, MQTT TLS, inferensi, dan penerimaan `ota/offer`**

![MQTT TLS](laporan_5a/m5_mqtt_tls_offer.jpg)

**4. Bootloader ESP-IDF: tabel partisi A/B, aplikasi dimuat dari slot B**

![Bootloader](laporan_5a/m6_bootloader_partisi.jpg)

**5. Setelah OTA: `SELF_TEST` → `CONFIRMED` di slot B**

![OTA confirmed](laporan_5a/m6_ota_confirmed.jpg)

---

## Struktur Folder

```text
5A_ESP32_Edge/
├── Laporan_5A_Kelompok2.pdf  # laporan Kelas 5A
├── data/                  # D2 raw batch1–batch10, checksums.sha256, kartu_data_D2.md
├── src/
│   ├── konfigurasi.yaml   # batch training/uji, folder data dan hasil
│   ├── muat.py            # pembaca format libsvm D2
│   ├── latih.py           # training + evaluasi per batch
│   ├── ekspor_rust.py     # bobot INT8 → firmware/src/model.rs
│   └── gen_vektor_rs.py   # vektor acuan → firmware/src/vektor_uji.rs
├── hasil/                 # metrik_P2.json, skor_per_lipatan.csv, matriks_kerancuan.csv, manifes_uji.json
├── firmware/              # benchmark M4 (Rust no_std, ESP32-S3)
├── firmware_esp32/        # firmware utama (Rust std, ESP-IDF): main.rs, kontrak.rs, inference.rs, ota.rs
└── laporan_5a/            # bukti, validasi ulang, audit INT8, laporan asli Kelas 5A
```

---

## Cara Menjalankan

**1. Training dan ekspor model** (dari folder `5A_ESP32_Edge/`)
```bash
pip install numpy scikit-learn pyyaml
python src/latih.py
python src/ekspor_rust.py
python src/gen_vektor_rs.py   # vektor acuan → firmware/src/vektor_uji.rs
```

**2. Benchmark M4 di ESP32-S3**
```bash
cd firmware
cargo run --release        # runner: espflash flash --monitor (atur port di .cargo/config.toml)
```

**3. Firmware utama ESP32 (Rust std / ESP-IDF)**
```bash
cd firmware_esp32
cp cfg.toml.example cfg.toml   # isi Wi-Fi 2.4 GHz dan akun MQTT g02-b01 (jangan di-commit)
cargo build --release
espflash flash --monitor --partition-table partitions.csv target/xtensa-esp32-espidf/release/iot5-5a-esp32
```

Detail konfigurasi firmware: [`firmware_esp32/README.md`](firmware_esp32/README.md).

---

## Status Milestone

| Milestone | Status |
| :--- | :--- |
| M1 Data dan lingkungan | Selesai |
| M2 Konfigurasi, manifes, kontrak | Selesai, kontrak v1.0 ditandatangani 4 anggota |
| M3 Training dan evaluasi | Selesai (+ retraining dan pembanding Ridge) |
| M4 Inferensi di ESP32-S3 | Selesai, log mentah benchmark belum disertakan |
| M5 Telemetri MQTT TLS | Selesai: 0 penolakan dari 18.898 pesan, sesi kontinu 42 menit |
| M6 OTA A/B | OTA normal dan anti-downgrade lulus; rollback (T-OTA-04/05) belum terbukti |
| M7 Mode live | Belum (masih mode `replay`) |
| M8 Laporan | Laporan ETS gabungan: [`../Laporan_Final/Laporan_Final_ETS_5A_5C.pdf`](../Laporan_Final/Laporan_Final_ETS_5A_5C.pdf) |

---

## Kebijakan Kredensial

Password Wi-Fi dan MQTT hanya disimpan di `firmware_esp32/cfg.toml` lokal, yang diabaikan oleh `.gitignore`. Biner `.bin` tidak di-commit karena kredensial ikut tertanam saat build. Yang ada di repository hanya `cfg.toml.example`.

<div align="center">

Kelas 5A Kelompok 2 — Teknologi IoT, Departemen Teknik Instrumentasi, ITS

</div>
