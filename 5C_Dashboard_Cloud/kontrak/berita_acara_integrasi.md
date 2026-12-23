# Berita Acara Uji Integrasi (Kelas 5A & Kelas 5C)

**Kode Uji:** `I1 / I2 / I3 / I4 / I5 / I6` (rekap seluruh butir)  
**Tanggal & Waktu:** `2026-12-20`, rekaman bukti pukul `03:34 - 17:05 WIB`  
**Perwakilan Kelas 5A:** Ghani Raihan Syakir / 2042241036 dan Natasya Tiara Regina / 2042241026  
**Perwakilan Kelas 5C:** Evan Javier Firdausi Malik / 2042241010 dan Mahendra Dwi Fahreza / 2042241023 (Kelompok 12)  
**Status dokumen:** Ditandatangani oleh perwakilan Kelas 5A dan Kelas 5C

## 1. Tujuan Pengujian
- `I1`: Sinkronisasi Kontrak MQTT & OTA v1.0 pada broker uji (M2).
- `I2`: Telemetri *end-to-end*, 3 *state* perangkat, dan deduplikasi QoS 1 saat jaringan diputus (M5).
- `I3`: *Campaign* OTA sukses *end-to-end* hingga status `CONFIRMED` dan pembaruan `fw_version` di telemetri (M6).
- `I4`: Uji kegagalan OTA & `ROLLED_BACK` / pencatatan riwayat *campaign* gagal (M6).
- `I5`: Pembangkitan laporan PDF otomatis satu perintah dari data integrasi nyata (`synthetic: false`) (M7).
- `I6`: Uji ketahanan & pemulihan sistem penuh (M8).

## 2. Kondisi & Konfigurasi Uji
- Broker MQTT: `c4af829a.ala.asia-southeast1.emqxsl.com:8883` (TLS: Ya)
- Tenant & Device ID teruji: `g02-g12 / g02-b01` (broker uji); `kelas5 / esp32-node-01, esp32-node-02` (data observasi platform)
- Versi kontrak: `v1.0`
- Database: Supabase PostgreSQL
- Deployment platform: Railway, service `iot_project`

## 3. Hasil Pengamatan & Bukti

Arti status: **LULUS** = ekspektasi terpenuhi dan ada bukti; **SEBAGIAN** = hanya sebagian ekspektasi yang terbukti; **GAGAL** = hasil tidak sesuai ekspektasi; **BELUM DIUJI** = belum ada bukti pengujian.

| Butir Uji | Ekspektasi | Hasil Aktual | Status | File Bukti |
| :--- | :--- | :--- | :---: | :--- |
| I1.1 | ACL broker membatasi topik perangkat | `g02-b01` memiliki 9 izin; publish ke `ota/offer` dan `ota/chunk` diatur Deny, dan topik lain ditutup aturan `#` | LULUS (konfigurasi) | `dok/tangkapan_dasbor/emqx_acl_g02_b01_1.jpg`, `emqx_acl_g02_b01_2.jpg` |
| I1.2 | Payload perangkat sesuai Kontrak MQTT v1.0 | 6 payload `g02-b01` ditolak: 4 `state/online` tanpa field `online`, 1 `state/online` kosong, 1 `telemetry/inference` tanpa field `label` | GAGAL | `dok/tangkapan_dasbor/09_supabase_surat_mati.jpg` |
| I2.1 | Telemetri sampai ke database dan dashboard | 2 record `telemetry/inference` dari `g02-b01` terlihat di Supabase; record yang tampil di dashboard bermode `replay (synthetic)` | SEBAGIAN | `dok/tangkapan_dasbor/08_supabase_telemetri.jpg`, `live_table_g02_b01.jpg` |
| I2.2 | 3 state perangkat (online, shutdown, will) terdeteksi | Dashboard menampilkan `OFFLINE (Shutdown)`; tidak ada episode `will` yang tercatat | SEBAGIAN | `dok/tangkapan_dasbor/01_live_monitor_overview.png`, `hasil/stat.json` |
| I2.3 | Duplikat QoS 1 dibuang saat jaringan diputus | 90 duplikat tercatat di dashboard; pemutusan jaringan pada perangkat fisik belum dilakukan | SEBAGIAN | `dok/tangkapan_dasbor/01_live_monitor_overview.png` |
| I3 | Campaign OTA mencapai `CONFIRMED` dan `fw_version` berubah | 1 campaign `CONFIRMED` tercatat pada data observasi; belum ada bukti pada ESP32 fisik maupun perubahan `fw_version` di telemetri | SEBAGIAN | `hasil/stat.json` |
| I4 | Kegagalan OTA memicu `ROLLED_BACK` dan tercatat | 1 campaign `ROLLED_BACK` tercatat pada data observasi; belum ada bukti rollback bootloader pada ESP32 fisik | SEBAGIAN | `hasil/stat.json` |
| I5 | Laporan PDF dibuat satu perintah dari data integrasi nyata | Laporan 17 dan 18 Desember 2026 sudah dibuat beserta SHA-256, tetapi belum memakai data sesi integrasi dengan perangkat fisik 5A | SEBAGIAN | `hasil/laporan_20261217.pdf`, `hasil/laporan_20261218.pdf` |
| I6 | Sistem pulih setelah gangguan penuh | Belum dilaksanakan | BELUM DIUJI | - |

**Tindak lanjut**
1. Kelas 5A memperbaiki payload `state/online` (field `online`) dan `telemetry/inference` (field `label`), lalu `I1.2` diuji ulang.
2. `I2`, `I3`, dan `I4` diulang memakai ESP32 fisik dengan `mode: live` dan `synthetic: false`.
3. `I5` dijalankan dari data sesi tersebut, kemudian `I6` dilaksanakan.

## 4. Tanda Tangan Persetujuan
**Perwakilan 5A**

| Ghani Raihan Syakir | Natasya Tiara Regina |
| :---: | :---: |
| <img src="../dok/ttd/ttd_ghani.png" alt="Tanda tangan Ghani" height="90"> | <img src="../dok/ttd/ttd_natasya.png" alt="Tanda tangan Natasya" height="90"> |
| NIM 2042241036 | NIM 2042241026 |

**Perwakilan 5C**

| Evan Javier Firdausi Malik | Mahendra Dwi Fahreza |
| :---: | :---: |
| <img src="../dok/ttd/ttd_evan.png" alt="Tanda tangan Evan" height="90"> | <img src="../dok/ttd/ttd_mahendra.png" alt="Tanda tangan Mahendra" height="90"> |
| NIM 2042241010 | NIM 2042241023 |
