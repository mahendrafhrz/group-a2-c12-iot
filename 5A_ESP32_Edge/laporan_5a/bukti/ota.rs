//! Agen OTA 10 keadaan menggunakan partisi ganda ESP-IDF (Slot A = ota_0, Slot B = ota_1).

use std::ffi::CStr;
use std::time::{Duration, Instant};

use base64::engine::general_purpose::STANDARD as BASE64;
use base64::Engine;
use esp_idf_svc::mqtt::client::{EspMqttClient, QoS};
use esp_idf_svc::nvs::{EspNvs, NvsDefault};
use esp_idf_svc::sys as esp;
use sha2::{Digest, Sha256};

use crate::config::{topic, MsgIdGen, FW_VERSION_CODE};
use crate::kontrak::{
    serialize_bounded, OtaAckBody, OtaChunkMessage, OtaOfferManifest, OtaStatusBody,
};

const NVS_KEY_OTA_CID: &str = "ota_cid";
const NVS_KEY_OTA_TGT: &str = "ota_tgt_vc";
const NVS_KEY_OTA_ST_S: &str = "ota_st_s";

/// Mengembalikan `"A"` (ota_0 / factory) atau `"B"` (ota_1) dari partisi yang sedang berjalan.
pub fn running_slot_label() -> &'static str {
    unsafe {
        let part = esp::esp_ota_get_running_partition();
        if part.is_null() {
            return "A";
        }
        let label = CStr::from_ptr((*part).label.as_ptr())
            .to_str()
            .unwrap_or("ota_0");
        if label == "ota_1" {
            "B"
        } else {
            "A"
        }
    }
}

/// Mengubah `esp_reset_reason()` menjadi string ringkas untuk `telemetry/health`.
pub fn reset_reason_str() -> &'static str {
    let reason = unsafe { esp::esp_reset_reason() };
    match reason {
        esp::esp_reset_reason_t_ESP_RST_POWERON => "POWERON",
        esp::esp_reset_reason_t_ESP_RST_SW => "SW_RESET",
        esp::esp_reset_reason_t_ESP_RST_PANIC => "PANIC",
        esp::esp_reset_reason_t_ESP_RST_INT_WDT | esp::esp_reset_reason_t_ESP_RST_TASK_WDT => "WDT",
        esp::esp_reset_reason_t_ESP_RST_WDT => "OTHER_WDT",
        esp::esp_reset_reason_t_ESP_RST_BROWNOUT => "BROWNOUT",
        esp::esp_reset_reason_t_ESP_RST_DEEPSLEEP => "DEEPSLEEP",
        _ => "OTHER",
    }
}

struct ActiveDownload {
    campaign_id: String,
    fw_sha256: String,
    fw_size_byte: usize,
    chunk_count: u32,
    next_chunk_index: u32,
    bytes_written: usize,
    timeout_unduh_s: u64,
    timeout_self_test_s: u64,
    target_version_code: u32,
    started_at: Instant,
    ota_handle: esp::esp_ota_handle_t,
    target_partition: *const esp::esp_partition_t,
    hasher: Sha256,
}

pub struct OtaAgent {
    active: Option<ActiveDownload>,
    pending_reboot_at: Option<Instant>,
    pending_self_test_cid: Option<String>,
    self_test_started_at: Option<Instant>,
    self_test_timeout_s: u64,
    last_nack_at: Option<Instant>,
}

impl OtaAgent {
    pub fn new() -> Self {
        Self {
            active: None,
            pending_reboot_at: None,
            pending_self_test_cid: None,
            self_test_started_at: None,
            self_test_timeout_s: 60,
            last_nack_at: None,
        }
    }

    pub fn is_downloading(&self) -> bool {
        self.active.is_some() || self.pending_reboot_at.is_some()
    }

    /// Dipanggil setelah MQTT terhubung: mengecek apakah boot kali ini berada pada
    /// status `ESP_OTA_IMG_PENDING_VERIFY` (`SELF_TEST` -> `CONFIRMED`) atau baru saja rollback.
    pub fn handle_post_connect(
        &mut self,
        client: &mut EspMqttClient<'_>,
        nvs: &mut EspNvs<NvsDefault>,
        msg_gen: &mut MsgIdGen,
        mode: &'static str,
        synthetic: bool,
    ) {
        let mut cid_buf = [0u8; 64];
        let saved_cid = nvs
            .get_str(NVS_KEY_OTA_CID, &mut cid_buf)
            .ok()
            .flatten()
            .filter(|s| !s.is_empty())
            .map(|s| s.to_string());
        let saved_tgt_vc = nvs.get_u32(NVS_KEY_OTA_TGT).ok().flatten().unwrap_or(0);
        let saved_st_s = nvs.get_u32(NVS_KEY_OTA_ST_S).ok().flatten().unwrap_or(60) as u64;

        let is_pending_verify = unsafe {
            let part = esp::esp_ota_get_running_partition();
            let mut st = esp::esp_ota_img_states_t_ESP_OTA_IMG_UNDEFINED;
            !part.is_null()
                && esp::esp_ota_get_state_partition(part, &mut st) == esp::ESP_OK
                && st == esp::esp_ota_img_states_t_ESP_OTA_IMG_PENDING_VERIFY
        };

        if is_pending_verify || (saved_cid.is_some() && saved_tgt_vc == FW_VERSION_CODE) {
            let cid = saved_cid.unwrap_or_else(|| "ota-self-test".to_string());
            self.pending_self_test_cid = Some(cid.clone());
            self.self_test_started_at = Some(Instant::now());
            self.self_test_timeout_s = saved_st_s;
            self.publish_status(
                client,
                msg_gen,
                mode,
                synthetic,
                &cid,
                "SELF_TEST",
                0,
                0,
                None,
                None,
            );
            log::info!("Menjalankan SELF_TEST OTA untuk campaign_id={cid}...");

            // Self-test lolos karena Wi-Fi + MQTT TLS + SNTP telah tersambung sehat
            let rc = if is_pending_verify {
                unsafe { esp::esp_ota_mark_app_valid_cancel_rollback() }
            } else {
                esp::ESP_OK
            };
            if rc == esp::ESP_OK {
                self.publish_status(
                    client,
                    msg_gen,
                    mode,
                    synthetic,
                    &cid,
                    "CONFIRMED",
                    0,
                    0,
                    None,
                    None,
                );
                let _ = nvs.set_str(NVS_KEY_OTA_CID, "");
                let _ = nvs.set_u32(NVS_KEY_OTA_TGT, 0);
                self.pending_self_test_cid = None;
                log::info!("Firmware baru CONFIRMED di slot {}", running_slot_label());
            } else {
                log::error!("esp_ota_mark_app_valid_cancel_rollback gagal: {rc}");
                unsafe { esp::esp_ota_mark_app_invalid_rollback_and_reboot() };
            }
        } else if let Some(cid) = saved_cid {
            // Jika NVS masih menyimpan target version > versi sekarang, berarti boot gagal & rollback terjadi
            if saved_tgt_vc > FW_VERSION_CODE {
                self.publish_status(
                    client,
                    msg_gen,
                    mode,
                    synthetic,
                    &cid,
                    "ROLLED_BACK",
                    0,
                    0,
                    Some("self_test_gagal"),
                    Some("Bootloader melakukan rollback ke slot sebelumnya"),
                );
            }
            let _ = nvs.set_str(NVS_KEY_OTA_CID, "");
            let _ = nvs.set_u32(NVS_KEY_OTA_TGT, 0);
        }
    }

    pub fn handle_offer(
        &mut self,
        payload: &[u8],
        client: &mut EspMqttClient<'_>,
        msg_gen: &mut MsgIdGen,
        mode: &'static str,
        synthetic: bool,
    ) {
        let offer: OtaOfferManifest = match serde_json::from_slice(payload) {
            Ok(v) => v,
            Err(e) => {
                log::warn!("Gagal mengurai manifes ota/offer: {e}");
                return;
            }
        };

        log::info!(
            "Menerima ota/offer campaign={} target={} ({}) size={}B chunks={}",
            offer.campaign_id,
            offer.fw_version,
            offer.fw_version_code,
            offer.fw_size_byte,
            offer.chunk_count
        );

        self.publish_status(
            client,
            msg_gen,
            mode,
            synthetic,
            &offer.campaign_id,
            "OFFERED",
            0,
            offer.chunk_count,
            None,
            None,
        );

        if offer.chunk_encoding != "base64" {
            self.publish_status(
                client,
                msg_gen,
                mode,
                synthetic,
                &offer.campaign_id,
                "FAILED",
                0,
                offer.chunk_count,
                Some("encoding_tidak_didukung"),
                Some("chunk_encoding harus base64"),
            );
            return;
        }

        if FW_VERSION_CODE < offer.min_fw_version_code
            || (!offer.allow_downgrade && offer.fw_version_code <= FW_VERSION_CODE)
        {
            self.publish_status(
                client,
                msg_gen,
                mode,
                synthetic,
                &offer.campaign_id,
                "FAILED",
                0,
                offer.chunk_count,
                Some("versi_turun"),
                Some("fw_version_code ditolak oleh aturan anti-downgrade"),
            );
            return;
        }

        let target_part = unsafe { esp::esp_ota_get_next_update_partition(core::ptr::null()) };
        if target_part.is_null() {
            self.publish_status(
                client,
                msg_gen,
                mode,
                synthetic,
                &offer.campaign_id,
                "FAILED",
                0,
                offer.chunk_count,
                Some("partisi_tidak_ada"),
                Some("Tidak ada slot OTA pasif di tabel partisi"),
            );
            return;
        }

        let slot_bytes = unsafe { (*target_part).size as usize };
        if offer.fw_size_byte == 0 || offer.fw_size_byte > slot_bytes {
            self.publish_status(
                client,
                msg_gen,
                mode,
                synthetic,
                &offer.campaign_id,
                "FAILED",
                0,
                offer.chunk_count,
                Some("ukuran_melebihi_slot"),
                Some("fw_size_byte melebihi kapasitas partisi pasif"),
            );
            return;
        }

        let mut handle: esp::esp_ota_handle_t = 0;
        let rc = unsafe {
            esp::esp_ota_begin(
                target_part,
                esp::OTA_WITH_SEQUENTIAL_WRITES as usize,
                &mut handle,
            )
        };
        if rc != esp::ESP_OK {
            self.publish_status(
                client,
                msg_gen,
                mode,
                synthetic,
                &offer.campaign_id,
                "FAILED",
                0,
                offer.chunk_count,
                Some("ota_begin_gagal"),
                Some(&format!("esp_ota_begin error {rc}")),
            );
            return;
        }

        self.active = Some(ActiveDownload {
            campaign_id: offer.campaign_id.clone(),
            fw_sha256: offer.fw_sha256.to_lowercase(),
            fw_size_byte: offer.fw_size_byte,
            chunk_count: offer.chunk_count,
            next_chunk_index: 0,
            bytes_written: 0,
            timeout_unduh_s: offer.timeout_unduh_s.max(10),
            timeout_self_test_s: offer.timeout_self_test_s.max(10),
            target_version_code: offer.fw_version_code,
            started_at: Instant::now(),
            ota_handle: handle,
            target_partition: target_part,
            hasher: Sha256::new(),
        });

        self.publish_status(
            client,
            msg_gen,
            mode,
            synthetic,
            &offer.campaign_id,
            "DOWNLOADING",
            0,
            offer.chunk_count,
            None,
            None,
        );
    }

    pub fn handle_chunk(
        &mut self,
        payload: &[u8],
        client: &mut EspMqttClient<'_>,
        nvs: &mut EspNvs<NvsDefault>,
        msg_gen: &mut MsgIdGen,
        mode: &'static str,
        synthetic: bool,
    ) {
        let chunk: OtaChunkMessage = match serde_json::from_slice(payload) {
            Ok(v) => v,
            Err(e) => {
                log::warn!("Gagal mengurai ota/chunk: {e}");
                return;
            }
        };

        let Some(dl) = self.active.as_mut() else {
            if self
                .last_nack_at
                .map(|t| t.elapsed() >= Duration::from_secs(3))
                .unwrap_or(true)
            {
                self.last_nack_at = Some(Instant::now());
                self.publish_ack(
                    client,
                    msg_gen,
                    mode,
                    synthetic,
                    &chunk.campaign_id,
                    chunk.chunk_index,
                    "nack",
                );
            }
            return;
        };

        if dl.campaign_id != chunk.campaign_id || chunk.chunk_index != dl.next_chunk_index {
            if self
                .last_nack_at
                .map(|t| t.elapsed() >= Duration::from_secs(3))
                .unwrap_or(true)
            {
                self.last_nack_at = Some(Instant::now());
                self.publish_ack(
                    client,
                    msg_gen,
                    mode,
                    synthetic,
                    &chunk.campaign_id,
                    chunk.chunk_index,
                    "nack",
                );
            }
            return;
        }

        let raw_bytes = match BASE64.decode(chunk.data_b64.as_bytes()) {
            Ok(b) => b,
            Err(_) => {
                self.publish_ack(
                    client,
                    msg_gen,
                    mode,
                    synthetic,
                    &chunk.campaign_id,
                    chunk.chunk_index,
                    "nack",
                );
                return;
            }
        };

        let actual_chunk_sha = format!("{:x}", Sha256::digest(&raw_bytes));
        if actual_chunk_sha != chunk.chunk_sha256.to_lowercase() {
            self.publish_ack(
                client,
                msg_gen,
                mode,
                synthetic,
                &chunk.campaign_id,
                chunk.chunk_index,
                "hash_mismatch",
            );
            return;
        }

        let write_rc = unsafe {
            esp::esp_ota_write(dl.ota_handle, raw_bytes.as_ptr() as *const _, raw_bytes.len())
        };
        if write_rc != esp::ESP_OK {
            let cid = dl.campaign_id.clone();
            let total = dl.chunk_count;
            let recvd = dl.next_chunk_index;
            let handle = dl.ota_handle;
            unsafe {
                esp::esp_ota_abort(handle);
            }
            self.active = None;
            self.publish_status(
                client,
                msg_gen,
                mode,
                synthetic,
                &cid,
                "FAILED",
                recvd,
                total,
                Some("flash_write_gagal"),
                Some(&format!("esp_ota_write error {write_rc}")),
            );
            return;
        }

        dl.hasher.update(&raw_bytes);
        dl.bytes_written += raw_bytes.len();
        dl.next_chunk_index += 1;

        let recvd = dl.next_chunk_index;
        let total = dl.chunk_count;
        let cid = dl.campaign_id.clone();

        self.publish_ack(
            client,
            msg_gen,
            mode,
            synthetic,
            &cid,
            chunk.chunk_index,
            "ok",
        );

        // Terbitkan progres periodik (tiap 4 chunk atau akhir unduhan) agar antrean MQTT tidak penuh
        if recvd % 4 == 0 || recvd == total {
            self.publish_status(
                client,
                msg_gen,
                mode,
                synthetic,
                &cid,
                "DOWNLOADING",
                recvd,
                total,
                None,
                None,
            );
        }

        if recvd == total {
            self.finalize_download(client, nvs, msg_gen, mode, synthetic);
        }
    }

    fn finalize_download(
        &mut self,
        client: &mut EspMqttClient<'_>,
        nvs: &mut EspNvs<NvsDefault>,
        msg_gen: &mut MsgIdGen,
        mode: &'static str,
        synthetic: bool,
    ) {
        let Some(dl) = self.active.take() else {
            return;
        };

        self.publish_status(
            client,
            msg_gen,
            mode,
            synthetic,
            &dl.campaign_id,
            "VERIFYING",
            dl.next_chunk_index,
            dl.chunk_count,
            None,
            None,
        );

        let full_sha = format!("{:x}", dl.hasher.finalize());
        if dl.bytes_written != dl.fw_size_byte || full_sha != dl.fw_sha256 {
            unsafe {
                esp::esp_ota_abort(dl.ota_handle);
            }
            self.publish_status(
                client,
                msg_gen,
                mode,
                synthetic,
                &dl.campaign_id,
                "FAILED",
                dl.next_chunk_index,
                dl.chunk_count,
                Some("hash_tidak_cocok"),
                Some("SHA-256 atau ukuran total firmware tidak sesuai manifes"),
            );
            return;
        }

        let end_rc = unsafe { esp::esp_ota_end(dl.ota_handle) };
        if end_rc != esp::ESP_OK {
            self.publish_status(
                client,
                msg_gen,
                mode,
                synthetic,
                &dl.campaign_id,
                "FAILED",
                dl.next_chunk_index,
                dl.chunk_count,
                Some("ota_end_gagal"),
                Some(&format!("esp_ota_end error {end_rc}")),
            );
            return;
        }

        let boot_rc = unsafe { esp::esp_ota_set_boot_partition(dl.target_partition) };
        if boot_rc != esp::ESP_OK {
            self.publish_status(
                client,
                msg_gen,
                mode,
                synthetic,
                &dl.campaign_id,
                "FAILED",
                dl.next_chunk_index,
                dl.chunk_count,
                Some("set_boot_gagal"),
                Some(&format!("esp_ota_set_boot_partition error {boot_rc}")),
            );
            return;
        }

        let _ = nvs.set_str(NVS_KEY_OTA_CID, &dl.campaign_id);
        let _ = nvs.set_u32(NVS_KEY_OTA_TGT, dl.target_version_code);
        let _ = nvs.set_u32(NVS_KEY_OTA_ST_S, dl.timeout_self_test_s as u32);

        self.publish_status(
            client,
            msg_gen,
            mode,
            synthetic,
            &dl.campaign_id,
            "READY_TO_BOOT",
            dl.next_chunk_index,
            dl.chunk_count,
            None,
            None,
        );
        self.publish_status(
            client,
            msg_gen,
            mode,
            synthetic,
            &dl.campaign_id,
            "REBOOTING",
            dl.next_chunk_index,
            dl.chunk_count,
            None,
            None,
        );
        log::info!(
            "OTA siap boot (campaign={}), perangkat akan restart dalam 1.5 detik...",
            dl.campaign_id
        );
        self.pending_reboot_at = Some(Instant::now() + Duration::from_millis(1500));
    }

    /// Pemeriksaan pewaktu `timeout_unduh_s`, `timeout_self_test_s`, dan restart tertunda.
    pub fn tick(
        &mut self,
        client: &mut EspMqttClient<'_>,
        msg_gen: &mut MsgIdGen,
        mode: &'static str,
        synthetic: bool,
    ) {
        if let Some(t_reboot) = self.pending_reboot_at {
            if Instant::now() >= t_reboot {
                unsafe { esp::esp_restart() };
            }
        }

        if let Some(dl) = self.active.as_ref() {
            if dl.started_at.elapsed() >= Duration::from_secs(dl.timeout_unduh_s) {
                let dl = self.active.take().unwrap();
                unsafe {
                    esp::esp_ota_abort(dl.ota_handle);
                }
                self.publish_status(
                    client,
                    msg_gen,
                    mode,
                    synthetic,
                    &dl.campaign_id,
                    "FAILED",
                    dl.next_chunk_index,
                    dl.chunk_count,
                    Some("unduh_tidak_lengkap"),
                    Some("Batas waktu timeout_unduh_s terlampaui"),
                );
            }
        }

        if let Some(t0) = self.self_test_started_at {
            if self.pending_self_test_cid.is_some()
                && t0.elapsed() >= Duration::from_secs(self.self_test_timeout_s)
            {
                log::error!("Timeout SELF_TEST tercapai! Melakukan rollback...");
                unsafe { esp::esp_ota_mark_app_invalid_rollback_and_reboot() };
            }
        }
    }

    fn publish_status(
        &self,
        client: &mut EspMqttClient<'_>,
        msg_gen: &mut MsgIdGen,
        mode: &'static str,
        synthetic: bool,
        campaign_id: &str,
        state: &'static str,
        chunks_received: u32,
        chunk_total: u32,
        error_code: Option<&'static str>,
        error_message: Option<&str>,
    ) {
        let body = OtaStatusBody {
            campaign_id: campaign_id.to_string(),
            state,
            chunks_received,
            chunk_total,
            error_code,
            error_message: error_message.map(|s| s.chars().take(200).collect()),
            slot_aktif: running_slot_label(),
        };
        if let Ok(bytes) = serialize_bounded(msg_gen, mode, synthetic, body) {
            if let Err(e) = client.publish(&topic("ota/status"), QoS::AtLeastOnce, false, &bytes) {
                log::warn!("Gagal menerbitkan ota/status ({state}): {e}");
            }
        }
    }

    fn publish_ack(
        &self,
        client: &mut EspMqttClient<'_>,
        msg_gen: &mut MsgIdGen,
        mode: &'static str,
        synthetic: bool,
        campaign_id: &str,
        chunk_index: u32,
        status: &'static str,
    ) {
        let body = OtaAckBody {
            campaign_id: campaign_id.to_string(),
            chunk_index,
            status,
        };
        if let Ok(bytes) = serialize_bounded(msg_gen, mode, synthetic, body) {
            let _ = client.publish(&topic("ota/ack"), QoS::AtLeastOnce, false, &bytes);
        }
    }
}
