-- Skema Basis Data Platform IoT Kelas 5C (SQLite / kompatibel PostgreSQL)
-- Memisahkan tabel telemetri bervolume tinggi dari tabel kejadian.
-- Menegakkan UNIQUE(device_id, msg_id) di tingkat basis data untuk deduplikasi QoS 1.

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS perangkat (
    device_id TEXT PRIMARY KEY,
    tenant TEXT NOT NULL DEFAULT 'kelas5',
    nama TEXT,
    status_koneksi TEXT NOT NULL DEFAULT 'luring_will'
        CHECK (status_koneksi IN ('daring', 'luring_shutdown', 'luring_will')),
    alasan_luring TEXT,
    fw_versi_telemetri TEXT,
    slot_aktif TEXT DEFAULT 'A',
    mode_terakhir TEXT DEFAULT 'live',
    terakhir_terlihat TEXT,
    ts_ubah_status TEXT,
    dibuat_pada TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

-- Tabel telemetri bervolume tinggi (dipisahkan dari kejadian)
CREATE TABLE IF NOT EXISTS telemetri (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    msg_id TEXT NOT NULL,
    subtopik TEXT NOT NULL CHECK (subtopik IN ('telemetry/inference', 'telemetry/raw', 'telemetry/health')),
    schema_version TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('live', 'replay')),
    synthetic INTEGER NOT NULL CHECK (synthetic IN (0, 1)),
    ts_perangkat TEXT NOT NULL,
    ts_sync INTEGER NOT NULL CHECK (ts_sync IN (0, 1)),
    ts_terima TEXT NOT NULL,
    ts_efektif TEXT NOT NULL,
    fw_version TEXT NOT NULL,
    slot_aktif TEXT DEFAULT 'A',
    kelas_gas INTEGER,
    nama_gas TEXT,
    label_inferensi TEXT,
    nilai_inferensi REAL,
    skor_kepercayaan REAL,
    latensi_ms REAL,
    di_luar_rentang INTEGER NOT NULL DEFAULT 0 CHECK (di_luar_rentang IN (0, 1)),
    muatan_json TEXT NOT NULL,
    UNIQUE(device_id, msg_id)
);

CREATE INDEX IF NOT EXISTS idx_telemetri_device_ts ON telemetri(device_id, ts_efektif);
CREATE INDEX IF NOT EXISTS idx_telemetri_ts ON telemetri(ts_efektif);
CREATE INDEX IF NOT EXISTS idx_telemetri_subtopik ON telemetri(subtopik, synthetic, ts_efektif);

-- Tabel kejadian (alarm, perubahan status koneksi, kejadian OTA)
CREATE TABLE IF NOT EXISTS kejadian (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    msg_id TEXT NOT NULL,
    subtopik TEXT NOT NULL CHECK (subtopik IN ('event/alarm', 'state/online', 'ota/status', 'ota/ack')),
    schema_version TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('live', 'replay')),
    synthetic INTEGER NOT NULL CHECK (synthetic IN (0, 1)),
    ts_perangkat TEXT NOT NULL,
    ts_sync INTEGER NOT NULL CHECK (ts_sync IN (0, 1)),
    ts_terima TEXT NOT NULL,
    ts_efektif TEXT NOT NULL,
    kode_kejadian TEXT,
    tingkat TEXT,
    pesan TEXT,
    aktif INTEGER DEFAULT 0,
    diakui INTEGER NOT NULL DEFAULT 0,
    muatan_json TEXT NOT NULL,
    UNIQUE(device_id, msg_id)
);

CREATE INDEX IF NOT EXISTS idx_kejadian_device_ts ON kejadian(device_id, ts_efektif);
CREATE INDEX IF NOT EXISTS idx_kejadian_ts ON kejadian(ts_efektif);
CREATE INDEX IF NOT EXISTS idx_kejadian_alarm ON kejadian(subtopik, aktif, ts_efektif);

-- Episode ketersediaan perangkat (daring / luring terencana / luring hilang kontak)
CREATE TABLE IF NOT EXISTS episode_luring (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    alasan TEXT NOT NULL CHECK (alasan IN ('shutdown', 'will')),
    synthetic INTEGER NOT NULL DEFAULT 0 CHECK (synthetic IN (0, 1)),
    mulai_ts TEXT NOT NULL,
    selesai_ts TEXT,
    durasi_detik REAL
);

CREATE INDEX IF NOT EXISTS idx_episode_luring_device_ts ON episode_luring(device_id, mulai_ts);

-- Tabel surat mati (dead-letter) untuk pesan gagal validasi V1-V6
CREATE TABLE IF NOT EXISTS surat_mati (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topik TEXT NOT NULL,
    device_id_topik TEXT,
    alasan_penolakan TEXT NOT NULL CHECK (alasan_penolakan IN (
        'json_tidak_sah',
        'versi_tidak_dikenal',
        'medan_hilang',
        'tipe_salah',
        'id_tidak_cocok',
        'terlalu_besar',
        'topik_tidak_sah'
    )),
    detail TEXT,
    ukuran_byte INTEGER NOT NULL,
    muatan_mentah TEXT NOT NULL,
    ts_terima TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_surat_mati_ts ON surat_mati(ts_terima);
CREATE INDEX IF NOT EXISTS idx_surat_mati_device ON surat_mati(device_id_topik, ts_terima);

-- Penghitung kesehatan penerimaan per perangkat & per jam (UTC)
CREATE TABLE IF NOT EXISTS penghitung_penerimaan (
    device_id TEXT NOT NULL,
    jam_utc TEXT NOT NULL,
    synthetic INTEGER NOT NULL DEFAULT 0 CHECK (synthetic IN (0, 1)),
    diterima INTEGER NOT NULL DEFAULT 0,
    ditolak INTEGER NOT NULL DEFAULT 0,
    duplikat INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (device_id, jam_utc, synthetic)
);

-- Registri biner firmware
CREATE TABLE IF NOT EXISTS firmware_registri (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fw_version TEXT NOT NULL,
    fw_version_code INTEGER NOT NULL,
    nama_file TEXT NOT NULL,
    path_biner TEXT NOT NULL,
    fw_sha256 TEXT NOT NULL,
    fw_size_byte INTEGER NOT NULL,
    tanggal_unggah TEXT NOT NULL,
    catatan_perubahan TEXT,
    UNIQUE(fw_version, fw_sha256)
);

-- Kampanye OTA
CREATE TABLE IF NOT EXISTS ota_kampanye (
    campaign_id TEXT PRIMARY KEY,
    firmware_id INTEGER NOT NULL REFERENCES firmware_registri(id),
    tenant TEXT NOT NULL,
    target_device_id TEXT NOT NULL,
    chunk_size_byte INTEGER NOT NULL,
    chunk_count INTEGER NOT NULL,
    timeout_unduh_s INTEGER NOT NULL,
    status_kampanye TEXT NOT NULL DEFAULT 'AKTIF'
        CHECK (status_kampanye IN ('AKTIF', 'BERHASIL', 'GAGAL', 'ROLLBACK')),
    alasan_gagal TEXT,
    ts_dibuat TEXT NOT NULL,
    ts_selesai TEXT
);

-- Status OTA terkini per (campaign_id, device_id)
CREATE TABLE IF NOT EXISTS ota_perangkat_status (
    campaign_id TEXT NOT NULL REFERENCES ota_kampanye(campaign_id),
    device_id TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN (
        'IDLE', 'OFFERED', 'DOWNLOADING', 'VERIFYING', 'READY_TO_BOOT',
        'REBOOTING', 'SELF_TEST', 'CONFIRMED', 'FAILED', 'ROLLED_BACK'
    )),
    chunk_diterima INTEGER NOT NULL DEFAULT 0,
    chunk_total INTEGER NOT NULL DEFAULT 0,
    ts_masuk_state TEXT NOT NULL,
    ts_update TEXT NOT NULL,
    error_code TEXT,
    error_message TEXT,
    mandek INTEGER NOT NULL DEFAULT 0 CHECK (mandek IN (0, 1)),
    PRIMARY KEY (campaign_id, device_id)
);

-- Riwayat transisi keadaan OTA (untuk menghitung lama rata-rata per keadaan)
CREATE TABLE IF NOT EXISTS ota_riwayat_state (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT NOT NULL REFERENCES ota_kampanye(campaign_id),
    device_id TEXT NOT NULL,
    state TEXT NOT NULL,
    ts_masuk TEXT NOT NULL,
    ts_keluar TEXT,
    durasi_detik REAL,
    synthetic INTEGER NOT NULL DEFAULT 0 CHECK (synthetic IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_ota_riwayat_cmp ON ota_riwayat_state(campaign_id, device_id, ts_masuk);
