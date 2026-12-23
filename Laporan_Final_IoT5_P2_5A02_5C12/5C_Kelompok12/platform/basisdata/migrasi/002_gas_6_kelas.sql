-- Migrasi 002: Penambahan kolom 6 Kelas Gas P2 dan Slot Aktif (A/B) pada perangkat & telemetri
ALTER TABLE perangkat ADD COLUMN IF NOT EXISTS slot_aktif TEXT DEFAULT 'A';
ALTER TABLE perangkat ADD COLUMN IF NOT EXISTS mode_terakhir TEXT DEFAULT 'live';
ALTER TABLE telemetri ADD COLUMN IF NOT EXISTS slot_aktif TEXT DEFAULT 'A';
ALTER TABLE telemetri ADD COLUMN IF NOT EXISTS kelas_gas INTEGER;
ALTER TABLE telemetri ADD COLUMN IF NOT EXISTS nama_gas TEXT;
