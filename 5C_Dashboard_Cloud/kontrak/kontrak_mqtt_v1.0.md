# Kontrak Topik dan Muatan MQTT v1.0 (Lampiran A — Beku pada M2)

**Status:** Beku (`v1.0`) — Titik temu resmi **Kelas 5A (Perangkat/Edge)** dan **Kelas 5C (Platform)**.  
**Broker:** MQTT v3.1.1 / v5.0 (TCP `1883`, disarankan TLS `8883` di produksi).

---

## 1. Pola Topik Baku
```text
iot5/{tenant}/{device_id}/{kategori}/{subtopik}
```
- `{tenant}`: pengenal pasangan kelompok/ruang uji (disepakati: `g02-g12`, huruf kecil/angka/`-`/`_`).
- `{device_id}`: ID unik perangkat (pola `g{kelompok}-b{papan}`, contoh: `g02-b01`).
- `{kategori}/{subtopik}`:

| Arah | Kategori/Subtopik | QoS | Retain | Deskripsi |
| :--- | :--- | :---: | :---: | :--- |
| **5A → 5C** | `telemetry/inference` | 1 | `false` | Hasil inferensi model di perangkat + latensi & label |
| **5A → 5C** | `telemetry/raw` | 0 | `false` | Pembacaan sensor mentah |
| **5A → 5C** | `telemetry/health` | 1 | `false` | Kesehatan perangkat (heap, RSSI, uptime, fw_version) |
| **5A → 5C** | `event/alarm` | 1 | `false` | Kejadian alarm (ambang batas, anomali, error) |
| **5A → 5C** | `state/online` | 1 | `true` | Status koneksi 3 keadaan (`boot`/`startup`/`heartbeat`, `shutdown`, `will` via LWT) |
| **5A → 5C** | `ota/status` | 1 | `false` | Laporan transisi 10 keadaan OTA dari perangkat |
| **5A → 5C** | `ota/ack` | 1 | `false` | Konfirmasi (`ok`) atau permintaan ulang (`nack`/`hash_mismatch`) per potongan |
| **5C → 5A** | `ota/offer` | 1 | `false` | Penawaran pembaruan OTA & manifes JSON |
| **5C → 5A** | `ota/chunk` | 1 | `false` | Pengiriman potongan biner firmware (Base64 + SHA-256) |

### Aturan Hak Akses (ACL) Broker
- Klien perangkat (**5A**):
  - **Boleh TERBIT** hanya ke: `telemetry/*`, `event/*`, `state/online`, `ota/status`, `ota/ack` pada `iot5/{tenant}/{device_id}/...` miliknya sendiri.
  - **DILARANG TERBIT** ke `ota/offer` dan `ota/chunk`.
  - **Boleh LANGGAN** hanya ke: `iot5/{tenant}/{device_id}/ota/offer` dan `iot5/{tenant}/{device_id}/ota/chunk` (atau dibatasi di `iot5/g02-g12/g02-b01/#`).
- Klien platform (**5C**):
  - **Boleh LANGGAN** dipersempit ke `iot5/g02-g12/+/#` (7 subtopik telemetri, kejadian, status, dan OTA).
  - **Boleh TERBIT** ke `iot5/g02-g12/+/ota/offer` dan `iot5/g02-g12/+/ota/chunk`.

---

## 2. Amplop Muatan Wajib (Semua Pesan 5A → 5C)
Ukuran maksimum setiap pesan JSON: **4096 byte** (lebih dari itu ditolak ke surat mati dengan alasan `terlalu_besar`).

```json
{
  "schema_version": "1.0",
  "device_id": "esp32-node-01",
  "tenant": "kelas5",
  "msg_id": "esp32-node-01-1734432000-0001",
  "ts": "2026-12-17T10:00:00Z",
  "ts_sync": true,
  "mode": "live",
  "synthetic": false,
  "fw_version": "1.0.0"
}
```

### Aturan Medan Wajib & Validasi (V1–V8)
1. **V1 (`json_tidak_sah`)**: Harus JSON UTF-8 valid berupa objek (`{...}`).
2. **V2 (`versi_tidak_dikenal`)**: `schema_version` harus `"1.0"`.
3. **V3 (`medan_hilang`)**: Semua medan wajib amplop dan medan wajib subtopik harus ada.
4. **V4 (`tipe_salah`)**: Tipe data harus sesuai `platform/skema/muatan_v1.0.json`.
5. **V5 (`id_tidak_cocok`)**: `payload.device_id` harus persis sama dengan `{device_id}` pada topik MQTT dan `payload.tenant` harus persis sama dengan `{tenant}` pada topik MQTT.
6. **V6 (`terlalu_besar`)**: Ukuran byte mentah `<= 4096` byte.
7. **V7 (Deduplikasi QoS 1)**: Pasangan `(device_id, msg_id)` yang sudah pernah diterima dibuang secara diam-diam oleh basis data (`UNIQUE constraint`) dan dicatat ke penghitung `duplikat` (bukan surat mati).
8. **V8 (`di_luar_rentang`)**: Nilai numerik di luar rentang fisika tetap disimpan ke basis data dan ditandai `di_luar_rentang = 1`.
9. **Waktu (`ts_sync`)**: Jika `ts_sync == false`, platform otomatis memakai waktu terima server (`ts_terima`) sebagai penanda waktu utama.
10. **Data Tiruan (`synthetic`, `mode`)**: `mode` bernilai `"live"` atau `"replay"`; `synthetic` bernilai `true` atau `false`. Keduanya wajib disimpan apa adanya; data dengan `"synthetic": true` disaring keluar dari statistik laporan akhir.

---

## 3. Contoh Muatan per Subtopik (5A → 5C)

### `telemetry/inference` (Klasifikasi 6 Gas P2)
```json
{
  "schema_version": "1.0",
  "device_id": "esp32-node-01",
  "tenant": "kelas5",
  "msg_id": "inf-0001",
  "ts": "2026-12-17T10:00:05Z",
  "ts_sync": true,
  "mode": "live",
  "synthetic": false,
  "fw_version": "1.0.0",
  "slot_aktif": "A",
  "kelas": 1,
  "label": "Etanol",
  "confidence": 0.94,
  "value": 124.5,
  "latency_ms": 42.5,
  "unit": "ppm"
}
```
Daftar 6 Kelas Gas P2 yang dikenali otomatis: `1 (Etanol)` / `label_idx: 0`, `2 (Etilena)` / `label_idx: 1`, `3 (Amonia)` / `label_idx: 2`, `4 (Asetaldehida)` / `label_idx: 3`, `5 (Aseton)` / `label_idx: 4`, `6 (Toluena)` / `label_idx: 5`.  
Medan `skor` memuat keluaran linear mentah 6 kelas (*logits*), dan `confidence` `[0.0, 1.0]` opsional memuat probabilitas hasil softmax.  
Rentang sah V8: `confidence` `[0.0, 1.0]`, `value` / `nilai` `[0.0, 1000.0]` ppm (disiapkan untuk medan konsentrasi), `latency_ms` `[0.0, 60000.0]` (`latensi_inferensi_us` `[0, 60000000]`).

### `telemetry/raw`
```json
{
  "schema_version": "1.0",
  "device_id": "esp32-node-01",
  "tenant": "kelas5",
  "msg_id": "raw-0001",
  "ts": "2026-12-17T10:00:05Z",
  "ts_sync": true,
  "mode": "live",
  "synthetic": false,
  "fw_version": "1.0.0",
  "sensors": {
    "temperature_c": 27.4,
    "humidity_pct": 62.1,
    "vibration_rms": 0.14
  }
}
```
Rentang sah V8: `temperature_c` `[-40, 125]`, `humidity_pct` `[0, 100]`, `vibration_rms` `[0, 50]`, `voltage_v` `[0, 24]`.

### `telemetry/health`
```json
{
  "schema_version": "1.0",
  "device_id": "esp32-node-01",
  "tenant": "kelas5",
  "msg_id": "hlt-0001",
  "ts": "2026-12-17T10:00:10Z",
  "ts_sync": true,
  "mode": "live",
  "synthetic": false,
  "fw_version": "1.0.0",
  "uptime_s": 3600,
  "free_heap_byte": 148200,
  "rssi_dbm": -58,
  "cpu_pct": 24.5
}
```
Rentang sah V8: `rssi_dbm` `[-120, 0]`, `cpu_pct` `[0, 100]`, `temp_mcu_c` `[-40, 125]`.

### `event/alarm`
Daftar nilai `jenis` alarm yang dibekukan: `GAS_HIGH`, `INFER_LATENCY_HIGH`, `HEAP_LOW`, `MQTT_RECONNECT_HIGH`, `OTA_FAIL` (tanpa kewajiban medan `active` pada muatan 5A; platform menandai alarm masuk sebagai aktif).
```json
{
  "schema_version": "1.0",
  "device_id": "esp32-node-01",
  "tenant": "kelas5",
  "msg_id": "alm-0001",
  "ts": "2026-12-17T10:01:00Z",
  "ts_sync": true,
  "mode": "live",
  "synthetic": false,
  "fw_version": "1.0.0",
  "alarm_code": "TEMP_HIGH",
  "severity": "warning",
  "message": "Suhu melebihi ambang 35C",
  "active": true
}
```

### `state/online` (3 Keadaan Perangkat)
Perangkat **wajib** mendaftarkan *Last Will and Testament (LWT)* pada broker saat terhubung dengan payload `online: false, alasan: "will"` ke topik `iot5/{tenant}/{device_id}/state/online` (QoS 1, retain `true`).
Saat mati terencana (*graceful shutdown*), perangkat menerbitkan `online: false, alasan: "shutdown"` sebelum `DISCONNECT`.
```json
{
  "schema_version": "1.0",
  "device_id": "esp32-node-01",
  "tenant": "kelas5",
  "msg_id": "st-0001",
  "ts": "2026-12-17T10:00:00Z",
  "ts_sync": true,
  "mode": "live",
  "synthetic": false,
  "fw_version": "1.0.0",
  "online": true,
  "alasan": "startup"
}
```
Nilai `alasan` yang sah: `"boot"`, `"startup"`, `"heartbeat"`, `"shutdown"`, `"will"`. Platform menerima baik `"online": true|false` maupun `"status": "online"|"offline"`.
