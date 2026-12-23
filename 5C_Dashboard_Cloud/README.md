<div align="center">

# Kelas 5C — Platform Cloud MQTT, OTA &amp; Automated Reporting

### Dashboard, Ingestion, Server OTA, dan Laporan PDF Otomatis untuk Perangkat ESP32 Kelas 5A

![python](https://img.shields.io/badge/python-3.12-blue)
![fastapi](https://img.shields.io/badge/fastapi-0.115%2B-teal)
![mqtt](https://img.shields.io/badge/mqtt-EMQX%20TLS%208883-purple)
![supabase](https://img.shields.io/badge/supabase-postgresql-3ECF8E)
![sqlite](https://img.shields.io/badge/sqlite-WAL%20mode-003B57)
![docker](https://img.shields.io/badge/docker-ready-2496ED)
![railway](https://img.shields.io/badge/railway-deployed-black)
![report](https://img.shields.io/badge/report-gnuplot%20%2B%20pdflatex-0B7285)

**Kelas 5C Kelompok 12 — Teknologi IoT, Semester 5, 2026**

| Nama | NRP | Peran |
| :--- | :---: | :--- |
| Evan Javier Firdausi Malik | `2042241010` | Arsitektur MQTT, ACL EMQX Cloud, ingestion V1–V8, deployment Railway |
| Mahendra Dwi Fahreza | `2042241023` | Database Supabase/SQLite, server OTA dan registry, dashboard D1–D7, pipeline laporan M7 |

[**Laporan 5C (PDF)**](Laporan_5C_Kelompok12.pdf) &nbsp;·&nbsp;
[**README utama**](../README.md) &nbsp;·&nbsp;
[**Perangkat 5A**](../5A_ESP32_Edge/README.md) &nbsp;·&nbsp;
[**Laporan Final (PDF)**](../Laporan_Final/Laporan_Final_ETS_5A_5C.pdf) &nbsp;·&nbsp;
[**Live Dashboard**](https://iotproject-production-512c39c2.up.railway.app/)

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
- [Konfigurasi](#konfigurasi)
- [API Endpoints](#api-endpoints)
- [Cara Menjalankan](#cara-menjalankan)
- [Status Pengujian dan Butir Terbuka](#status-pengujian-dan-butir-terbuka)
- [Kebijakan Kredensial](#kebijakan-kredensial)

---

## Overview

Bagian **cloud** dari sistem P2. Seluruh platform berjalan di layanan cloud tanpa server lokal:

- **EMQX Cloud**: broker MQTT TLS 8883 dengan ACL per klien.
- **Railway** (`iot_project`): satu container Docker yang menjalankan ingestion, dashboard, server OTA, dan pipeline laporan M7. Deploy dilakukan dengan Railway CLI (`railway up`).
- **Supabase PostgreSQL**: database produksi dengan 10 tabel.

Platform menerima telemetri dari ESP32 `g02-b01` milik [Kelas 5A](../5A_ESP32_Edge/README.md) sesuai Kontrak MQTT dan OTA v1.0 (`kontrak/`).

Live: **[IoT Monitoring & OTA Platform — Class 5C](https://iotproject-production-512c39c2.up.railway.app/)**

---

## Arsitektur

![Arsitektur Kelas 5C](../docs/arsitektur_5c.png)

Posisi 5C di sistem keseluruhan:

![Arsitektur keseluruhan](../docs/arsitektur_keseluruhan_v2.png)

---

## Fitur Utama

| Komponen | Fitur |
| :--- | :--- |
| Ingestion | Subscribe 7 subtopik `iot5/+/+/{kategori}/{subtopik}`, validasi 8 tahap V1–V8 terhadap JSON Schema, dead-letter `surat_mati` (payload utuh + alasan), deduplikasi QoS 1 `UNIQUE(device_id, msg_id)`, 3 counter (diterima, ditolak, duplikat) |
| Dashboard | D1 status 3 state (online / shutdown / LWT), D2 versi firmware dan slot aktif, D3 sebaran 6 gas, D4 progres OTA + deteksi `STALLED`, D5 KPI + dead-letter log, D6 alarm, D7 historical explorer + ekspor CSV |
| Server OTA | Firmware registry (SHA-256), manifest sesuai kontrak, chunk 2048 B Base64 + SHA-256, stop-and-wait dengan `ota/ack`, state machine 10 state, anti-downgrade |
| Laporan M7 | Satu perintah: SQL → `stat.json` → gnuplot → `nilai.tex` → `pdflatex -no-shell-escape`, halaman metadata, SHA-256 artefak, pencegahan injeksi LaTeX |
| Database | Dual backend: Supabase PostgreSQL (produksi) dan SQLite WAL (lokal/test), skema 10 tabel identik |

---

## Technology Stack

| Lapisan | Teknologi |
| :--- | :--- |
| Broker | EMQX Cloud Serverless (TLS 8883), Mosquitto (lokal 1883) |
| Backend | FastAPI + Uvicorn, `paho-mqtt`, `jsonschema`, `psycopg3` |
| Frontend | HTML5 / CSS3 / JavaScript, refresh tiap 3 detik |
| Database | Supabase PostgreSQL, SQLite WAL |
| Statistik dan laporan | NumPy, SciPy, gnuplot 6 (`pdfcairo`), pdfLaTeX |
| Deployment | Docker, Railway (`railway.toml`, healthcheck `/healthz`) |
| Testing | `pytest` (`tests/test_wajib_5c.py`) |

---

## Hasil Utama

Sesi integrasi **21 Desember 2026**, perangkat `g02-b01`:

| Metrik | Nilai |
| :--- | :--- |
| Pesan masuk / diterima / ditolak / duplikat | 18.898 / 18.310 / 0 / 588 |
| Sampel inferensi (non-synthetic) | 4.210 |
| Latensi end-to-end, median / p95 (batas atas) | 1.382 / 2.630 ms |
| Waktu inferensi di board, median | 205 µs |
| Waktu online terhadap 24 jam | 12,25% |
| Campaign OTA: total / berhasil / gagal / macet / rollback | 26 / 3 / 5 / 18 / 0 |
| Pemulihan setelah gangguan (median jeda) | 27 detik |

<p align="center">
  <img src="../docs/grafik_penerimaan.png" width="49%">
  <img src="../docs/grafik_latensi_e2e.png" width="49%">
</p>
<p align="center">
  <img src="../docs/grafik_linimasa_ota.png" width="60%">
</p>

Laporan otomatis periode ini: [`hasil/laporan_20261224.pdf`](hasil/laporan_20261224.pdf). Laporan 5C lengkap: [`Laporan_5C_Kelompok12.pdf`](Laporan_5C_Kelompok12.pdf).

---

## Screenshots

> Screenshot hanya bukti interface. Angka statistik di laporan dibangkitkan dari file data dan gnuplot.

**1. D1–D3: `g02-b01` online, firmware 1.8.0 di slot B, sebaran 6 gas**

![D1-D3](dok/tangkapan_dasbor/12_d1_d3_online_fw180.png)

**2. D5 + D1/D2: firmware 1.5.0 di slot A sebelum OTA 1.8.0**

![D5](dok/tangkapan_dasbor/16_d5_kpi_d1_fw150.png)

**3. D1: LOST CONTACT (LWT) saat catu daya dicabut**

![LWT](dok/tangkapan_dasbor/19_d1_lost_contact.png)

**4. D3/D4: progres campaign, deteksi STALLED, dan firmware registry**

![OTA](dok/tangkapan_dasbor/15_d3_d4_ota_stalled_registry.png)

**5. D4: campaign FAILED, CONFIRMED, dan STALLED**

![FAILED](dok/tangkapan_dasbor/26_d4_failed_confirmed_stalled.png)

**6. D6 dan D5 dead-letter log**

![Dead letter](dok/tangkapan_dasbor/25_d6_alarm_d5_dead_letter.png)

**7. Tab M7: laporan PDF otomatis**

![M7](dok/tangkapan_dasbor/20_m7_laporan_21des.png)

**8. Supabase: tabel `telemetri` dan `surat_mati`**

![Supabase telemetri](dok/tangkapan_dasbor/21_supabase_telemetri.png)
![Supabase surat_mati](dok/tangkapan_dasbor/22_supabase_surat_mati.png)

**9. Railway: service `iot_project` online dan service variable**

![Railway](dok/tangkapan_dasbor/11_railway_variables.jpg)

---

## Struktur Folder

```text
5C_Dashboard_Cloud/
├── Laporan_5C_Kelompok12.pdf  # laporan Kelas 5C
├── platform/
│   ├── ingestion/         # ingestor.py, validator.py (V1–V8)
│   ├── ota_server/        # registri.py, manifes.py, chunker.py, monitor.py
│   ├── dasbor/            # app.py (FastAPI) + static/ (D1–D7, M7)
│   ├── basisdata/         # skema.sql (SQLite), skema_postgres.sql
│   ├── broker/            # konfigurasi Mosquitto lokal dan contoh ACL
│   └── skema/             # muatan_v1.0.json
├── laporan_otomatis/      # pipeline M7: query/*.sql, tools/, gnuplot/, templat/, jalankan.sh
├── kontrak/               # kontrak_mqtt_v1.0.md, kontrak_ota_v1.0.md, berita acara
├── hasil/                 # output resmi M7 periode 21 Des (stat.json, dat/, gbr/, PDF)
├── dok/                   # laporan 5C (laporan.tex/pdf), data_supabase/*.csv, screenshot, log serial
├── tests/                 # test_wajib_5c.py (T-ING … T-SEC)
├── alat_bantu/            # jalankan_platform.py, simulator_5a.py
└── Dockerfile, railway.toml, requirements.txt, .env.contoh
```

---

## Konfigurasi

Salin `.env.contoh` menjadi `.env` untuk lokal, atau isi sebagai service variable di Railway.

| Variable | Fungsi | Contoh |
| :--- | :--- | :--- |
| `MQTT_HOST` / `MQTT_PORT` | Broker MQTT | `c4af829a.ala.asia-southeast1.emqxsl.com` / `8883` |
| `MQTT_USE_TLS` | Aktifkan TLS | `true` |
| `MQTT_USERNAME` / `MQTT_PASSWORD` | Akun platform di EMQX | `platform_5c` / `<PASSWORD>` |
| `DATABASE_URL` | Supabase Session Pooler (kosong = SQLite) | `postgresql://postgres.<ref>:<PASSWORD>@aws-0-eu-central-1.pooler.supabase.com:5432/postgres?sslmode=require` |
| `RUN_INGESTOR_IN_WEB` | Ingestion berjalan di dalam FastAPI | `true` |
| `MAX_PAYLOAD_BYTES` | Batas payload (V6) | `4096` |
| `OTA_STALL_THRESHOLD_S` | Batas deteksi `STALLED` | `60` |
| `RATE_LIMIT_CHUNK_MS` | Jeda antar-chunk OTA | `50` |

---

## API Endpoints

| Method dan path | Fungsi |
| :--- | :--- |
| `GET /` | Dashboard web (Live Monitor, Historical Data, PDF Report) |
| `GET /healthz` | Health check (`status`, `db_ready`, `mqtt_started`) |
| `GET /api/perangkat` | Status 3 state, `fw_version`, `slot_aktif`, `mode` (D1, D2) |
| `GET /api/telemetri/inferensi` | Sebaran 6 gas dan inferensi terbaru (D3) |
| `GET /api/ota/ringkasan` | Campaign aktif, deteksi stall, riwayat gagal (D4) |
| `GET /api/kesehatan/penerimaan` | Counter penerimaan dan dead-letter log (D5) |
| `GET /api/alarm`, `POST /api/alarm/{id}/akui` | Alarm dan acknowledgement (D6) |
| `GET /api/firmware`, `POST /api/firmware/upload` | Firmware registry |
| `POST /api/ota/kampanye` | Membuat dan mengirim campaign OTA |
| `GET /api/historis`, `GET /api/historis/ekspor` | Historical explorer dan ekspor CSV (D7) |
| `POST /api/laporan/buat`, `GET /api/laporan/status` | Menjalankan pipeline M7 dan melihat hasilnya |
| `GET /api/laporan/unduh/{pdf\|stat\|zip}` | Download PDF, `stat.json`, atau bundle zip |

---

## Cara Menjalankan

**1. Setup**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.contoh .env        # isi kredensial (jangan di-commit)
```

**2. Jalankan platform**
```powershell
# mode lokal lengkap (broker :1883 + ingestor + dashboard :8000)
python -m alat_bantu.jalankan_platform

# mode online (EMQX Cloud + Supabase dari .env)
python -m uvicorn platform.dasbor.app:app --host 0.0.0.0 --port 8000
```

**3. Simulator perangkat 5A (untuk uji tanpa ESP32)**
```powershell
python -m alat_bantu.simulator_5a --device-id esp32-node-01 --tenant kelas5
```

**4. Laporan PDF otomatis M7 (satu perintah)**
```bash
bash laporan_otomatis/jalankan.sh 2026-12-21T00:00:00+07:00 2026-12-21T23:59:00+07:00
```

**5. Uji otomatis**
```powershell
python -m pytest -v tests/test_wajib_5c.py
```

**6. Deploy ke Railway**
```bash
railway login
railway link        # worthy-radiance / production / iot_project
railway up          # upload folder, build Dockerfile, deploy
```

---

## Status Pengujian dan Butir Terbuka

| Uji | Status |
| :--- | :---: |
| Suite `pytest` T-ING, T-DB, T-DSH, T-OTS, T-STA, T-REP, T-SEC | LULUS |
| I1 kontrak dan ACL, I2 telemetri ≥ 30 menit, I3 OTA CONFIRMED, I6 ketahanan | LULUS |
| I4 OTA gagal sampai ROLLED_BACK | SEBAGIAN |
| I5 laporan PDF dari data nyata | SEBAGIAN |

Butir terbuka:
- Kolom `latensi_ms` di `validator.py` masih berisi waktu inferensi; latensi end-to-end dihitung ulang di laporan.
- Awal episode offline masih memakai `ts` dari LWT.
- Campaign macet belum otomatis ditutup menjadi `FAILED`.
- Registry belum menolak `fw_version_code` yang tidak naik.
- Perbandingan antarperangkat (kelompok statistik 6) butuh perangkat kedua.

---

## Kebijakan Kredensial

Folder ini tidak menyimpan password MQTT, `DATABASE_URL`, token, atau private key. Kredensial ada di `.env` lokal (diabaikan `.gitignore`) dan service variable Railway. Yang di-commit hanya `.env.contoh` dan `konfigurasi.contoh.yaml`, keduanya berisi placeholder. Uji `test_sec04_no_credentials_in_repo` memeriksa hal ini.

<div align="center">

**Live:** [IoT Monitoring & OTA Platform — Class 5C](https://iotproject-production-512c39c2.up.railway.app/)

Kelas 5C Kelompok 12 — Teknologi IoT, Departemen Teknik Instrumentasi, ITS

</div>
