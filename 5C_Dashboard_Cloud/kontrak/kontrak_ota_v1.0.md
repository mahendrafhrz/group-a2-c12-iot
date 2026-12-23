# Kontrak Manifes dan Protokol OTA v1.0 (Lampiran B — Beku pada M2)

**Status:** Beku (`v1.0`) — Protokol Over-The-Air antara **Server OTA 5C** dan **Agen OTA 5A**.

---

## 1. Alur Protokol OTA (10 Keadaan)
Mesin keadaan (*state machine*) OTA yang dipantau pada topik `iot5/{tenant}/{device_id}/ota/status`:

1. `IDLE` — Perangkat siap menerima tawaran OTA.
2. `OFFERED` — Server 5C menerbitkan `ota/offer`; perangkat menerima dan memeriksa versi/ruang partisi.
3. `DOWNLOADING` — Server 5C mengirim potongan `ota/chunk` dengan laju terkendali; perangkat menulis ke partisi OTA dan mengirim `ota/ack`.
4. `VERIFYING` — Seluruh potongan diterima; perangkat memverifikasi total ukuran (`fw_size_byte`) dan hash SHA-256 (`fw_sha256`).
5. `READY_TO_BOOT` — Verifikasi lulus; partisi boot berikutnya ditandai.
6. `REBOOTING` — Perangkat memulai ulang ke firmware baru.
7. `SELF_TEST` — Perangkat menjalankan uji mandiri awal pasca-booting.
8. `CONFIRMED` — Uji mandiri lulus, firmware baru dikonfirmasi permanen (ditandai valid di bootloader) dan `telemetry/*` melaporkan `fw_version` baru.
9. `FAILED` — Gagal unduh, gagal hash, timeout, atau ditolak sebelum boot.
10. `ROLLED_BACK` — Boot atau `SELF_TEST` gagal; perangkat otomatis kembali ke partisi firmware sebelumnya dan melaporkan keadaan `ROLLED_BACK`.

---

## 2. Format Manifes Penawaran (`ota/offer` — 5C → 5A, QoS 1)
Topik: `iot5/{tenant}/{device_id}/ota/offer`

```json
{
  "schema_version": "1.0",
  "campaign_id": "cmp-20261217-001",
  "device_id": "esp32-node-01",
  "tenant": "kelas5",
  "fw_version": "1.1.0",
  "fw_version_code": 10100,
  "fw_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "fw_size_byte": 4096,
  "chunk_size_byte": 512,
  "chunk_count": 8,
  "chunk_encoding": "base64",
  "min_fw_version_code": 0,
  "allow_downgrade": false,
  "timeout_unduh_s": 120,
  "timeout_self_test_s": 60,
  "ts": "2026-12-17T10:05:00Z",
  "catatan": "Perbaikan kalibrasi sensor suhu dan patch stabilitas MQTT"
}
```

---

## 3. Format Potongan Biner (`ota/chunk` — 5C → 5A, QoS 1)
Topik: `iot5/{tenant}/{device_id}/ota/chunk`

```json
{
  "schema_version": "1.0",
  "campaign_id": "cmp-20261217-001",
  "device_id": "esp32-node-01",
  "chunk_index": 0,
  "chunk_count": 8,
  "chunk_size_byte": 512,
  "chunk_sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
  "data_b64": "AQIDBAUGBwgJCgsMDQ4PEA==",
  "ts": "2026-12-17T10:05:01Z"
}
```
- `chunk_index` dimulai dari `0` hingga `chunk_count - 1`.
- `chunk_sha256` dihitung dari **byte mentah** potongan sebelum di-encode ke Base64.
- Total ukuran pesan JSON `ota/chunk` dijaga di bawah `4096` byte (default `chunk_size_byte = 512`).

---

## 4. Format Status & Konfirmasi dari Perangkat (5A → 5C, QoS 1)

### `ota/status`
```json
{
  "schema_version": "1.0",
  "device_id": "esp32-node-01",
  "tenant": "kelas5",
  "msg_id": "ota-st-0001",
  "ts": "2026-12-17T10:05:02Z",
  "ts_sync": true,
  "mode": "live",
  "synthetic": false,
  "fw_version": "1.0.0",
  "campaign_id": "cmp-20261217-001",
  "state": "DOWNLOADING",
  "chunks_received": 3,
  "chunk_total": 8,
  "error_code": null,
  "error_message": null
}
```

### `ota/ack`
```json
{
  "schema_version": "1.0",
  "device_id": "esp32-node-01",
  "tenant": "kelas5",
  "msg_id": "ota-ack-0000",
  "ts": "2026-12-17T10:05:01Z",
  "ts_sync": true,
  "mode": "live",
  "synthetic": false,
  "fw_version": "1.0.0",
  "campaign_id": "cmp-20261217-001",
  "chunk_index": 0,
  "status": "ok"
}
```
Nilai `status`: `"ok"` (diterima & hash cocok), `"nack"` (potongan hilang/timeout), `"hash_mismatch"` (SHA-256 potongan tidak cocok; server akan mengirim ulang potongan terkait).
