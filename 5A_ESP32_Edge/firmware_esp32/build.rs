use std::collections::HashMap;
use std::env;
use std::fs;
use std::path::Path;

fn parse_simple_toml(content: &str) -> HashMap<String, String> {
    let mut map = HashMap::new();
    for raw_line in content.lines() {
        let line = raw_line.split('#').next().unwrap_or("").trim();
        if line.is_empty() {
            continue;
        }
        if let Some((k, v)) = line.split_once('=') {
            let key = k.trim().to_string();
            let val = v.trim().trim_matches('"').trim_matches('\'').to_string();
            map.insert(key, val);
        }
    }
    map
}

fn main() {
    embuild::espidf::sysenv::output();

    println!("cargo:rerun-if-changed=cfg.toml");
    println!("cargo:rerun-if-changed=cfg.toml.example");
    println!("cargo:rerun-if-changed=partitions.csv");

    let cfg_path = Path::new("cfg.toml");
    let example_path = Path::new("cfg.toml.example");

    let mut values = parse_simple_toml(
        &fs::read_to_string(example_path).expect("cfg.toml.example harus ada"),
    );

    if cfg_path.exists() {
        let user_text = fs::read_to_string(cfg_path).expect("Gagal membaca cfg.toml");
        for (k, v) in parse_simple_toml(&user_text) {
            values.insert(k, v);
        }
    } else {
        println!("cargo:warning=cfg.toml belum dibuat, memakai nilai contoh cfg.toml.example (jangan di-flash sebelum mengisi kredensial Wi-Fi & MQTT di cfg.toml)");
    }

    let get = |key: &str, default: &str| -> String {
        values
            .get(key)
            .cloned()
            .unwrap_or_else(|| default.to_string())
            .replace('\\', "\\\\")
            .replace('"', "\\\"")
    };
    let get_u64 = |key: &str, default: u64| -> u64 {
        values
            .get(key)
            .and_then(|s| s.parse::<u64>().ok())
            .unwrap_or(default)
    };
    let get_u32 = |key: &str, default: u32| -> u32 {
        values
            .get(key)
            .and_then(|s| s.parse::<u32>().ok())
            .unwrap_or(default)
    };
    let get_bool = |key: &str, default: bool| -> bool {
        values
            .get(key)
            .and_then(|s| s.parse::<bool>().ok())
            .unwrap_or(default)
    };

    let generated = format!(
        r#"pub const WIFI_SSID: &str = "{wifi_ssid}";
pub const WIFI_PASSWORD: &str = "{wifi_password}";
pub const MQTT_URL: &str = "{mqtt_url}";
pub const MQTT_USERNAME: &str = "{mqtt_username}";
pub const MQTT_PASSWORD: &str = "{mqtt_password}";
pub const TENANT: &str = "{tenant}";
pub const DEVICE_ID: &str = "{device_id}";
pub const FW_VERSION: &str = env!("CARGO_PKG_VERSION");
pub const FW_VERSION_CODE: u32 = {fw_version_code};
pub const DEFAULT_MODE: &str = "{mode}";
pub const DEFAULT_SYNTHETIC: bool = {synthetic};
pub const INFERENCE_INTERVAL_MS: u64 = {inference_interval_ms};
pub const RAW_INTERVAL_MS: u64 = {raw_interval_ms};
pub const HEALTH_HEARTBEAT_S: u64 = {health_heartbeat_s};
"#,
        wifi_ssid = get("wifi_ssid", "GANTI_SSID_WIFI"),
        wifi_password = get("wifi_password", "GANTI_PASSWORD_WIFI"),
        mqtt_url = get(
            "mqtt_url",
            "mqtts://c4af829a.ala.asia-southeast1.emqxsl.com:8883"
        ),
        mqtt_username = get("mqtt_username", "g02-b01"),
        mqtt_password = get("mqtt_password", "GANTI_PASSWORD_MQTT_DEVICE"),
        tenant = get("tenant", "g02-g12"),
        device_id = get("device_id", "g02-b01"),
        fw_version_code = get_u32("fw_version_code", 10000),
        mode = get("mode", "replay"),
        synthetic = get_bool("synthetic", false),
        inference_interval_ms = get_u64("inference_interval_ms", 2000),
        raw_interval_ms = get_u64("raw_interval_ms", 1000),
        health_heartbeat_s = get_u64("health_heartbeat_s", 60),
    );

    let out_dir = env::var("OUT_DIR").expect("OUT_DIR tidak diset");
    let dest_path = Path::new(&out_dir).join("app_cfg.rs");
    fs::write(dest_path, generated).expect("Gagal menulis app_cfg.rs");
}
