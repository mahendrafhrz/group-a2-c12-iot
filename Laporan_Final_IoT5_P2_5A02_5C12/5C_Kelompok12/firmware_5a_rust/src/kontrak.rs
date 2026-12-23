//! Definisi skema JSON UTF-8 sesuai Kontrak MQTT & OTA 5A <-> 5C v1.0.

use serde::{Deserialize, Serialize};

use crate::config::{uptime_ms, utc_now_iso_and_sync, MsgIdGen, DEVICE_ID, FW_VERSION, TENANT};

pub const MAX_PAYLOAD_BYTES: usize = 4096;

/// Amplop wajib untuk seluruh pesan 5A -> 5C (Kontrak bagian 4).
#[derive(Debug, Serialize)]
pub struct Envelope {
    pub schema_version: &'static str,
    pub device_id: &'static str,
    pub tenant: &'static str,
    pub msg_id: String,
    pub ts: String,
    pub ts_sync: bool,
    pub uptime_ms: u64,
    pub fw_version: &'static str,
    pub mode: &'static str,
    pub synthetic: bool,
}

impl Envelope {
    pub fn build(msg_gen: &mut MsgIdGen, mode: &'static str, synthetic: bool) -> Self {
        let (ts, ts_sync) = utc_now_iso_and_sync();
        Self {
            schema_version: "1.0",
            device_id: DEVICE_ID,
            tenant: TENANT,
            msg_id: msg_gen.next(),
            ts,
            ts_sync,
            uptime_ms: uptime_ms(),
            fw_version: FW_VERSION,
            mode,
            synthetic,
        }
    }
}

/// Wrapper generik untuk meratakan amplop + muatan khusus subtopik menjadi satu JSON objek.
#[derive(Debug, Serialize)]
pub struct KontrakMessage<T: Serialize> {
    #[serde(flatten)]
    pub envelope: Envelope,
    #[serde(flatten)]
    pub body: T,
}

/// Serialize ke JSON bytes dan menolak jika melampaui batas kontrak 4096 byte.
pub fn serialize_bounded<T: Serialize>(
    msg_gen: &mut MsgIdGen,
    mode: &'static str,
    synthetic: bool,
    body: T,
) -> anyhow::Result<Vec<u8>> {
    let msg = KontrakMessage {
        envelope: Envelope::build(msg_gen, mode, synthetic),
        body,
    };
    let bytes = serde_json::to_vec(&msg)?;
    anyhow::ensure!(
        bytes.len() <= MAX_PAYLOAD_BYTES,
        "Ukuran muatan {} byte melampaui batas kontrak {} byte",
        bytes.len(),
        MAX_PAYLOAD_BYTES
    );
    Ok(bytes)
}

/// Subtopik `telemetry/inference` (QoS 1, retain false).
#[derive(Debug, Serialize)]
pub struct TelemetryInferenceBody {
    pub model_id: &'static str,
    pub model_sha256: &'static str,
    pub tugas: &'static str,
    pub label_idx: u8,
    pub label: Option<&'static str>,
    pub skor: [f32; 6],
    pub confidence: Option<f32>,
    pub nilai: Option<f32>,
    pub nilai_satuan: Option<&'static str>,
    pub latensi_inferensi_us: u64,
    pub sumber_cuplikan: Option<String>,
    pub slot_aktif: &'static str,
}

/// Subtopik `telemetry/raw` (QoS 0, retain false).
#[derive(Debug, Serialize)]
pub struct TelemetryRawBody {
    pub kanal: Vec<&'static str>,
    pub nilai_adc: Vec<u16>,
    pub nilai_satuan: &'static str,
    pub resistansi_kohm: Option<Vec<f32>>,
    pub suhu_c: Option<f32>,
    pub kelembapan_rh: Option<f32>,
}

/// Subtopik `telemetry/health` (QoS 1, retain false).
#[derive(Debug, Serialize)]
pub struct TelemetryHealthBody {
    pub heap_bebas_byte: u32,
    pub rssi_dbm: i32,
    pub reconnect_count: u32,
    pub publish_gagal_count: u32,
    pub reset_reason: &'static str,
    pub slot_aktif: &'static str,
}

/// Subtopik `event/alarm` (QoS 1, retain false).
#[derive(Debug, Serialize)]
pub struct EventAlarmBody {
    pub jenis: &'static str,
    pub tingkat: &'static str,
    pub nilai_pemicu: Option<f64>,
    pub ambang: Option<f64>,
    pub pesan: String,
}

/// Subtopik `state/online` (QoS 1, retain true).
#[derive(Debug, Serialize)]
pub struct StateOnlineBody {
    pub status: &'static str,
    pub alasan: &'static str,
    pub slot_aktif: &'static str,
}

/// Subtopik `ota/status` (QoS 1, retain false).
#[derive(Debug, Serialize)]
pub struct OtaStatusBody {
    pub campaign_id: String,
    pub state: &'static str,
    pub chunks_received: u32,
    pub chunk_total: u32,
    pub error_code: Option<&'static str>,
    pub error_message: Option<String>,
    pub slot_aktif: &'static str,
}

/// Subtopik `ota/ack` (QoS 1, retain false).
#[derive(Debug, Serialize)]
pub struct OtaAckBody {
    pub campaign_id: String,
    pub chunk_index: u32,
    pub status: &'static str,
}

/// Manifes `ota/offer` dari 5C -> 5A.
#[derive(Debug, Deserialize)]
#[allow(dead_code)]
pub struct OtaOfferManifest {
    pub schema_version: String,
    pub campaign_id: String,
    pub device_id: String,
    pub tenant: String,
    pub fw_version: String,
    pub fw_version_code: u32,
    pub fw_sha256: String,
    pub fw_size_byte: usize,
    pub chunk_size_byte: usize,
    pub chunk_count: u32,
    #[serde(default = "default_encoding")]
    pub chunk_encoding: String,
    #[serde(default)]
    pub min_fw_version_code: u32,
    #[serde(default)]
    pub allow_downgrade: bool,
    #[serde(default = "default_timeout_dl")]
    pub timeout_unduh_s: u64,
    #[serde(default = "default_timeout_st")]
    pub timeout_self_test_s: u64,
    #[serde(default)]
    pub catatan: String,
    #[serde(default)]
    pub ts: String,
}

/// Potongan biner `ota/chunk` dari 5C -> 5A.
#[derive(Debug, Deserialize)]
#[allow(dead_code)]
pub struct OtaChunkMessage {
    pub schema_version: String,
    pub campaign_id: String,
    pub device_id: String,
    pub chunk_index: u32,
    pub chunk_count: u32,
    pub chunk_size_byte: usize,
    pub chunk_sha256: String,
    pub data_b64: String,
    #[serde(default)]
    pub ts: String,
}

fn default_encoding() -> String {
    "base64".to_string()
}

fn default_timeout_dl() -> u64 {
    120
}

fn default_timeout_st() -> u64 {
    60
}
