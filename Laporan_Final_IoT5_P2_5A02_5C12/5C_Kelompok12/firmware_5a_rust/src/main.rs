//! Firmware ESP32 (Rust std) untuk Kelas 5A — terintegrasi penuh dengan Platform Kelas 5C.
//!
//! Fitur wajib yang diimplementasikan:
//! - Amplop v1.0 + `boot_id` persisten di NVS (`{device_id}-b{boot_id}-{counter}`)
//! - SNTP UTC (`ts_sync`) + fallback `false` bila belum sinkron
//! - Wi-Fi + MQTT TLS 8883 (X.509 bundle) ke EMQX Cloud 5C
//! - 3 keadaan `state/online` (`boot`, `heartbeat` 60s, `shutdown` via tombol BOOT GPIO0, `will` via LWT)
//! - `telemetry/inference` (QoS 1, model P2 6-gas + confidence softmax + latensi us)
//! - `telemetry/raw` (QoS 0, 4 kanal ADC1 GPIO32..35 atau pola replay D2)
//! - `telemetry/health` (QoS 1) & `event/alarm` (QoS 1, jeda min 10 detik per jenis)
//! - Agen OTA 10 keadaan lengkap (`ota/offer`, `ota/chunk` -> `ota/ack`, `ota/status`, dual slot A/B + rollback)

mod config;
mod inference;
mod kontrak;
mod ota;

use std::sync::mpsc;
use std::thread;
use std::time::{Duration, Instant};

use esp_idf_svc::eventloop::EspSystemEventLoop;
use esp_idf_svc::hal::adc::attenuation;
use esp_idf_svc::hal::adc::oneshot::config::{AdcChannelConfig, Calibration, Resolution};
use esp_idf_svc::hal::adc::oneshot::{AdcChannelDriver, AdcDriver};
use esp_idf_svc::hal::gpio::{PinDriver, Pull};
use esp_idf_svc::hal::peripherals::Peripherals;
use esp_idf_svc::log::EspLogger;
use esp_idf_svc::mqtt::client::{
    EspMqttClient, EventPayload, LwtConfiguration, MqttClientConfiguration, QoS,
};
use esp_idf_svc::nvs::{EspDefaultNvsPartition, EspNvs};
use esp_idf_svc::sntp::EspSntp;
use esp_idf_svc::wifi::{AuthMethod, BlockingWifi, ClientConfiguration, Configuration, EspWifi};

use crate::config::{
    topic, MsgIdGen, DEFAULT_MODE, DEFAULT_SYNTHETIC, DEVICE_ID, HEALTH_HEARTBEAT_S,
    INFERENCE_INTERVAL_MS, MQTT_PASSWORD, MQTT_URL, MQTT_USERNAME, RAW_INTERVAL_MS, WIFI_PASSWORD,
    WIFI_SSID,
};
use crate::inference::{run_p2_inference, GasSensorAdc, MODEL_ID, MODEL_SHA256, SENSOR_CHANNELS};
use crate::kontrak::{
    serialize_bounded, EventAlarmBody, StateOnlineBody, TelemetryHealthBody,
    TelemetryInferenceBody, TelemetryRawBody,
};
use crate::ota::{reset_reason_str, running_slot_label, OtaAgent};

enum MqttRxEvent {
    Connected(bool),
    Disconnected,
    Message { topic: String, data: Vec<u8> },
}

fn connect_wifi(
    wifi: &mut BlockingWifi<EspWifi<'static>>,
    ssid: &str,
    password: &str,
) -> anyhow::Result<()> {
    let auth_method = if password.is_empty() {
        AuthMethod::None
    } else {
        AuthMethod::WPA2Personal
    };
    wifi.set_configuration(&Configuration::Client(ClientConfiguration {
        ssid: ssid.try_into().map_err(|_| anyhow::anyhow!("SSID terlalu panjang"))?,
        password: password
            .try_into()
            .map_err(|_| anyhow::anyhow!("Password Wi-Fi terlalu panjang"))?,
        auth_method,
        ..Default::default()
    }))?;
    wifi.start()?;
    log::info!("Menghubungkan ke Wi-Fi SSID '{ssid}'...");
    wifi.connect()?;
    wifi.wait_netif_up()?;
    let ip_info = wifi.wifi().sta_netif().get_ip_info()?;
    log::info!("Wi-Fi terhubung! IP={}", ip_info.ip);
    Ok(())
}

fn main() -> anyhow::Result<()> {
    esp_idf_svc::sys::link_patches();
    EspLogger::initialize_default();

    // Jalankan di thread khusus ber-stack 32 KB agar terhindar dari stack overflow task `main`
    let handle = thread::Builder::new()
        .name("app-main".to_string())
        .stack_size(32 * 1024)
        .spawn(run_app)?;
    handle
        .join()
        .map_err(|_| anyhow::anyhow!("Thread app-main mengalami panic"))?
}

fn run_app() -> anyhow::Result<()> {

    let mode: &'static str = if DEFAULT_MODE == "live" {
        "live"
    } else {
        "replay"
    };
    let synthetic = DEFAULT_SYNTHETIC;
    let slot_aktif = running_slot_label();

    log::info!(
        "Booting Node 5A (Rust std) device={} tenant={} fw={} slot={} mode={} synthetic={}",
        DEVICE_ID,
        config::TENANT,
        config::FW_VERSION,
        slot_aktif,
        mode,
        synthetic
    );

    let peripherals = Peripherals::take()?;
    let sys_loop = EspSystemEventLoop::take()?;
    let nvs_partition = EspDefaultNvsPartition::take()?;

    // 1. NVS: inkremen `boot_id` persisten untuk keunikan `msg_id`
    let mut nvs = EspNvs::new(nvs_partition.clone(), "iot5_5a", true)?;
    let boot_id = nvs.get_u32("boot_id")?.unwrap_or(0).wrapping_add(1);
    nvs.set_u32("boot_id", boot_id)?;
    let mut msg_gen = MsgIdGen::new(boot_id);
    log::info!("NVS boot_id={boot_id}");

    // 2. Tombol BOOT (GPIO0) untuk uji graceful shutdown -> status offline / alasan shutdown
    let mut boot_btn = PinDriver::input(peripherals.pins.gpio0)?;
    boot_btn.set_pull(Pull::Up)?;

    // 3. Inisialisasi ADC1 4 kanal (GPIO32..35)
    let adc1 = AdcDriver::new(peripherals.adc1)?;
    let adc_cfg = AdcChannelConfig {
        attenuation: attenuation::DB_11,
        resolution: Resolution::Resolution12Bit,
        calibration: Calibration::None,
    };
    let mut ch0 = AdcChannelDriver::new(&adc1, peripherals.pins.gpio32, &adc_cfg)?;
    let mut ch1 = AdcChannelDriver::new(&adc1, peripherals.pins.gpio33, &adc_cfg)?;
    let mut ch2 = AdcChannelDriver::new(&adc1, peripherals.pins.gpio34, &adc_cfg)?;
    let mut ch3 = AdcChannelDriver::new(&adc1, peripherals.pins.gpio35, &adc_cfg)?;
    let mut gas_adc = GasSensorAdc::new(Box::new(move || {
        [
            ch0.read_raw().unwrap_or(0),
            ch1.read_raw().unwrap_or(0),
            ch2.read_raw().unwrap_or(0),
            ch3.read_raw().unwrap_or(0),
        ]
    }));

    // 4. Wi-Fi & SNTP UTC
    let mut wifi = BlockingWifi::wrap(
        EspWifi::new(peripherals.modem, sys_loop.clone(), Some(nvs_partition))?,
        sys_loop,
    )?;
    connect_wifi(&mut wifi, WIFI_SSID, WIFI_PASSWORD)?;

    let _sntp = EspSntp::new_default()?;
    for _ in 0..20 {
        if config::utc_now_iso_and_sync().1 {
            log::info!("SNTP UTC tersinkronisasi: {}", config::utc_now_iso_and_sync().0);
            break;
        }
        thread::sleep(Duration::from_millis(250));
    }

    // 5. Bangun payload LWT (`state/online` QoS 1 retain=true) & klien MQTT TLS 8883
    let online_topic = topic("state/online");
    let lwt_payload = serialize_bounded(
        &mut msg_gen,
        mode,
        synthetic,
        StateOnlineBody {
            status: "offline",
            alasan: "will",
            slot_aktif,
        },
    )?;

    let mqtt_cfg = MqttClientConfiguration {
        client_id: Some(DEVICE_ID),
        username: Some(MQTT_USERNAME),
        password: Some(MQTT_PASSWORD),
        crt_bundle_attach: Some(esp_idf_svc::sys::esp_crt_bundle_attach),
        keep_alive_interval: Some(Duration::from_secs(30)),
        buffer_size: 4608,
        out_buffer_size: 4608,
        network_timeout: Duration::from_secs(10),
        lwt: Some(LwtConfiguration {
            topic: &online_topic,
            payload: &lwt_payload,
            qos: QoS::AtLeastOnce,
            retain: true,
        }),
        ..Default::default()
    };

    let (mut mqtt_client, mut mqtt_conn) = EspMqttClient::new(MQTT_URL, &mqtt_cfg)?;
    let (tx, rx) = mpsc::channel::<MqttRxEvent>();

    thread::Builder::new()
        .name("mqtt-rx".to_string())
        .stack_size(8192)
        .spawn(move || loop {
            match mqtt_conn.next() {
                Ok(event) => match event.payload() {
                    EventPayload::Connected(session_present) => {
                        let _ = tx.send(MqttRxEvent::Connected(session_present));
                    }
                    EventPayload::Disconnected => {
                        let _ = tx.send(MqttRxEvent::Disconnected);
                    }
                    EventPayload::Received { topic, data, .. } => {
                        if let Some(t) = topic {
                            let _ = tx.send(MqttRxEvent::Message {
                                topic: t.to_string(),
                                data: data.to_vec(),
                            });
                        }
                    }
                    EventPayload::Error(err) => {
                        log::warn!("MQTT internal error: {err:?}");
                    }
                    _ => {}
                },
                Err(e) => {
                    log::warn!("MQTT connection loop error: {e}");
                    thread::sleep(Duration::from_millis(500));
                }
            }
        })?;

    let topic_offer = topic("ota/offer");
    let topic_chunk = topic("ota/chunk");
    let topic_inf = topic("telemetry/inference");
    let topic_raw = topic("telemetry/raw");
    let topic_health = topic("telemetry/health");
    let topic_alarm = topic("event/alarm");

    let mut ota_agent = OtaAgent::new();
    let mut connected = false;
    let mut ever_connected = false;
    let mut reconnect_count: u32 = 0;
    let mut publish_fail_count: u32 = 0;

    let mut last_inf = Instant::now();
    let mut last_raw = Instant::now();
    let mut last_health = Instant::now();
    let mut last_heap_alarm: Option<Instant> = None;

    loop {
        // Proses semua antrean event MQTT (connect, disconnect, ota/offer, ota/chunk)
        while let Ok(evt) = rx.try_recv() {
            match evt {
                MqttRxEvent::Connected(session_present) => {
                    log::info!("MQTT TLS terhubung (session_present={session_present})");
                    connected = true;
                    if ever_connected {
                        reconnect_count = reconnect_count.saturating_add(1);
                    }
                    ever_connected = true;

                    if let Err(e) = mqtt_client.subscribe(&topic_offer, QoS::AtLeastOnce) {
                        log::error!("Gagal subscribe {topic_offer}: {e}");
                    }
                    if let Err(e) = mqtt_client.subscribe(&topic_chunk, QoS::AtLeastOnce) {
                        log::error!("Gagal subscribe {topic_chunk}: {e}");
                    }

                    if let Ok(bytes) = serialize_bounded(
                        &mut msg_gen,
                        mode,
                        synthetic,
                        StateOnlineBody {
                            status: "online",
                            alasan: "boot",
                            slot_aktif,
                        },
                    ) {
                        let _ = mqtt_client.publish(&online_topic, QoS::AtLeastOnce, true, &bytes);
                    }

                    ota_agent.handle_post_connect(
                        &mut mqtt_client,
                        &mut nvs,
                        &mut msg_gen,
                        mode,
                        synthetic,
                    );
                }
                MqttRxEvent::Disconnected => {
                    log::warn!("MQTT terputus");
                    connected = false;
                }
                MqttRxEvent::Message {
                    topic: msg_topic,
                    data,
                } => {
                    if msg_topic == topic_offer {
                        ota_agent.handle_offer(
                            &data,
                            &mut mqtt_client,
                            &mut msg_gen,
                            mode,
                            synthetic,
                        );
                    } else if msg_topic == topic_chunk {
                        ota_agent.handle_chunk(
                            &data,
                            &mut mqtt_client,
                            &mut nvs,
                            &mut msg_gen,
                            mode,
                            synthetic,
                        );
                    }
                }
            }
        }

        // Cek tombol BOOT (GPIO0 ditekan -> graceful shutdown sesuai D1)
        if boot_btn.is_low() && connected {
            log::info!("Tombol BOOT ditekan: mengirim graceful shutdown...");
            if let Ok(bytes) = serialize_bounded(
                &mut msg_gen,
                mode,
                synthetic,
                StateOnlineBody {
                    status: "offline",
                    alasan: "shutdown",
                    slot_aktif,
                },
            ) {
                let _ = mqtt_client.publish(&online_topic, QoS::AtLeastOnce, true, &bytes);
            }
            thread::sleep(Duration::from_millis(600));
            drop(mqtt_client);
            log::info!("MQTT diputus terkendali (alasan: shutdown). Tekan EN untuk boot ulang.");
            loop {
                thread::sleep(Duration::from_secs(60));
            }
        }

        if connected {
            ota_agent.tick(&mut mqtt_client, &mut msg_gen, mode, synthetic);
            let ota_busy = ota_agent.is_downloading();

            // 1. telemetry/raw (QoS 0, retain false) — dijeda saat OTA mengunduh agar tidak berebut bandwidth/flash
            if !ota_busy && last_raw.elapsed() >= Duration::from_millis(RAW_INTERVAL_MS.max(100)) {
                last_raw = Instant::now();
                let sample = gas_adc.read_sample(mode);
                if let Ok(bytes) = serialize_bounded(
                    &mut msg_gen,
                    mode,
                    synthetic,
                    TelemetryRawBody {
                        kanal: SENSOR_CHANNELS.to_vec(),
                        nilai_adc: sample.adc.to_vec(),
                        nilai_satuan: "LSB",
                        resistansi_kohm: Some(sample.resistansi_kohm.to_vec()),
                        suhu_c: None,
                        kelembapan_rh: None,
                    },
                ) {
                    if let Err(e) = mqtt_client.publish(&topic_raw, QoS::AtMostOnce, false, &bytes)
                    {
                        publish_fail_count = publish_fail_count.saturating_add(1);
                        log::warn!("Gagal terbit telemetry/raw: {e}");
                    }
                }
            }

            // 2. telemetry/inference (QoS 1, retain false)
            if !ota_busy
                && last_inf.elapsed() >= Duration::from_millis(INFERENCE_INTERVAL_MS.max(1000))
            {
                last_inf = Instant::now();
                let sample = gas_adc.read_sample(mode);
                let out = run_p2_inference(&sample);
                let label_idx = out.label_idx;
                let conf = out.confidence;
                let nilai_ppm = out.nilai_ppm;
                let lat_us = out.latensi_us;
                if let Ok(bytes) = serialize_bounded(
                    &mut msg_gen,
                    mode,
                    synthetic,
                    TelemetryInferenceBody {
                        model_id: MODEL_ID,
                        model_sha256: MODEL_SHA256,
                        tugas: "klasifikasi",
                        label_idx,
                        label: None,
                        skor: out.skor,
                        confidence: Some(conf),
                        nilai: Some(nilai_ppm),
                        nilai_satuan: Some("ppm"),
                        latensi_inferensi_us: lat_us,
                        sumber_cuplikan: sample.sumber_cuplikan,
                        slot_aktif,
                    },
                ) {
                    if let Err(e) = mqtt_client.publish(&topic_inf, QoS::AtLeastOnce, false, &bytes)
                    {
                        publish_fail_count = publish_fail_count.saturating_add(1);
                        log::warn!("Gagal terbit telemetry/inference: {e}");
                    } else {
                        log::info!(
                            "Inferensi label_idx={} conf={:.3} latensi={}us",
                            label_idx,
                            conf,
                            lat_us
                        );
                    }
                }
            }

            // 3. telemetry/health & heartbeat state/online setiap 60 detik (QoS 1)
            if !ota_busy && last_health.elapsed() >= Duration::from_secs(HEALTH_HEARTBEAT_S.max(10))
            {
                last_health = Instant::now();
                let free_heap = unsafe { esp_idf_svc::sys::esp_get_free_heap_size() };
                let rssi_dbm = unsafe {
                    let mut ap_info = esp_idf_svc::sys::wifi_ap_record_t::default();
                    if esp_idf_svc::sys::esp_wifi_sta_get_ap_info(&mut ap_info)
                        == esp_idf_svc::sys::ESP_OK
                    {
                        (ap_info.rssi as i32).clamp(-120, 0)
                    } else {
                        -70
                    }
                };

                if let Ok(bytes) = serialize_bounded(
                    &mut msg_gen,
                    mode,
                    synthetic,
                    TelemetryHealthBody {
                        heap_bebas_byte: free_heap,
                        rssi_dbm,
                        reconnect_count,
                        publish_gagal_count: publish_fail_count,
                        reset_reason: reset_reason_str(),
                        slot_aktif,
                    },
                ) {
                    if let Err(e) =
                        mqtt_client.publish(&topic_health, QoS::AtLeastOnce, false, &bytes)
                    {
                        publish_fail_count = publish_fail_count.saturating_add(1);
                        log::warn!("Gagal terbit telemetry/health: {e}");
                    }
                }

                if let Ok(bytes) = serialize_bounded(
                    &mut msg_gen,
                    mode,
                    synthetic,
                    StateOnlineBody {
                        status: "online",
                        alasan: "heartbeat",
                        slot_aktif,
                    },
                ) {
                    let _ = mqtt_client.publish(&online_topic, QoS::AtLeastOnce, true, &bytes);
                }

                // Cek alarm HEAP_LOW (< 40 KB) dengan jeda minimum 10 detik
                if free_heap < 40_960
                    && last_heap_alarm
                        .map(|t| t.elapsed() >= Duration::from_secs(10))
                        .unwrap_or(true)
                {
                    last_heap_alarm = Some(Instant::now());
                    if let Ok(bytes) = serialize_bounded(
                        &mut msg_gen,
                        mode,
                        synthetic,
                        EventAlarmBody {
                            jenis: "HEAP_LOW",
                            tingkat: "peringatan",
                            nilai_pemicu: Some(free_heap as f64),
                            ambang: Some(40_960.0),
                            pesan: format!("Heap bebas rendah: {free_heap} byte"),
                        },
                    ) {
                        let _ = mqtt_client.publish(&topic_alarm, QoS::AtLeastOnce, false, &bytes);
                    }
                }
            }
        }

        thread::sleep(Duration::from_millis(20));
    }
}
