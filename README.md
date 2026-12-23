<div align="center">

# Sistem IoT Klasifikasi Enam Gas Dataset D2

### Firmware Rust ESP32 (5A Edge) &harr; Platform Cloud MQTT, OTA & Automated Reporting (5C)

![rust](https://img.shields.io/badge/rust-ESP--IDF%205.3.2-orange)
![esp32](https://img.shields.io/badge/ESP32-OTA%20A%2FB-green)
![python](https://img.shields.io/badge/python-3.12-blue)
![fastapi](https://img.shields.io/badge/fastapi-0.115%2B-teal)
![mqtt](https://img.shields.io/badge/mqtt-EMQX%20TLS%208883-purple)
![supabase](https://img.shields.io/badge/supabase-postgresql-3ECF8E)
![railway](https://img.shields.io/badge/railway-deployed-black)
![report](https://img.shields.io/badge/report-gnuplot%20%2B%20pdflatex-0B7285)

**Laporan Evaluasi Tengah Semester (ETS) — Mata Kuliah Teknologi IoT**<br>
Kelas 5A Kelompok 2 &amp; Kelas 5C Kelompok 12 — Departemen Teknik Instrumentasi, Fakultas Vokasi, ITS

| Nama | Kelas | NRP |
| :--- | :---: | :---: |
| Natasya Tiara Regina | 5A | `2042241026` |
| Ghani Raihan Syakir | 5A | `2042241036` |
| Evan Javier Firdausi Malik | 5C | `2042241010` |
| Mahendra Dwi Fahreza | 5C | `2042241023` |

Dosen Pengampu: **Ahmad Radhy, S.Si., M.Si.**

[**Laporan Final (PDF)**](Laporan_Final/Laporan_Final_ETS_5A_5C.pdf) &nbsp;·&nbsp;
[**Live Dashboard**](https://iotproject-production-512c39c2.up.railway.app/) &nbsp;·&nbsp;
[**Kelas 5A (ESP32)**](5A_ESP32_Edge/README.md) &nbsp;·&nbsp;
[**Kelas 5C (Dashboard)**](5C_Dashboard_Cloud/README.md)

</div>

---

## Daftar Isi

- [Overview](#overview)
- [Arsitektur Sistem](#arsitektur-sistem)
- [Fitur Utama](#fitur-utama)
- [Technology Stack](#technology-stack)
- [Hasil Utama](#hasil-utama)
- [Screenshots](#screenshots)
- [Struktur Repository](#struktur-repository)
- [Cara Menjalankan](#cara-menjalankan)
- [Kontrak MQTT dan OTA v1.0](#kontrak-mqtt-dan-ota-v10)
- [Status Pengujian dan Butir Terbuka](#status-pengujian-dan-butir-terbuka)
- [Kebijakan Kredensial](#kebijakan-kredensial)
- [Dokumentasi ETS](#dokumentasi-ets)

---

## Overview

Proyek P2 ini menggabungkan dua sisi dari satu sistem IoT:

- **Kelas 5A (edge):** melatih model regresi logistik untuk klasifikasi enam gas (`Ethanol`, `Ethylene`, `Ammonia`, `Acetaldehyde`, `Acetone`, `Toluene`) pada dataset D2 (*Gas Sensor Array Drift Dataset at Different Concentrations*, UCI, CC BY 4.0). Bobotnya dikuantisasi ke INT8 dan diuji di ESP32-S3. Firmware Rust `std` (ESP-IDF 5.3.2) pada ESP32 `g02-b01` mengirim telemetri dan menerima update firmware OTA dengan partisi A/B.
- **Kelas 5C (cloud):** platform yang berjalan penuh di cloud. Broker **EMQX Cloud** (TLS 8883 + ACL), layanan `iot_project` di **Railway** (ingestion V1–V8, dashboard D1–D7, server OTA, pipeline laporan M7), dan database **Supabase PostgreSQL**.

Kedua kelas hanya terhubung melalui broker MQTT, mengikuti **Kontrak MQTT dan OTA v1.0** yang ditandatangani keempat anggota.

Detail tiap kelas ada di README masing-masing folder:

| Folder | Isi |
| :--- | :--- |
| [`5A_ESP32_Edge/`](5A_ESP32_Edge/README.md) | Model D2, training Python, firmware Rust ESP32-S3 dan ESP32 (MQTT TLS, OTA A/B). Laporan: [`Laporan_5A_Kelompok2.pdf`](5A_ESP32_Edge/Laporan_5A_Kelompok2.pdf) |
| [`5C_Dashboard_Cloud/`](5C_Dashboard_Cloud/README.md) | Platform cloud: ingestion, dashboard, server OTA, pipeline laporan M7. Laporan: [`Laporan_5C_Kelompok12.pdf`](5C_Dashboard_Cloud/Laporan_5C_Kelompok12.pdf) |
| [`Laporan_Final/`](Laporan_Final/Laporan_Final_ETS_5A_5C.pdf) | Laporan ETS gabungan |

---

## Arsitektur Sistem

### Arsitektur keseluruhan

![Arsitektur keseluruhan](docs/arsitektur_keseluruhan_v2.png)

### Arsitektur Kelas 5A (edge)

![Arsitektur Kelas 5A](docs/arsitektur_5a_v2.png)

### Arsitektur Kelas 5C (cloud)

![Arsitektur Kelas 5C](docs/arsitektur_5c.png)

---

## Fitur Utama

| Sisi | Fitur |
| :--- | :--- |
| 5A | Pipeline training Python (Leave-One-Batch-Out maju, B1–B7 → B8–B10), ekspor bobot INT8 otomatis ke `model.rs`, benchmark inferensi 1.000× di ESP32-S3 |
| 5A | Firmware Rust `std`: Wi-Fi, SNTP, MQTT TLS (`esp-x509-crt-bundle`), payload sesuai kontrak v1.0, agen OTA (chunk + SHA-256, slot A/B, self-test, NVS) |
| 5C | Ingestion dengan validasi 8 tahap (V1–V8), dead-letter `surat_mati`, deduplikasi QoS 1 lewat `UNIQUE(device_id, msg_id)` |
| 5C | Dashboard D1–D7: status 3 state (online / shutdown / LWT), versi firmware dan slot aktif, sebaran 6 gas, progres OTA + deteksi `STALLED`, KPI, alarm, historical explorer |
| 5C | Server OTA: firmware registry, manifest, chunk 2048 B stop-and-wait dengan `ota/ack`, state machine 10 state |
| 5C | Laporan otomatis M7 satu perintah: SQL → `stat.json` → gnuplot → `nilai.tex` → `pdflatex -no-shell-escape` |

---

## Technology Stack

| Lapisan | Teknologi |
| :--- | :--- |
| Training (5A) | Python 3.12, NumPy, scikit-learn, PyYAML, gnuplot 6 |
| Firmware (5A) | Rust `no_std` (`esp-hal` 0.22) untuk benchmark M4; Rust `std` (`esp-idf-svc` 0.51, ESP-IDF 5.3.2) untuk firmware utama |
| Broker | EMQX Cloud Serverless, MQTT TLS 8883, ACL per klien |
| Backend (5C) | FastAPI + Uvicorn, `paho-mqtt`, `psycopg3`, Docker |
| Database | Supabase PostgreSQL (produksi), SQLite WAL (lokal/test) |
| Deployment | Railway (`iot_project`, deploy dengan Railway CLI `railway up`) |
| Laporan | SciPy, gnuplot (`pdfcairo`), pdfLaTeX |

---

## Hasil Utama

**Kelas 5A — model D2**

| Metrik | Nilai |
| :--- | :--- |
| Macro-F1 B8 / B9 / B10 | 0,8837 / 0,7243 / 0,7233 |
| Akurasi gabungan B8–B10 (Python / simulasi INT8) | 73,85% / 73,81% |
| Ukuran parameter model di flash | 1.820 byte |
| Waktu inferensi ESP32-S3 (median, 1.000×) | 161 µs |

<p align="center">
  <img src="docs/grafik_drift_5a.png" width="49%">
  <img src="docs/grafik_confusion_5a.png" width="40%">
</p>

**Kelas 5C — sesi integrasi 21 Desember 2026**

| Metrik | Nilai |
| :--- | :--- |
| Pesan diterima / ditolak / duplikat dibuang | 18.310 / 0 / 588 |
| Sampel inferensi (non-synthetic) | 4.210 |
| Latensi end-to-end, median (batas atas) | 1.382 ms |
| Waktu inferensi di board, median | 205 µs |
| Campaign OTA: total / berhasil / gagal / macet / rollback | 26 / 3 / 5 / 18 / 0 |
| Pemulihan setelah gangguan (median jeda) | 27 detik |

<p align="center">
  <img src="docs/grafik_latensi_e2e.png" width="49%">
  <img src="docs/grafik_penerimaan.png" width="49%">
</p>
<p align="center">
  <img src="docs/grafik_linimasa_ota.png" width="60%">
</p>

Semua grafik dibangkitkan gnuplot dari file `.dat`. Angka resmi ada di [laporan final](Laporan_Final/Laporan_Final_ETS_5A_5C.pdf).

---

## Screenshots

> Screenshot hanya bukti interface. Seluruh angka statistik di laporan berasal dari file data dan gnuplot.

**1. Dashboard D1–D3: `g02-b01` online, firmware 1.8.0 di slot B, sebaran 6 gas**

![D1-D3](5C_Dashboard_Cloud/dok/tangkapan_dasbor/12_d1_d3_online_fw180.png)

**2. D1: status LOST CONTACT (LWT) saat catu daya dicabut**

![LWT](5C_Dashboard_Cloud/dok/tangkapan_dasbor/19_d1_lost_contact.png)

**3. D4: progres campaign OTA, deteksi STALLED, dan firmware registry**

![OTA](5C_Dashboard_Cloud/dok/tangkapan_dasbor/15_d3_d4_ota_stalled_registry.png)

**4. D4: campaign FAILED, CONFIRMED, dan STALLED**

![FAILED](5C_Dashboard_Cloud/dok/tangkapan_dasbor/26_d4_failed_confirmed_stalled.png)

**5. Serial ESP32: OTA 1.8.0 → SELF_TEST → CONFIRMED di slot B**

![Serial OTA](5C_Dashboard_Cloud/dok/tangkapan_dasbor/13_serial_self_test_confirmed.png)

**6. Tab M7: laporan PDF otomatis periode 21 Desember**

![M7](5C_Dashboard_Cloud/dok/tangkapan_dasbor/20_m7_laporan_21des.png)

**7. Supabase: tabel `telemetri`**

![Supabase](5C_Dashboard_Cloud/dok/tangkapan_dasbor/21_supabase_telemetri.png)

**8. 5A: inferensi firmware Rust di ESP32-S3 (M4)**

![M4](5A_ESP32_Edge/laporan_5a/M4.jpeg)

---

## Struktur Repository

```text
group-a2-c12-iot/
├── README.md
├── docs/                         # gambar arsitektur dan grafik untuk README
│
├── 5A_ESP32_Edge/                # KELAS 5A — model D2 dan perangkat ESP32
│   ├── Laporan_5A_Kelompok2.pdf  # laporan Kelas 5A
│   ├── data/                     # dataset D2 (B1–B10), checksums, data card
│   ├── src/                      # muat.py, latih.py, ekspor_rust.py, konfigurasi.yaml
│   ├── hasil/                    # metrik, manifes uji, confusion matrix, vektor acuan
│   ├── firmware/                 # firmware benchmark M4 (Rust no_std, ESP32-S3)
│   ├── firmware_esp32/           # firmware utama Rust std / ESP-IDF, MQTT TLS, OTA A/B
│   └── laporan_5a/               # bukti, validasi, laporan asli Kelas 5A
│
├── 5C_Dashboard_Cloud/           # KELAS 5C — platform cloud (PJBL)
│   ├── Laporan_5C_Kelompok12.pdf # laporan Kelas 5C
│   ├── platform/                 # ingestion, ota_server, dasbor, basisdata, broker, skema
│   ├── laporan_otomatis/         # pipeline M7 (query SQL, gnuplot, template)
│   ├── kontrak/                  # kontrak MQTT dan OTA v1.0
│   ├── hasil/                    # output resmi M7 periode 21 Des
│   ├── dok/                      # laporan 5C, data Supabase, screenshot
│   ├── tests/                    # pytest T-ING … T-SEC
│   └── Dockerfile, railway.toml, requirements.txt
│
└── Laporan_Final/                # laporan ETS gabungan (Laporan_Final_ETS_5A_5C.pdf, main.tex)
```

---

## Cara Menjalankan

**Training dan ekspor model (5A)**
```bash
cd 5A_ESP32_Edge
pip install numpy scikit-learn pyyaml
python src/latih.py            # training B1–B7, evaluasi B8–B10 → hasil/
python src/ekspor_rust.py      # bobot INT8 → firmware/src/model.rs
```

**Firmware ESP32 (5A, Rust std / ESP-IDF)**
```bash
cd 5A_ESP32_Edge/firmware_esp32
cp cfg.toml.example cfg.toml   # isi SSID, password, dan akun MQTT (jangan di-commit)
cargo build --release
espflash flash --monitor --partition-table partitions.csv target/xtensa-esp32-espidf/release/iot5-5a-esp32
```

**Platform (5C)**
```bash
cd 5C_Dashboard_Cloud
pip install -r requirements.txt
cp .env.contoh .env            # isi kredensial EMQX dan DATABASE_URL (jangan di-commit)
python -m pytest -v tests/test_wajib_5c.py
bash laporan_otomatis/jalankan.sh 2026-12-21T00:00:00+07:00 2026-12-21T23:59:00+07:00

# deploy ke Railway
railway login && railway link && railway up
```

**Kompilasi laporan final**
```bash
cd Laporan_Final
pdflatex -no-shell-escape main && bibtex main && pdflatex -no-shell-escape main && pdflatex -no-shell-escape main
```

---

## Kontrak MQTT dan OTA v1.0

Pola topik: `iot5/{tenant}/{device_id}/{kategori}/{subtopik}` dengan `tenant = g02-g12` dan `device_id = g02-b01`.

| Arah | Topik | QoS | Isi |
| :--- | :--- | :---: | :--- |
| 5A → 5C | `telemetry/inference` | 1 | Label, confidence, waktu inferensi |
| 5A → 5C | `telemetry/raw` | 0 | Data sensor mentah |
| 5A → 5C | `telemetry/health` | 1 | Heap, RSSI, uptime, `fw_version`, slot aktif |
| 5A → 5C | `event/alarm` | 1 | Alarm |
| 5A → 5C | `state/online` | 1 (retained, LWT) | Online / shutdown / will |
| 5A → 5C | `ota/status`, `ota/ack` | 1 | 10 state OTA dan ack per chunk |
| 5C → 5A | `ota/offer`, `ota/chunk` | 1 | Manifest dan chunk firmware (Base64 + SHA-256) |

Dokumen lengkap: [`kontrak/`](5C_Dashboard_Cloud/kontrak/) dan Bab 3 laporan final.

---

## Status Pengujian dan Butir Terbuka

| Uji integrasi | Status |
| :--- | :---: |
| I1 Kontrak dan ACL | LULUS |
| I2 Telemetri ≥ 30 menit | LULUS |
| I3 OTA sampai CONFIRMED (1.1.3, 1.5.0, 1.8.0) | LULUS |
| I4 OTA gagal sampai ROLLED_BACK | SEBAGIAN (FAILED tercatat, rollback belum terjadi) |
| I5 Laporan PDF otomatis dari data nyata | SEBAGIAN |
| I6 Ketahanan (Wi-Fi, broker, catu daya diputus) | LULUS |

Butir terbuka: uji rollback T-OTA-04/05, penutupan otomatis campaign macet, perbaikan definisi latensi di `validator.py`, dan perangkat kedua untuk perbandingan antarperangkat.

---

## Kebijakan Kredensial

Repository ini **tidak** menyimpan password Wi-Fi, password MQTT, `DATABASE_URL`, token, atau private key. Kredensial disimpan di `.env` / `cfg.toml` lokal (diabaikan `.gitignore`) dan di service variable Railway. Yang di-commit hanya template `.env.contoh` dan `cfg.toml.example`.

---

## Dokumentasi ETS

<p align="center">
  <img src="Laporan_Final/dokumentasi/presentasi_ets.jpg" width="70%">
</p>

<div align="center">

**Live Dashboard:** [IoT Monitoring & OTA Platform — Class 5C](https://iotproject-production-512c39c2.up.railway.app/)

Kelas 5A Kelompok 2 &amp; Kelas 5C Kelompok 12 — Teknologi IoT, Semester 5, 2026

</div>
