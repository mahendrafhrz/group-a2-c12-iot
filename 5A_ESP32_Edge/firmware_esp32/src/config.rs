//! Konfigurasi compile-time dari `cfg.toml` dan utilitas identitas/waktu Kontrak v1.0.

use std::time::{SystemTime, UNIX_EPOCH};

include!(concat!(env!("OUT_DIR"), "/app_cfg.rs"));

/// Membangun topik baku `iot5/{tenant}/{device_id}/{subtopik}`.
pub fn topic(subtopik: &str) -> String {
    format!("iot5/{TENANT}/{DEVICE_ID}/{subtopik}")
}

/// Penghasil `msg_id` unik lintas reboot sesuai Kontrak bagian 6:
/// `{device_id}-b{boot_id}-{penghitung}`.
pub struct MsgIdGen {
    boot_id: u32,
    counter: u32,
}

impl MsgIdGen {
    pub fn new(boot_id: u32) -> Self {
        Self {
            boot_id,
            counter: 0,
        }
    }

    pub fn next(&mut self) -> String {
        let id = format!("{DEVICE_ID}-b{:04}-{:09}", self.boot_id, self.counter);
        self.counter = self.counter.saturating_add(1);
        id
    }
}

/// Lama perangkat hidup sejak boot dalam milidetik (`uptime_ms`).
pub fn uptime_ms() -> u64 {
    let us = unsafe { esp_idf_svc::sys::esp_timer_get_time() };
    if us <= 0 {
        0
    } else {
        (us as u64) / 1000
    }
}

/// Mengembalikan `(ts_iso_utc, ts_sync)` dalam format ISO-8601 UTC (`...Z`).
/// Jika SNTP belum sinkron (`epoch < 2023-11-14`), `ts_sync = false` agar platform 5C
/// memakai waktu terima server.
pub fn utc_now_iso_and_sync() -> (String, bool) {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);

    if secs < 1_700_000_000 {
        return ("1970-01-01T00:00:00Z".to_string(), false);
    }
    (format_unix_utc(secs), true)
}

/// Konversi epoch detik UTC menjadi string `YYYY-MM-DDTHH:MM:SSZ` (algoritma Howard Hinnant).
fn format_unix_utc(secs: u64) -> String {
    let days = (secs / 86_400) as i64;
    let rem = secs % 86_400;
    let hour = rem / 3600;
    let minute = (rem % 3600) / 60;
    let second = rem % 60;

    let z = days + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = (z - era * 146_097) as u64;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146_096) / 365;
    let y = (yoe as i64) + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = y + if m <= 2 { 1 } else { 0 };

    format!("{year:04}-{m:02}-{d:02}T{hour:02}:{minute:02}:{second:02}Z")
}
