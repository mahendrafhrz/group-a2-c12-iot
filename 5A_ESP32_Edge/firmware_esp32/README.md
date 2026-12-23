# Firmware ESP32 Kelas 5A (Rust `std` / `esp-idf-svc`)

Implementasi node edge **ESP32** berbahasa **Rust (`std`)** yang mengikuti **Kontrak MQTT & OTA v1.0 (Beku M2)** dan kompatibel penuh dengan platform **Kelas 5C** (`EMQX Cloud TLS 8883` + `Railway` + `Supabase`).

---

## 1. Fitur yang Diimplementasikan

| Fitur | Rincian Sesuai Kontrak 5A ↔ 5C v1.0 |
|---|---|
| **Identitas & Deduplikasi** | `msg_id` unik `{device_id}-b{boot_id}-{counter}` dengan `boot_id` persisten di **NVS**, ukuran muatan dijaga `<= 4096` byte |
| **Sinkronisasi Waktu** | `EspSntp` UTC (`ts` ISO-8601 `...Z`, `ts_sync: true/false`) |
| **3 Keadaan (`D1`)** | `state/online` QoS 1 `retain: true`: `boot`, `heartbeat` (60s), `shutdown` (tekan tombol **BOOT / GPIO0**), `will` (LWT saat putus mendadak) |
| **Inferensi 6 Gas P2 (`D3`)** | `telemetry/inference` QoS 1: `label_idx` `0..5`, `skor` 6-logits, `confidence` softmax `[0, 1]`, `latensi_inferensi_us`, `slot_aktif` (`A`/`B`) |
| **Sensor Mentah (`ADC1`)** | `telemetry/raw` **QoS 0**: 4 kanal `s00..s03` (`GPIO32..35`) atau mode `replay` D2 saat tanpa sensor |
| **Kesehatan & Alarm (`D6`)** | `telemetry/health` QoS 1 (heap, RSSI, reconnect, reset reason, `slot_aktif`) + `event/alarm` (`HEAP_LOW`, jeda min 10s) |
| **OTA 10 Keadaan (`D4`)** | Dual-partisi `partitions.csv` (`ota_0` Slot A & `ota_1` Slot B), chunk 512 B Base64 + SHA-256 per chunk + full image, anti-downgrade, `SELF_TEST`, `CONFIRMED`, & auto `ROLLED_BACK` |

---

## 2. Konfigurasi Sebelum Build (`cfg.toml`)

1. Salin `cfg.toml.example` menjadi `cfg.toml` *(diabaikan oleh `.gitignore` agar kredensial tidak pernah masuk ke Git)*:
   ```powershell
   cd "d:\KULIAH\SEMESTER 5\IOT\PJBL\firmware_5a_rust"
   Copy-Item cfg.toml.example cfg.toml
   ```
2. Edit `cfg.toml` dengan **Wi-Fi** (wajib **2.4 GHz** untuk ESP32) dan kredensial **EMQX Cloud** untuk `g02-b01`:
   - `mqtt_url = "mqtts://c4af829a.ala.asia-southeast1.emqxsl.com:8883"`
   - `tenant = "g02-g12"`
   - `device_id = "g02-b01"`
   - `mqtt_username = "g02-b01"`
   - `mqtt_password = "<PASSWORD_MQTT_DARI_EMQX>"`
   - `mode = "replay"` *(ubah ke `"live"` jika sensor gas array sudah terhubung ke GPIO32..35)*
   - `synthetic = false` *(supaya tampil langsung tanpa mematikan "Exclude synthetic" & masuk laporan)*

---

## 3. Cara Build & Flash ke ESP32 (Windows PowerShell)

Pastikan toolchain **`esp`** sudah aktif di sesi PowerShell Anda:

```powershell
# 1. Aktifkan environment compiler Xtensa ESP32
. "$env:USERPROFILE\export-esp.ps1"

# 2. Masuk ke folder firmware Rust
cd "d:\KULIAH\SEMESTER 5\IOT\PJBL\firmware_5a_rust"

# 3. Build + Flash dengan tabel partisi Dual-OTA + buka Serial Monitor
cargo +esp espflash flash --release --partition-table=partitions.csv --monitor
```
*(Perintah pertama kali akan otomatis mengunduh ESP-IDF v5.3.2 & tools `ninja` oleh `embuild`, lalu `espflash` akan meminta memilih port `COM` ESP32 Anda. Untuk chip selain ESP32 klasik—mis. ESP32-S3 atau C3—sesuaikan `target` dan `MCU` di `.cargo/config.toml` dan pin ADC pada `src/inference.rs`).*

---

## 4. Uji End-to-End dengan Platform 5C

1. **Uji 3 Keadaan (`D1`):**
   - Nyalakan ESP32 → Dasbor `Live Monitor` menampilkan **`g02-b01` | `ONLINE` | `Slot A` | `1.0.0`**.
   - Tekan tombol **`BOOT` (GPIO0)** pada board → Dasbor berubah menjadi **`OFFLINE (Shutdown)`**.
   - Tekan **`EN`**, tunggu `ONLINE`, lalu **cabut kabel USB** → dalam ~45 detik broker mengirim LWT dan dasbor berubah menjadi **`OFFLINE (Lost Contact / LWT)`**.
2. **Uji OTA (`v1.0.0` → `v1.1.0`, `Slot A` → `Slot B`):**
   - Naikkan `version = "1.1.0"` di `Cargo.toml` dan `fw_version_code = 10100` di `cfg.toml`.
   - Build image `.bin` mentah (*bukan ELF*) menggunakan `espflash`:
     ```powershell
     cargo +esp espflash save-image --release --chip esp32 --partition-table=partitions.csv fw_1_1_0.bin
     ```
   - Unggah `fw_1_1_0.bin` di dasbor web **Firmware Registry & Deployment** → jalankan kampanye OTA ke **`g02-b01`**, tenant **`g02-g12`**.
   - Pantau panel **`D4`** bergerak `OFFERED → DOWNLOADING → VERIFYING → READY_TO_BOOT → REBOOTING → SELF_TEST → CONFIRMED`, lalu panel **`D2`** berubah menjadi **`1.1.0` | `Slot B`**.
