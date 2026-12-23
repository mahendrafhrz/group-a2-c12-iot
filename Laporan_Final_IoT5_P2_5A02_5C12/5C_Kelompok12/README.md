# IoT Monitoring, OTA & Automated Reporting Platform (Class 5C)

<div align="center">

## Integrated P2 6-Gas Classification Platform (5A Edge &harr; 5C Cloud)

![Python](https://img.shields.io/badge/python-3.11+-blue.svg)
![FastAPI](https://img.shields.io/badge/fastapi-0.115+-009688.svg)
![PostgreSQL](https://img.shields.io/badge/supabase-postgresql-3ECF8E.svg)
![SQLite](https://img.shields.io/badge/sqlite-WAL_mode-003B57.svg)
![MQTT](https://img.shields.io/badge/mqtt-EMQX_TLS_8883-660099.svg)
![Docker](https://img.shields.io/badge/docker-ready-2496ED.svg)
![Railway](https://img.shields.io/badge/railway-deployed-0B0D0E.svg)
![LaTeX](https://img.shields.io/badge/report-gnuplot_%2B_pdflatex-008080.svg)

**Group 12 — Class 5C (Teknologi IoT, Semester 5, 2026/2027)**

Evan Javier Firdausi Malik — `2042241010`  
Mahendra Dwi Fahreza — `2042241023`

</div>

---

## 📦 Arsip Akhir M8 (`IoT5_5C_12_M8`)

Platform cloud: [IoT Monitoring & OTA Platform — Class 5C](https://iotproject-production-512c39c2.up.railway.app/) (Railway).

Laporan akhir: **`dok/laporan.pdf`** (sumber `dok/laporan.tex`). Periode data: **21 Desember 2026, 00:00–23:59 WIB**, perangkat 5A `g02-b01` (tenant `g02-g12`).

### 1. Anggota dan Pembagian Kerja
| Nama | NRP | Pekerjaan |
|---|---|---|
| Evan Javier Firdausi Malik | 2042241010 | Arsitektur MQTT, ACL EMQX Cloud, ingestion V1–V8, deployment Railway melalui Railway CLI |
| Mahendra Dwi Fahreza | 2042241023 | Basis data Supabase/SQLite, server OTA + registri, dashboard D1–D7, rantai laporan M7, laporan akhir |

### 2. Perintah Tunggal
```bash
# Laporan otomatis M7 (statistik resmi -> hasil/)
bash laporan_otomatis/jalankan.sh 2026-12-21T00:00:00+07:00 2026-12-21T23:59:00+07:00

# Analisis laporan akhir (hasil/stat.json + dok/data_supabase/*.csv -> dok/dat/*.dat, dok/nilai_akhir.tex)
python dok/alat/analisis_akhir.py

# Grafik laporan akhir (dok/dat/*.dat -> dok/gbr/*.pdf)
cd dok && for f in gnuplot/0*.gp; do gnuplot "$f"; done

# Kompilasi laporan akhir
cd dok && pdflatex -no-shell-escape laporan && bibtex laporan && pdflatex -no-shell-escape laporan && pdflatex -no-shell-escape laporan

# Deploy ke Railway (dari folder proyek; kredensial diisi di tab Variables Railway)
railway login && railway link && railway up

# Uji otomatis
python -m pytest -v tests/test_wajib_5c.py
```

### 3. Versi
| Komponen | Versi |
|---|---|
| Python | 3.13 (pandas 3.0.5, numpy 2.5.3 untuk `analisis_akhir.py`; lihat `requirements.txt` untuk platform) |
| gnuplot | 6.0 patchlevel 0 (terminal `pdfcairo`) |
| TeX | pdfTeX 3.141592653-2.6-1.40.25 (TeX Live 2023) |
| Basis data | Supabase PostgreSQL (produksi), SQLite WAL (lokal) |
| Broker | EMQX Cloud Serverless, MQTT TLS 8883 |
| Kontrak | MQTT v1.0, OTA v1.0 (`kontrak/`) |
| Firmware 5A | Rust `std` esp-idf-svc, ESP-IDF v5.3.2, ESP32 4 MB (1.0.0 s.d. 1.8.0; biner tidak disertakan) |

### 4. Peta Berkas ke Gambar dan Tabel Laporan
| Gambar/Tabel | Data | Skrip |
|---|---|---|
| Tabel 1 (Ringkasan), seluruh angka teks | `hasil/stat.json`, `dok/data_supabase/*.csv` | `dok/alat/analisis_akhir.py` → `dok/nilai_akhir.tex` |
| Gambar 3 Penerimaan per jam | `dok/dat/01_penerimaan_per_jam.dat` | `dok/gnuplot/01_penerimaan_per_jam.gp` |
| Gambar 4 Interval daring dan boot | `dok/dat/02_interval_daring.dat`, `09_boot.dat` | `dok/gnuplot/02_ketersediaan.gp` |
| Gambar 5 Sebaran label | `dok/dat/03_sebaran_label.dat` | `dok/gnuplot/03_sebaran_label.gp` |
| Gambar 6 CDF latensi ujung ke ujung | `dok/dat/04_cdf_latensi_e2e.dat` | `dok/gnuplot/04_cdf_latensi_e2e.gp` |
| Gambar 7 CDF waktu inferensi | `dok/dat/05_cdf_waktu_inferensi.dat` | `dok/gnuplot/05_cdf_waktu_inferensi.gp` |
| Gambar 8 Linimasa OTA | `dok/dat/06_linimasa_ota.dat`, `06_label_kampanye.dat` | `dok/gnuplot/06_linimasa_ota.gp` |
| Gambar 9 Lama keadaan OTA | `dok/dat/07_durasi_ota.dat` | `dok/gnuplot/07_durasi_ota.gp` |
| Tabel 6 Latensi per versi | `dok/dat/08_latensi_per_versi.dat` | `dok/alat/analisis_akhir.py` |
| Tabel registri firmware | `hasil/registri_firmware.csv` | — |
| Lampiran D (bukti antarmuka, dijelaskan di bagian isi) | `dok/tangkapan_dasbor/*` | — |
| Lampiran E (log serial) | `dok/log/serial_ota_1_8_0_g02-b01.txt` | — |

### 5. Butir yang Belum Selesai
- Rollback OTA (`ROLLED_BACK`) belum pernah terjadi: T-OTA-04/05 dan I4 belum lulus.
- 18 kampanye macet tetap `AKTIF`; belum ada penutupan otomatis menjadi `FAILED`.
- Rantai M7: `latensi_ms` berisi waktu inferensi (bukan latensi ujung ke ujung), awal episode luring memakai `ts` LWT (waktu sambung), rata-rata daring mencampur perangkat uji lama. Sudah dikoreksi di laporan, belum di kode.
- I6 baru mencakup cabut-pasang catu daya; skenario jaringan diputus dan broker dimatikan belum dijalankan.
- Hanya satu perangkat, sehingga kelompok statistik 6 tidak dapat diuji.
- Self-test firmware 5A hanya memeriksa sambungan, belum vektor acuan dan sensor.
- Registri belum menolak `fw_version_code` yang tidak naik.

### 6. Pernyataan Bebas Kredensial
Arsip ini tidak memuat kata sandi, token, connection string, atau kunci privat. `.env` dan `firmware_5a_rust/cfg.toml` tidak pernah di-commit dan tidak disertakan; yang disertakan hanya `.env.contoh` dan `cfg.toml.example` berisi placeholder. Tangkapan layar Railway dan Supabase tidak menampilkan nilai rahasia. Folder `data/` (basis data SQLite uji) dan biner firmware tidak disertakan.

---

## 📋 Table of Contents

- [Overview](#-overview)
- [System Architecture](#-system-architecture)
- [Key Features](#-key-features)
- [Technology Stack](#-technology-stack)
- [Screenshots](#-screenshots)
- [Configuration & Contracts](#-configuration--contracts)
- [API Endpoints](#-api-endpoints)
- [Build, Run & Report Commands](#-build-run--report-commands)
- [Version Matrix & Number Map (M7)](#-version-matrix--number-map-m7)
- [Pending 5A Integration & Verification](#-pending-5a-integration--verification)
- [Zero-Credential Policy](#-zero-credential-policy)
- [Contributors & Links](#-contributors--links)

---

## 🎯 Overview

**IoT Monitoring & OTA Platform (Class 5C)** is the cloud/platform subsystem of an integrated IoT architecture paired with **Class 5A (Edge / ESP32 Devices)**. It handles schema-validated MQTT ingestion (`V1–V8`), database-level QoS 1 deduplication, real-time monitoring of **P2 6-Gas classifications** (`1: Ethanol`, `2: Ethylene`, `3: Ammonia`, `4: Acetaldehyde`, `5: Acetone`, `6: Toluene`), 10-state Over-The-Air (OTA) firmware distribution, historical data exploration (`D7`), and deterministic single-command **PDF statistical reporting** (`M7`).

**Platform Objectives:**
- Reliable, schema-validated telemetry ingestion with dead-letter isolation (`V1–V8`) and `UNIQUE(device_id, msg_id)` deduplication
- Dual-backend persistence supporting **Supabase PostgreSQL** (online cloud) and **SQLite WAL** (local & automated testing)
- Minimalist English web dashboard (`D1–D7` + `M7`) accessible from any device via **Railway**
- Safe, rate-limited 10-state OTA firmware server (`IDLE` &rarr; `CONFIRMED` / `FAILED` / `ROLLED_BACK`)
- Deterministic 6-group statistical pipeline (`gnuplot` + `pdflatex -no-shell-escape`) excluding `synthetic=true`

---

## 🏗️ System Architecture

```text
┌──────────────────────────────────────────────────────────────────────┐
│                      Class 5A — Edge Devices (ESP32)                 │
│     esp32-node-01      │      esp32-node-02      │    esp32-node-N   │
│  • P2 6-Gas Inference  │  • Dual-Slot OTA (A/B)  │  • LWT Will Hook  │
└────────────┬───────────┴────────────┬────────────┴──────────┬────────┘
             │ MQTT QoS 1 over TLS :8883 (ACL enforced)       │
             └────────────────────────┼───────────────────────┘
                                      ▼
             ┌────────────────────────────────────────────────┐
             │          EMQX Cloud Serverless Broker          │
             │   c4af829a.ala.asia-southeast1.emqxsl.com:8883 │
             └──────────────┬──────────────────▲──────────────┘
                            │ Sub: iot5/+/+/.. │ Pub: ota/offer, ota/chunk
                            ▼                  │
┌──────────────────────────────────────────────────────────────────────┐
│                Class 5C Cloud Backend (Railway / Docker)             │
│  ┌──────────────────────┐   ┌─────────────────────────────────────┐  │
│  │  MQTT Ingestor       │   │  OTA Server                         │  │
│  │  • JSON Schema V1–V8 │   │  • Binary Registry + SHA-256        │  │
│  │  • Dead-Letter Log   │   │  • Manifest & 512B Base64 Chunker   │  │
│  │  • 6-Gas Normalizer  │   │  • 10-State & Stall Detector        │  │
│  └──────────┬───────────┘   └──────────────────┬──────────────────┘  │
│             └────────────────┬─────────────────┘                     │
│                              ▼                                       │
│  ┌────────────────────────────────────────────────────────────────┐  │
│  │     FastAPI Web Server + Automated Report Engine (:8080)       │  │
│  │  • Live Monitor (D1–D6)  • Historical Explorer (D7)            │  │
│  │  • PDF Report Tab (M7): SQL → SciPy → gnuplot → pdflatex       │  │
│  └───────────────────────────┬────────────────────────────────────┘  │
└──────────────────────────────┼───────────────────────────────────────┘
                               │ PostgreSQL SSL (psycopg3) / SQLite WAL
                               ▼
             ┌────────────────────────────────────────────────┐
             │         Supabase PostgreSQL Database           │
             │  telemetri │ kejadian │ perangkat │ surat_mati │
             │  episode_luring │ penghitung_penerimaan │ ota_*│
             └────────────────────────────────────────────────┘
```

**Data & OTA Flow:**
1. **5A &rarr; EMQX:** Devices connect over TLS (`8883`) with a registered `state/online` LWT (`alasan: "will"`) and publish telemetry, alarms, and OTA acknowledgments.
2. **EMQX &rarr; 5C Ingestor:** `MQTTIngestor` validates payloads against [muatan_v1.0.json](platform/skema/muatan_v1.0.json) (`V1–V8`), drops duplicates via `UNIQUE(device_id, msg_id)`, and writes to **Supabase PostgreSQL**.
3. **5C Dashboard &harr; User:** Accessible across phones and laptops for live monitoring (`D1–D6`), historical querying/CSV export (`D7`), OTA rollout, and one-click PDF reporting (`M7`).
4. **5C OTA &rarr; 5A:** Uploaded `.bin` firmware is hashed (`SHA-256`), sliced into Base64 chunks with per-chunk `chunk_sha256`, and rate-limited over `ota/offer` & `ota/chunk`.

---

## ✨ Key Features

- **📡 Schema-Enforced Ingestion (`V1–V8`):** Rejects invalid JSON (`V1`), unknown schema versions (`V2`), missing fields (`V3`), wrong types (`V4`), topic/payload ID mismatch (`V5`), oversized payloads `>4096B` (`V6`) into `surat_mati`; deduplicates `(device_id, msg_id)` in DB (`V7`); flags out-of-range metrics (`V8`); falls back to server timestamp when `ts_sync=false`.
- **📊 Live Monitoring Dashboard (`D1–D6`):**
  - `D1` Three-state connectivity (`ONLINE`, `OFFLINE (Shutdown)`, `LOST CONTACT (LWT)`) with UTC timestamp
  - `D2` Active firmware version (`fw_version`), active partition slot (`Slot A` / `Slot B`), and `mode` (`live` / `replay`) sourced strictly from telemetry
  - `D3` Interactive SVG bar chart of **P2 6-Gas classifications** (`1: Ethanol`, `2: Ethylene`, `3: Ammonia`, `4: Acetaldehyde`, `5: Acetone`, `6: Toluene`) with device & time-range filters
  - `D4` 10-state OTA campaign progress, stall detection, failed/rollback history, and upload/launch forms
  - `D5` Ingestion KPI counters (`accepted`, `rejected`, `duplicate`) and dead-letter inspector
  - `D6` Active alarm list with severity badges and acknowledgment workflow
- **🗂️ Historical Data Explorer (`D7`):** Dedicated top navigation tab to filter archived `telemetri`, `kejadian`, and `surat_mati` records by device, subtopic/reason, mode, UTC date range, pagination, and one-click **CSV export**.
- **📄 Automated PDF Report (`M7`):** Single-command CLI (`jalankan.sh` / `jalankan_rantai.py`) and built-in **PDF Report** dashboard tab executing SQL aggregation (`synthetic=0`) &rarr; 6-group statistics (including CDF latency and Mann-Whitney U + Shapiro-Wilk + Levene + Cliff's &delta; + 95% CI) &rarr; `gnuplot` (`pdfcairo`) &rarr; sanitized `nilai.tex` &rarr; `pdflatex -no-shell-escape`, with `.zip` bundle download.

---

## 🛠️ Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend & Ingestion** | Python 3.11+, FastAPI, Uvicorn, `paho-mqtt` 2.x (TLS + `certifi`), `jsonschema` |
| **Statistics & Reporting** | NumPy, SciPy, `gnuplot` (`pdfcairo`), `pdflatex` (`-no-shell-escape`) |
| **Databases** | Supabase PostgreSQL (`psycopg[binary]` 3.x) & SQLite 3 (WAL mode) |
| **Frontend UI** | Vanilla HTML5, CSS3 (minimalist dark UI), ES6+ JavaScript, inline SVG bar charts |
| **Broker & Cloud** | EMQX Cloud Serverless (TLS `8883`), Railway (Docker container), GitHub |

---

## 📸 Screenshots

> **Note:** Dashboard screenshots below are interface evidence (`dok/tangkapan_dasbor/`). All statistical figures in the final PDF report are generated strictly by `gnuplot`.

### 1. Live Monitor Overview (`D1`, `D2`, `D3`, `D5`)
![Live Monitor Overview](dok/tangkapan_dasbor/12_d1_d3_online_fw180.png)
*KPI summary cards, three-state device status with Slot A/B & firmware version, and P2 6-Gas distribution*

### 2. P2 6-Gas Bar Chart & Inference Stream (`D3`)
![D3 6-Gas Bar Chart](dok/tangkapan_dasbor/16_d5_kpi_d1_fw150.png)
*Bar chart of Ethanol, Ethylene, Ammonia, Acetaldehyde, Acetone, and Toluene with recent inference table*

### 3. OTA Server, Alarms & Dead-Letter Log (`D4`, `D5`, `D6`)
![OTA Alarms Dead-Letter](dok/tangkapan_dasbor/17_d4_confirmed_113_gagal.png)
*10-state OTA progress, firmware upload & deployment forms, alarm history, and dead-letter log*

### 4. Historical Data Explorer (`D7`)
![Historical Data Explorer](dok/tangkapan_dasbor/04_d7_historical_explorer.jpg)
![Historical Records Table](dok/tangkapan_dasbor/05_d7_historical_table.jpg)
*Filterable archive across Telemetry, Events, and Dead-Letter tables with summary KPIs, pagination, and CSV export*

### 5. Automated PDF Report Generator (`M7`)
![PDF Report Generator](dok/tangkapan_dasbor/20_m7_laporan_21des.png)
*One-click PDF, `stat.json`, and full `.zip` artifact bundle generation directly from the dashboard*

### 6. Supabase PostgreSQL Database
![Supabase Database](dok/tangkapan_dasbor/21_supabase_telemetri.png)
*Cloud PostgreSQL schema (`telemetri`, `kejadian`, `perangkat`, `surat_mati`, `ota_*`, etc.) populated via EMQX ingestion*

---

## ⚙️ Configuration & Contracts

### Environment Variables
Copy `.env.contoh` to `.env` for local execution, or set these variables in Railway:

| Variable | Description | Example / Default |
| :--- | :--- | :--- |
| `MQTT_HOST` | MQTT broker hostname | `c4af829a.ala.asia-southeast1.emqxsl.com` (or `127.0.0.1`) |
| `MQTT_PORT` | Broker TCP/TLS port | `8883` (TLS) or `1883` (local) |
| `MQTT_USE_TLS` | Enable TLS encryption | `true` (EMQX) / `false` (local) |
| `MQTT_USERNAME` | Platform MQTT client username | `platform_5c` |
| `MQTT_PASSWORD` | Platform MQTT password | `<YOUR_EMQX_PASSWORD>` |
| `DATABASE_URL` | Supabase PostgreSQL Session Pooler URL (leave blank for SQLite) | `postgresql://postgres.<ref>:<PASSWORD>@aws-0-eu-central-1.pooler.supabase.com:5432/postgres?sslmode=require` |
| `DB_PATH` | Local SQLite database path (used when `DATABASE_URL` is empty) | `data/iot5_5c.db` |
| `RUN_INGESTOR_IN_WEB` | Run `MQTTIngestor` inside FastAPI lifespan | `true` (cloud) / `false` |
| `MAX_PAYLOAD_BYTES` | Payload limit for rule `V6` | `4096` |
| `OTA_STALL_THRESHOLD_S` | Seconds before non-terminal OTA state is marked stalled | `60` |

### Frozen MQTT & OTA Topic Contract (`v1.0`)
Topic pattern: `iot5/{tenant}/{device_id}/{kategori}/{subtopik}`

| Direction | Subtopic | QoS | Retain | Purpose |
| :--- | :--- | :-: | :-: | :--- |
| **5A &rarr; 5C** | `telemetry/inference` | 1 | `false` | P2 6-gas class (`1–6`), label, value, confidence, latency, `slot_aktif` |
| **5A &rarr; 5C** | `telemetry/raw` | 0/1 | `false` | Raw sensor readings |
| **5A &rarr; 5C** | `telemetry/health` | 1 | `false` | Heap, RSSI, uptime, MCU temperature |
| **5A &rarr; 5C** | `event/alarm` | 1 | `false` | Device alarms (`info`, `warning`, `critical`) |
| **5A &rarr; 5C** | `state/online` | 1 | `true` | 3-state status (`startup`/`heartbeat`, `shutdown`, LWT `will`) |
| **5A &rarr; 5C** | `ota/status` | 1 | `false` | 10-state OTA lifecycle transitions |
| **5A &rarr; 5C** | `ota/ack` | 1 | `false` | Per-chunk `ok` / `nack` / `hash_mismatch` |
| **5C &rarr; 5A** | `ota/offer` | 1 | `false` | OTA JSON manifest *(5A publish blocked by ACL)* |
| **5C &rarr; 5A** | `ota/chunk` | 1 | `false` | Rate-limited Base64 firmware chunks + `chunk_sha256` *(5A publish blocked by ACL)* |

---

## 🔌 API Endpoints

| Method & Path | Description |
| :--- | :--- |
| `GET /` | Minimalist Web Dashboard (`Live Monitor`, `Historical Data`, `PDF Report`) |
| `GET /healthz` | Service health check (`status`, `db_ready`, `mqtt_started`, `error`) |
| `GET /api/perangkat` | List devices with 3-state status, telemetry `fw_version`, `slot_aktif`, and `mode` (`D1`, `D2`) |
| `GET /api/telemetri/inferensi` | P2 6-gas distribution (`sebaran_gas`) & recent inference records (`D3`) |
| `GET /api/ota/ringkasan` | Active OTA campaigns, stall detection, and failed/rollback history (`D4`) |
| `GET /api/kesehatan/penerimaan` | Acceptance counters (`diterima`, `ditolak`, `duplikat`) and dead-letter log (`D5`) |
| `GET /api/alarm` & `POST /api/alarm/{id}/akui` | Active/historical alarms and acknowledgment (`D6`) |
| `GET /api/firmware` & `POST /api/firmware/upload` | List and upload `.bin` firmware with SHA-256 checksum |
| `POST /api/ota/kampanye` | Create and dispatch an OTA campaign over MQTT |
| `GET /api/historis` & `GET /api/historis/ekspor` | Paginated historical query & CSV download (`D7`) |
| `POST /api/laporan/buat` & `GET /api/laporan/status` | Run full M7 report chain and inspect SHA-256 & 6-group summary |
| `GET /api/laporan/unduh/{pdf\|stat\|zip}` | Download compiled `laporan.pdf`, `stat.json`, or full `.zip` bundle |

---

## 🚀 Build, Run & Report Commands

### 1. Environment Setup
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.contoh .env
```

### 2. Run Platform Services
```powershell
# All-in-one local mode (local MQTT broker :1883 + ingestor + web dashboard :8000)
python -m alat_bantu.jalankan_platform

# Online mode (EMQX Cloud + Supabase PostgreSQL via .env, RUN_INGESTOR_IN_WEB=true)
python -m uvicorn platform.dasbor.app:app --host 0.0.0.0 --port 8000

# M1/M2 logger-only subscriber
python -m platform.ingestion.ingestor --logger-only
```

### 3. Run Class 5A Simulator
```powershell
# Local test
python -m alat_bantu.simulator_5a --device-id esp32-node-01 --tenant kelas5

# Online test against EMQX Cloud TLS
python -m alat_bantu.simulator_5a --host c4af829a.ala.asia-southeast1.emqxsl.com --port 8883 --tls --username device_5a --password "<YOUR_EMQX_PASSWORD>" --non-synthetic
```

### 4. Generate Automated PDF Report (One Command — M7)
```bash
bash laporan_otomatis/jalankan.sh 2026-12-17T00:00:00Z 2026-12-18T23:59:59Z
# Or cross-platform via Python:
python -m laporan_otomatis.jalankan_rantai 2026-12-17T00:00:00Z 2026-12-18T23:59:59Z
```

### 5. Run Mandatory Verification Suite (`T-ING-01` .. `T-SEC-04`)
```powershell
python -m pytest -v tests/test_wajib_5c.py
```

---

## 🔢 Version Matrix & Number Map (M7)

### Software & Contract Versions
- **MQTT Topic & Payload Contract:** `v1.0` ([kontrak/kontrak_mqtt_v1.0.md](kontrak/kontrak_mqtt_v1.0.md))
- **OTA Manifest & Protocol Contract:** `v1.0` ([kontrak/kontrak_ota_v1.0.md](kontrak/kontrak_ota_v1.0.md))
- **Validation JSON Schema:** `v1.0` ([platform/skema/muatan_v1.0.json](platform/skema/muatan_v1.0.json))
- **Report Generator:** `v1.0.0` ([laporan_otomatis/jalankan_rantai.py](laporan_otomatis/jalankan_rantai.py))

### Number Map (`stat.json` &rarr; `nilai.tex` &rarr; `laporan.pdf`)
Every number rendered in [laporan.tex](laporan_otomatis/templat/laporan.tex) is injected automatically via `\newcommand` macros in `nilai.tex` (no hardcoded values in `.tex`):

| `nilai.tex` Macro(s) | Source in `hasil/stat.json` | SQL Query |
| :--- | :--- | :--- |
| `\TotalDiterima`, `\TotalDitolak`, `\TotalDuplikat`, `\LajuPenolakan` | `kelompok_1_penerimaan.*` | [01_penerimaan.sql](laporan_otomatis/query/01_penerimaan.sql) |
| `\RataDaringPersen`, `\DurasiJendelaDetik` | `kelompok_2_ketersediaan.*` | [02_ketersediaan.sql](laporan_otomatis/query/02_ketersediaan.sql) |
| `\JumlahSampelInf`, `\InfMin`..`\InfMax`, `\SebaranLabelTeks` | `kelompok_3_inferensi.*` | [03_inferensi.sql](laporan_otomatis/query/03_inferensi.sql) |
| `\LatMedian`, `\LatPFive`, `\LatMax` | `kelompok_4_latensi.*` | [04_latensi.sql](laporan_otomatis/query/04_latensi.sql) |
| `\OtaSasaran`, `\OtaBerhasil`, `\OtaGagal`, `\OtaRollback` | `kelompok_5_ota.*` | [05_ota.sql](laporan_otomatis/query/05_ota.sql) |
| `\UjiPValue`, `\UjiPHolm`, `\UjiCliffsDelta`, `\UjiCIBawah`, `\UjiCIAtas` | `kelompok_6_pembandingan.*` | [06_pembandingan.sql](laporan_otomatis/query/06_pembandingan.sql) |

---

## ⚠️ Pending 5A Integration & Verification

### Incomplete / External Dependencies
See section *Arsip Akhir M8* above. Railway persistent volume (`/app/data`) is still recommended for `.bin` persistence.

---

## 🔒 Zero-Credential Policy

This repository, source code, configuration templates (`.env.contoh`, `konfigurasi.contoh.yaml`, `acl.conf.contoh`), and Git commit history contain **zero real passwords, API keys, database URLs, or private keys**. Runtime secrets live strictly in `.env` (excluded via `.gitignore` and `.dockerignore`) and Railway environment variables, and are automatically verified by `test_sec04_no_credentials_in_repo`.

---

## 👥 Contributors & Links

<div align="center">

### Group 12 — Class 5C

| Name | Student ID (NIM) | Role |
| :--- | :---: | :--- |
| **Evan Javier Firdausi Malik** | `2042241010` | MQTT Architecture, EMQX ACL, Ingestion (`V1–V8`) & Cloud Deployment |
| **Mahendra Dwi Fahreza** | `2042241023` | Database (Supabase/SQLite), OTA Server, Dashboard (`D1–D7`) & PDF Pipeline (`M7`) |

</div>

- **GitHub Repository:** [evanjavier/iot_pjbl](https://github.com/evanjavier/iot_pjbl)
- **Live Cloud Dashboard:** [iotproject-production-512c39c2.up.railway.app](https://iotproject-production-512c39c2.up.railway.app)

---

<div align="center">

**IoT Monitoring, OTA & Automated Reporting Platform** — Class 5C  
&copy; 2026 Group 12 — Teknologi IoT (Semester 5)

</div>
