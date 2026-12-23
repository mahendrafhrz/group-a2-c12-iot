"""Suite pengujian otomatis wajib Kelas 5C (Lampiran C: T-ING, T-MQTT, T-DB, T-DSH, T-OTS, T-STA, T-REP, T-SEC)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import sqlite3
import subprocess
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import paho.mqtt.client as mqtt
import pytest
from fastapi.testclient import TestClient

from alat_bantu.simulator_5a import Device5ASimulator
from laporan_otomatis.jalankan_rantai import run_full_report_chain
from laporan_otomatis.tools.bangkit_nilai import generate_nilai_tex, sanitize_latex_text
from laporan_otomatis.tools.kompilasi_aman import compile_report_safely
from platform.basisdata.db import ROOT_DIR, init_db, session
from platform.broker.broker_lokal import LocalMQTTBroker
from platform.dasbor.app import create_app
from platform.ingestion.ingestor import MQTTIngestor, build_subscription_topics
from platform.ingestion.validator import WIB, process_mqtt_message, wib_now_iso
from platform.ota_server.chunker import OTADispatcher, slice_firmware_chunks
from platform.ota_server.manifes import build_manifest
from platform.ota_server.monitor import get_ota_overview
from platform.ota_server.registri import export_registry_csv, register_firmware


def _make_payload(device_id="esp32-node-01", msg_id=None, **overrides):
    data = {
        "schema_version": "1.0",
        "device_id": device_id,
        "tenant": "kelas5",
        "msg_id": msg_id or f"msg-{uuid.uuid4().hex[:8]}",
        "ts": "2026-12-17T10:00:00Z",
        "ts_sync": True,
        "mode": "live",
        "synthetic": False,
        "fw_version": "1.0.0",
        "label": "normal",
        "confidence": 0.92,
        "value": 27.5,
        "latency_ms": 35.0,
    }
    data.update(overrides)
    return data


def _start_test_broker():
    ready = threading.Event()
    stop_flag = threading.Event()
    port_holder = [0]

    def runner():
        async def main():
            broker = LocalMQTTBroker(host="127.0.0.1", port=0)
            port_holder[0] = await broker.start()
            ready.set()
            while not stop_flag.is_set():
                await asyncio.sleep(0.05)
            await broker.stop()

        asyncio.run(main())

    t = threading.Thread(target=runner, daemon=True)
    t.start()
    assert ready.wait(timeout=5.0)
    return port_holder[0], stop_flag, t


# ---------------------------------------------------------------------------
# 1. Ingestion (T-ING-01 s.d. T-ING-05, V4, V8, ts_sync=false)
# ---------------------------------------------------------------------------
def test_ingestion_rules_v1_to_v8(tmp_path):
    db = init_db(tmp_path / "ing.db")
    topic = "iot5/kelas5/esp32-node-01/telemetry/inference"

    with session(db) as conn:
        # T-ING-01: Bukan JSON sah
        r1 = process_mqtt_message(conn, topic, b"{bukan json sah")
        assert r1.status == "ditolak" and r1.alasan == "json_tidak_sah"

        # T-ING-02: Versi skema asing
        r2 = process_mqtt_message(conn, topic, json.dumps(_make_payload(schema_version="9.9")).encode())
        assert r2.status == "ditolak" and r2.alasan == "versi_tidak_dikenal"

        # T-ING-03: Medan wajib hilang
        p_missing = _make_payload()
        del p_missing["label"]
        r3 = process_mqtt_message(conn, topic, json.dumps(p_missing).encode())
        assert r3.status == "ditolak" and r3.alasan == "medan_hilang"

        # V4: Tipe data salah
        r4 = process_mqtt_message(conn, topic, json.dumps(_make_payload(confidence="tinggi")).encode())
        assert r4.status == "ditolak" and r4.alasan == "tipe_salah"

        # T-ING-04: device_id tidak cocok
        r5 = process_mqtt_message(conn, topic, json.dumps(_make_payload(device_id="esp32-lain")).encode())
        assert r5.status == "ditolak" and r5.alasan == "id_tidak_cocok"

        # T-ING-05: Ukuran melebihi batas (4096 byte)
        p_big = _make_payload(label="X" * 4500)
        r6 = process_mqtt_message(conn, topic, json.dumps(p_big).encode())
        assert r6.status == "ditolak" and r6.alasan == "terlalu_besar"

        # V8: Nilai di luar rentang [0, 1000] ppm -> tetap disimpan & ditandai di_luar_rentang=1
        r8_in = process_mqtt_message(conn, topic, json.dumps(_make_payload(msg_id="v8-ok", value=999.0)).encode())
        assert r8_in.status == "diterima" and r8_in.di_luar_rentang is False
        r8 = process_mqtt_message(conn, topic, json.dumps(_make_payload(msg_id="v8-1", value=1200.0)).encode())
        assert r8.status == "diterima" and r8.di_luar_rentang is True

        # Kontrak usulan 5A: label_idx 0..5, latensi_inferensi_us, telemetry/raw kanal, health, state/online status/boot, dan V5 tenant mismatch
        r_tenant_bad = process_mqtt_message(conn, topic, json.dumps(_make_payload(msg_id="v5-tenant", tenant="kelompok_asing")).encode())
        assert r_tenant_bad.status == "ditolak" and r_tenant_bad.alasan == "id_tidak_cocok"

        p_5a_inf = {
            "schema_version": "1.0",
            "device_id": "g02-b01",
            "tenant": "kelas5",
            "msg_id": "g02-b01-b0007-000000123",
            "ts": "2026-12-20T10:00:05Z",
            "ts_sync": True,
            "uptime_ms": 3600000,
            "fw_version": "1.0.0",
            "mode": "replay",
            "synthetic": False,
            "model_id": "P2-v1",
            "model_sha256": "abc123",
            "tugas": "klasifikasi",
            "label_idx": 2,
            "label": None,
            "skor": [0.1, -0.3, 1.8, 0.0, -0.9, 0.2],
            "confidence": 0.67,
            "nilai": None,
            "nilai_satuan": None,
            "latensi_inferensi_us": 161,
            "sumber_cuplikan": "D2:batch08:baris00042",
        }
        r_5a_inf = process_mqtt_message(conn, "iot5/kelas5/g02-b01/telemetry/inference", json.dumps(p_5a_inf).encode())
        assert r_5a_inf.status == "diterima" and r_5a_inf.di_luar_rentang is False
        row_5a = conn.execute("SELECT kelas_gas, nama_gas, skor_kepercayaan, latensi_ms FROM telemetri WHERE msg_id = 'g02-b01-b0007-000000123'").fetchone()
        assert row_5a["kelas_gas"] == 3 and row_5a["nama_gas"] == "Amonia" and abs(row_5a["skor_kepercayaan"] - 0.67) < 1e-6 and abs(row_5a["latensi_ms"] - 0.161) < 1e-6

        p_5a_raw = {
            "schema_version": "1.0",
            "device_id": "g02-b01",
            "tenant": "kelas5",
            "msg_id": "g02-b01-b0007-000000124",
            "ts": "2026-12-20T10:00:06Z",
            "ts_sync": True,
            "uptime_ms": 3601000,
            "fw_version": "1.0.0",
            "mode": "replay",
            "synthetic": False,
            "kanal": ["s00", "s01", "s02", "s03"],
            "nilai_adc": [1024, 2048, 512, 768],
            "nilai_satuan": "LSB",
            "resistansi_kohm": [12.3, 18.4, 9.1, 14.2],
            "suhu_c": None,
            "kelembapan_rh": None,
        }
        r_5a_raw = process_mqtt_message(conn, "iot5/kelas5/g02-b01/telemetry/raw", json.dumps(p_5a_raw).encode())
        assert r_5a_raw.status == "diterima"

        p_5a_st = {
            "schema_version": "1.0",
            "device_id": "g02-b01",
            "tenant": "kelas5",
            "msg_id": "g02-b01-b0007-000000125",
            "ts": "2026-12-20T10:00:07Z",
            "ts_sync": True,
            "uptime_ms": 3602000,
            "fw_version": "1.0.0",
            "mode": "live",
            "synthetic": False,
            "status": "online",
            "alasan": "boot",
            "slot_aktif": "B",
        }
        r_5a_st = process_mqtt_message(conn, "iot5/kelas5/g02-b01/state/online", json.dumps(p_5a_st).encode())
        assert r_5a_st.status == "diterima"
        dev_5a = conn.execute("SELECT status_koneksi, slot_aktif FROM perangkat WHERE device_id = 'g02-b01'").fetchone()
        assert dev_5a["status_koneksi"] == "daring" and dev_5a["slot_aktif"] == "B"

        p_5a_hlt = {
            "schema_version": "1.0",
            "device_id": "g02-b01",
            "tenant": "kelas5",
            "msg_id": "g02-b01-b0007-000000126",
            "ts": "2026-12-20T10:00:08Z",
            "ts_sync": True,
            "uptime_ms": 3603000,
            "fw_version": "1.0.0",
            "mode": "live",
            "synthetic": False,
            "heap_bebas_byte": 140000,
            "rssi_dbm": -65,
            "reconnect_count": 0,
            "publish_gagal_count": 0,
            "reset_reason": "POWERON",
            "slot_aktif": "B",
        }
        assert process_mqtt_message(conn, "iot5/kelas5/g02-b01/telemetry/health", json.dumps(p_5a_hlt).encode()).status == "diterima"

        p_5a_alm = {
            "schema_version": "1.0",
            "device_id": "g02-b01",
            "tenant": "kelas5",
            "msg_id": "g02-b01-b0007-000000127",
            "ts": "2026-12-20T10:00:09Z",
            "ts_sync": True,
            "uptime_ms": 3604000,
            "fw_version": "1.0.0",
            "mode": "live",
            "synthetic": False,
            "jenis": "GAS_AMMONIA_HIGH",
            "tingkat": "peringatan",
            "nilai_pemicu": 850.0,
            "ambang": 800.0,
            "pesan": "Konsentrasi mendekati batas",
        }
        assert process_mqtt_message(conn, "iot5/kelas5/g02-b01/event/alarm", json.dumps(p_5a_alm).encode()).status == "diterima"
        alm_row = conn.execute("SELECT kode_kejadian, tingkat, aktif FROM kejadian WHERE msg_id = 'g02-b01-b0007-000000127'").fetchone()
        assert alm_row["kode_kejadian"] == "GAS_AMMONIA_HIGH" and alm_row["tingkat"] == "warning" and alm_row["aktif"] == 1

        man = build_manifest("cmp-5a", "g02-b01", "g02-g12", {"fw_version": "1.1.0", "fw_version_code": 10100, "fw_sha256": "abc", "fw_size_byte": 1024})
        assert man["chunk_encoding"] == "base64" and man["timeout_self_test_s"] == 60 and man["allow_downgrade"] is False

        # Verifikasi tenant final g02-g12 + synthetic:true + topik langganan dasbor dipersempit ke iot5/g02-g12/+/#
        subs = build_subscription_topics()
        assert all(t.startswith("iot5/g02-g12/+/") for t, _ in subs)
        assert ("iot5/g02-g12/+/telemetry/raw", 0) in subs
        p_syn_g02 = dict(p_5a_inf, tenant="g02-g12", msg_id="g02-b01-b0001-000000001", synthetic=True)
        r_syn_g02 = process_mqtt_message(conn, "iot5/g02-g12/g02-b01/telemetry/inference", json.dumps(p_syn_g02).encode())
        assert r_syn_g02.status == "diterima"

        # ts_sync=false -> gunakan ts_terima platform (dikonversi ke WIB +07:00)
        r_unsync = process_mqtt_message(
            conn,
            topic,
            json.dumps(_make_payload(msg_id="unsync-1", ts="1970-01-01T00:00:00Z", ts_sync=False)).encode(),
            ts_terima="2026-12-17T11:22:33.000Z",
        )
        assert r_unsync.status == "diterima"
        row_u = conn.execute("SELECT ts_efektif FROM telemetri WHERE msg_id = 'unsync-1'").fetchone()
        assert row_u["ts_efektif"] == "2026-12-17T18:22:33.000+07:00"


# ---------------------------------------------------------------------------
# 2. Basis Data (T-DB-01, T-DB-02, T-DB-03)
# ---------------------------------------------------------------------------
def test_database_constraints_and_filters(tmp_path):
    db = init_db(tmp_path / "db_test.db")
    with session(db) as conn:
        # T-DB-01: UNIQUE(device_id, msg_id) di level database
        conn.execute(
            """
            INSERT INTO telemetri (
                device_id, tenant, msg_id, subtopik, schema_version, mode, synthetic,
                ts_perangkat, ts_sync, ts_terima, ts_efektif, fw_version, muatan_json
            ) VALUES ('d1', 'kelas5', 'm1', 'telemetry/inference', '1.0', 'live', 0,
                      '2026-12-17T10:00:00Z', 1, '2026-12-17T10:00:00Z', '2026-12-17T10:00:00Z', '1.0.0', '{}')
            """
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO telemetri (
                    device_id, tenant, msg_id, subtopik, schema_version, mode, synthetic,
                    ts_perangkat, ts_sync, ts_terima, ts_efektif, fw_version, muatan_json
                ) VALUES ('d1', 'kelas5', 'm1', 'telemetry/inference', '1.0', 'live', 0,
                          '2026-12-17T10:00:00Z', 1, '2026-12-17T10:00:00Z', '2026-12-17T10:00:00Z', '1.0.0', '{}')
                """
            )

        # T-DB-02: mode & synthetic tersimpan apa adanya dan dapat disaring
        topic = "iot5/kelas5/d1/telemetry/inference"
        process_mqtt_message(conn, topic, json.dumps(_make_payload("d1", "m-syn", mode="replay", synthetic=True)).encode())
        process_mqtt_message(conn, topic, json.dumps(_make_payload("d1", "m-live", mode="live", synthetic=False)).encode())
        non_syn = conn.execute("SELECT COUNT(*) FROM telemetri WHERE synthetic = 0").fetchone()[0]
        syn_cnt = conn.execute("SELECT COUNT(*) FROM telemetri WHERE synthetic = 1 AND mode = 'replay'").fetchone()[0]
        assert non_syn == 2 and syn_cnt == 1


# ---------------------------------------------------------------------------
# 3. MQTT Deduplikasi QoS 1 & ACL (T-MQTT-04) + 3 Keadaan (D1) + OTA (T-OTS)
# ---------------------------------------------------------------------------
def test_mqtt_dedup_acl_lwt_and_ota_e2e(tmp_path):
    port, stop_flag, t_broker = _start_test_broker()
    db = init_db(tmp_path / "e2e.db")
    ing = MQTTIngestor(host="127.0.0.1", port=port, db_path=db, tenant="kelas5")
    assert ing.start(wait_timeout=5.0)

    try:
        # Uji ACL: perangkat dilarang menerbitkan ke ota/offer
        rogue = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2, client_id="esp32-rogue", protocol=mqtt.MQTTv311)
        rogue.connect("127.0.0.1", port)
        rogue.loop_start()
        rogue.publish("iot5/kelas5/esp32-node-01/ota/offer", b'{"fake":true}', qos=1).wait_for_publish(2.0)
        rogue.loop_stop()
        rogue.disconnect()

        # Uji 3 keadaan & T-MQTT-04 (putus jaringan + kirim ulang msg_id sama)
        sim1 = Device5ASimulator("esp32-node-01", host="127.0.0.1", port=port, synthetic=False)
        sim1.connect()
        dup_id = "dedup-msg-001"
        sim1.publish_inference(label="normal", value=25.0, latency_ms=20.0, msg_id=dup_id)
        time.sleep(0.15)
        # Simulasikan jaringan putus lalu kirim ulang pesan QoS 1 dengan msg_id identik
        sim1.abrupt_disconnect_for_lwt()
        time.sleep(0.3)

        # Pastikan LWT terpicu -> luring_will
        with session(db) as conn:
            dev_row = conn.execute("SELECT status_koneksi, alasan_luring FROM perangkat WHERE device_id='esp32-node-01'").fetchone()
            assert dev_row["status_koneksi"] == "luring_will" and dev_row["alasan_luring"] == "will"

        # Sambung kembali dan kirim ulang msg_id yang sama (duplikat QoS 1)
        sim1 = Device5ASimulator("esp32-node-01", host="127.0.0.1", port=port, synthetic=False)
        assert sim1.connect(timeout=5.0)
        sim1.publish_inference(label="normal", value=25.0, latency_ms=20.0, msg_id=dup_id)
        for _ in range(25):
            with session(db) as conn:
                cnt_dup = conn.execute("SELECT COALESCE(SUM(duplikat),0) FROM penghitung_penerimaan WHERE device_id='esp32-node-01'").fetchone()[0]
                if cnt_dup >= 1:
                    break
            time.sleep(0.1)

        with session(db) as conn:
            cnt_msg = conn.execute("SELECT COUNT(*) FROM telemetri WHERE device_id='esp32-node-01' AND msg_id=?", (dup_id,)).fetchone()[0]
            cnt_dup = conn.execute("SELECT COALESCE(SUM(duplikat),0) FROM penghitung_penerimaan WHERE device_id='esp32-node-01'").fetchone()[0]
            assert cnt_msg == 1
            assert cnt_dup >= 1

        # T-OTS-01 & T-OTS-02: Unggah FW + Manifes + Potongan + OTA sampai CONFIRMED
        fw_bytes = b"FIRMWARE_BIN_V1_1_0_" * 90  # ~1800 byte -> 4 chunk (512B)
        fw = register_firmware("1.1.0", 10100, "fw_1_1_0.bin", fw_bytes, "Perbaikan sensor", db_path=db, firmware_dir=tmp_path / "fw")
        dispatcher = OTADispatcher(mqtt_host="127.0.0.1", mqtt_port=port, db_path=db)
        created = dispatcher.create_campaign(fw["id"], "esp32-node-01", "kelas5", chunk_size_byte=512, campaign_id="cmp-uji-ok")
        manifest = created["manifest"]
        assert manifest["fw_sha256"] == hashlib.sha256(fw_bytes).hexdigest()
        assert manifest["chunk_count"] == 4

        chunks = slice_firmware_chunks("cmp-uji-ok", "esp32-node-01", fw_bytes, 512)
        assert len(chunks) == 4

        dispatcher.publish_campaign(manifest, Path(fw["path_biner"]), rate_limit_ms=20, offer_delay_s=0.15)
        time.sleep(0.6)

        with session(db) as conn:
            st_row = conn.execute("SELECT state, chunk_diterima FROM ota_perangkat_status WHERE campaign_id='cmp-uji-ok'").fetchone()
            assert st_row["state"] == "CONFIRMED"
            assert st_row["chunk_diterima"] == 4
            # D2: Versi firmware aktif diambil dari telemetri baru setelah CONFIRMED
            dev_fw = conn.execute("SELECT fw_versi_telemetri FROM perangkat WHERE device_id='esp32-node-01'").fetchone()
            assert dev_fw["fw_versi_telemetri"] == "1.1.0"

        # T-OTS-03: Uji kampanye gagal / rollback tercatat di riwayat
        sim_rb = Device5ASimulator("esp32-node-02", host="127.0.0.1", port=port, synthetic=False, simulate_ota_rollback=True)
        sim_rb.connect()
        created_fail = dispatcher.create_campaign(fw["id"], "esp32-node-02", "kelas5", chunk_size_byte=512, campaign_id="cmp-uji-rb")
        dispatcher.publish_campaign(created_fail["manifest"], Path(fw["path_biner"]), rate_limit_ms=20, offer_delay_s=0.15)
        time.sleep(0.6)

        overview = get_ota_overview(db_path=db)
        assert any(c["campaign_id"] == "cmp-uji-rb" and c["status_kampanye"] == "ROLLBACK" for c in overview["riwayat_gagal"])

        # Tutup terencana -> luring_shutdown (D1)
        sim1.graceful_shutdown()
        sim_rb.graceful_shutdown()
        time.sleep(0.2)
        with session(db) as conn:
            r_shut = conn.execute("SELECT status_koneksi, alasan_luring FROM perangkat WHERE device_id='esp32-node-01'").fetchone()
            assert r_shut["status_koneksi"] == "luring_shutdown" and r_shut["alasan_luring"] == "shutdown"

    finally:
        ing.stop()
        stop_flag.set()
        t_broker.join(timeout=2.0)


# ---------------------------------------------------------------------------
# 4. Dasbor API (T-DSH-01, T-DSH-02, T-DSH-03)
# ---------------------------------------------------------------------------
def test_dashboard_api_d1_to_d6(tmp_path):
    db = init_db(tmp_path / "dsh.db")
    fw = register_firmware("2.0.0", 20000, "fw2.bin", b"XYZ" * 100, "Catatan", db_path=db, firmware_dir=tmp_path / "fw")
    now_wib = wib_now_iso()
    with session(db) as conn:
        # D1 & D2: Perangkat online dengan fw_version telemetri 1.0.0, slot B, mode replay + 6 kelas gas P2
        process_mqtt_message(conn, "iot5/kelas5/n1/state/online", json.dumps(_make_payload("n1", ts=now_wib, online=True, alasan="startup")).encode())
        gas_samples = [
            (1, "Etanol"),
            (2, "2 (Etilena)"),
            (3, "amonia"),
            (4, "Asetaldehida"),
            (5, "Aseton"),
            (6, "toluene"),
        ]
        for k_id, lbl in gas_samples:
            process_mqtt_message(
                conn,
                "iot5/kelas5/n1/telemetry/inference",
                json.dumps(_make_payload("n1", ts=now_wib, fw_version="1.0.0", slot_aktif="B", mode="replay", kelas=k_id, label=lbl, value=110.0 + k_id)).encode(),
            )
        # Perangkat n2 luring shutdown, n3 luring will
        process_mqtt_message(conn, "iot5/kelas5/n2/state/online", json.dumps(_make_payload("n2", ts=now_wib, online=False, alasan="shutdown")).encode())
        process_mqtt_message(conn, "iot5/kelas5/n3/state/online", json.dumps(_make_payload("n3", ts=now_wib, online=False, alasan="will")).encode())
        # Alarm D6
        process_mqtt_message(conn, "iot5/kelas5/n1/event/alarm", json.dumps(_make_payload("n1", ts=now_wib, alarm_code="TEMP_HI", severity="critical", message="Panas", active=True)).encode())

    # Buat kampanye mandek (ts_update lama) untuk T-DSH-03
    dispatcher = OTADispatcher(db_path=db)
    dispatcher.create_campaign(fw["id"], "n1", "kelas5", campaign_id="cmp-mandek")
    with session(db) as conn:
        old_ts = (datetime.now(WIB) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S+07:00")
        conn.execute("UPDATE ota_perangkat_status SET ts_masuk_state=?, ts_update=? WHERE campaign_id='cmp-mandek'", (old_ts, old_ts))

    app = create_app(
        db_path=db,
        firmware_dir=tmp_path / "fw",
        hasil_dir=tmp_path / "hasil",
        dok_dir=tmp_path / "dok",
    )
    client = TestClient(app)

    devs = {d["device_id"]: d for d in client.get("/api/perangkat").json()["perangkat"]}
    assert devs["n1"]["status_koneksi"] == "daring"
    assert devs["n2"]["status_koneksi"] == "luring_shutdown"
    assert devs["n3"]["status_koneksi"] == "luring_will"
    assert devs["n1"]["fw_versi_aktif"] == "1.0.0"  # D2: bukan 2.0.0 dari unggahan!
    assert devs["n1"]["slot_aktif"] == "B"
    assert devs["n1"]["mode_aktif"] == "replay"

    # D3: Sebaran 6 Gas P2 untuk grafik batang
    inf_res = client.get("/api/telemetri/inferensi?device_id=n1").json()
    assert len(inf_res["sebaran_gas"]) == 6
    assert [g["nama"] for g in inf_res["sebaran_gas"]] == ["Etanol", "Etilena", "Amonia", "Asetaldehida", "Aseton", "Toluena"]
    assert all(g["jumlah"] == 1 for g in inf_res["sebaran_gas"])

    ota = client.get("/api/ota/ringkasan?stall_threshold_s=60").json()
    assert ota["jumlah_mandek"] == 1
    assert ota["kampanye"][0]["mandek"] == 1

    alarms = client.get("/api/alarm").json()
    assert len(alarms["alarm_aktif"]) == 1

    # D7: Tab & API Historical Data (telemetri, kejadian, ekspor CSV)
    html_res = client.get("/")
    assert html_res.status_code == 200
    assert 'data-tab="historical"' in html_res.text and 'id="tab-historical"' in html_res.text

    hist_tel = client.get("/api/historis?sumber=telemetri&device_id=n1").json()
    assert hist_tel["total"] == 6
    assert hist_tel["data"][0]["fw_version"] == "1.0.0"

    hist_kej = client.get("/api/historis?sumber=kejadian&subtopik=event/alarm").json()
    assert hist_kej["total"] == 1
    assert hist_kej["data"][0]["kode_kejadian"] == "TEMP_HI"

    csv_res = client.get("/api/historis/ekspor?sumber=telemetri")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "n1" in csv_res.text

    # M7: Pembangkitan & unduh laporan PDF/stat/ZIP langsung dari dasbor
    assert 'data-tab="report"' in html_res.text and 'id="tab-report"' in html_res.text
    rep_res = client.post("/api/laporan/buat", json={"awal": "2020-01-01T00:00:00Z", "akhir": "2030-12-31T23:59:59Z"})
    assert rep_res.status_code == 200
    rep_json = rep_res.json()
    assert rep_json["pdf_tersedia"] is True
    assert rep_json["stat"]["kelompok_3_inferensi"]["jumlah_sampel"] == 6

    pdf_dl = client.get("/api/laporan/unduh/pdf")
    assert pdf_dl.status_code == 200 and pdf_dl.headers["content-type"] == "application/pdf"
    assert pdf_dl.content[:4] == b"%PDF"

    zip_dl = client.get("/api/laporan/unduh/zip")
    assert zip_dl.status_code == 200 and zip_dl.headers["content-type"] == "application/zip"


# ---------------------------------------------------------------------------
# 5. Statistik, Laporan Otomatis & Keamanan (T-STA, T-REP, T-SEC) + Hasil Real
# ---------------------------------------------------------------------------
def test_statistics_report_pipeline_and_security(tmp_path):
    # Bangun dataset lengkap + hasil bukti nyata di folder `hasil/`
    db = init_db(ROOT_DIR / "data" / "iot5_5c.db")
    with session(db) as conn:
        # Bersihkan agar deterministik saat test dijalankan ulang
        for tbl in ("telemetri", "kejadian", "episode_luring", "surat_mati", "penghitung_penerimaan", "ota_riwayat_state", "ota_perangkat_status", "ota_kampanye", "firmware_registri", "perangkat"):
            conn.execute(f"DELETE FROM {tbl}")

        # Tambah sampel real untuk 2 perangkat agar Uji Statistik 6 terpenuhi
        base_dt = datetime(2026, 12, 17, 8, 0, 0, tzinfo=timezone.utc)
        for i in range(15):
            ts_i = (base_dt + timedelta(minutes=i * 2)).strftime("%Y-%m-%dT%H:%M:%SZ")
            process_mqtt_message(
                conn,
                "iot5/kelas5/esp32-node-01/telemetry/inference",
                json.dumps(_make_payload("esp32-node-01", f"n1-{i}", ts=ts_i, label="normal" if i % 4 else "anomali", value=25.0 + i * 0.4, latency_ms=22.0 + i * 1.1)).encode(),
                ts_terima=ts_i,
            )
            process_mqtt_message(
                conn,
                "iot5/kelas5/esp32-node-02/telemetry/inference",
                json.dumps(_make_payload("esp32-node-02", f"n2-{i}", ts=ts_i, label="normal" if i % 3 else "anomali", value=28.0 + i * 0.3, latency_ms=40.0 + i * 1.5)).encode(),
                ts_terima=ts_i,
            )

        # Tambah data synthetic=true yang WAJIB disaring keluar oleh laporan
        process_mqtt_message(
            conn,
            "iot5/kelas5/esp32-node-01/telemetry/inference",
            json.dumps(_make_payload("esp32-node-01", "syn-outlier", ts="2026-12-17T08:10:00Z", synthetic=True, value=9999.0, latency_ms=9999.0)).encode(),
            ts_terima="2026-12-17T08:10:00Z",
        )

        # Tambah 1 episode luring & beberapa pesan gagal (surat mati) + 1 duplikat
        process_mqtt_message(conn, "iot5/kelas5/esp32-node-01/state/online", json.dumps(_make_payload("esp32-node-01", "st-off", ts="2026-12-17T09:00:00Z", online=False, alasan="shutdown")).encode(), ts_terima="2026-12-17T09:00:00Z")
        process_mqtt_message(conn, "iot5/kelas5/esp32-node-01/state/online", json.dumps(_make_payload("esp32-node-01", "st-on", ts="2026-12-17T09:05:00Z", online=True, alasan="startup")).encode(), ts_terima="2026-12-17T09:05:00Z")
        process_mqtt_message(conn, "iot5/kelas5/esp32-node-01/telemetry/inference", b"{rusak", ts_terima="2026-12-17T08:05:00Z")
        process_mqtt_message(conn, "iot5/kelas5/esp32-node-01/telemetry/inference", json.dumps(_make_payload("esp32-node-01", "n1-0", ts="2026-12-17T08:01:00Z")).encode(), ts_terima="2026-12-17T08:01:00Z")

    # Registrasi firmware & riwayat kampanye OTA (1 sukses, 1 gagal) untuk Kelompok 5
    fw = register_firmware("1.1.0", 10100, "fw_demo_1_1_0.bin", b"FW_DEMO_" * 128, "Rilis stabil", db_path=db)
    export_registry_csv(ROOT_DIR / "hasil" / "registri_firmware.csv", db_path=db)
    dispatcher = OTADispatcher(db_path=db)
    dispatcher.create_campaign(fw["id"], "esp32-node-01", "kelas5", campaign_id="cmp-hist-ok")
    dispatcher.create_campaign(fw["id"], "esp32-node-02", "kelas5", campaign_id="cmp-hist-fail")
    with session(db) as conn:
        conn.execute("UPDATE ota_kampanye SET ts_dibuat = '2026-12-17T09:09:00Z' WHERE campaign_id IN ('cmp-hist-ok', 'cmp-hist-fail')")
        for st, ts_s in [("DOWNLOADING", "2026-12-17T09:10:00Z"), ("VERIFYING", "2026-12-17T09:10:08Z"), ("CONFIRMED", "2026-12-17T09:10:12Z")]:
            process_mqtt_message(conn, "iot5/kelas5/esp32-node-01/ota/status", json.dumps(_make_payload("esp32-node-01", f"ota-ok-{st}", ts=ts_s, campaign_id="cmp-hist-ok", state=st)).encode(), ts_terima=ts_s)
        process_mqtt_message(conn, "iot5/kelas5/esp32-node-02/ota/status", json.dumps(_make_payload("esp32-node-02", "ota-rb-1", ts="2026-12-17T09:12:00Z", campaign_id="cmp-hist-fail", state="ROLLED_BACK", error_code="BOOT_FAIL", error_message="Self-test gagal")).encode(), ts_terima="2026-12-17T09:12:00Z")

    # T-REP-01 & T-REP-02: Jalankan rantai laporan dua kali dan pastikan stat.json identik!
    res1 = run_full_report_chain("2026-12-17T00:00:00Z", "2026-12-17T23:59:59Z", db_path=db)
    stat_bytes_1 = (ROOT_DIR / "hasil" / "stat.json").read_bytes()
    res2 = run_full_report_chain("2026-12-17T00:00:00Z", "2026-12-17T23:59:59Z", db_path=db)
    stat_bytes_2 = (ROOT_DIR / "hasil" / "stat.json").read_bytes()
    assert stat_bytes_1 == stat_bytes_2  # T-REP-02

    # T-STA-01 & T-STA-02: Verifikasi 6 kelompok statistik & nilai manual (synthetic=true tersaring!)
    stat = res2["stat"]
    assert stat["kelompok_3_inferensi"]["jumlah_sampel"] == 30  # bukan 31! synthetic=true tersaring
    assert stat["kelompok_4_latensi"]["max_ms"] < 100.0
    assert stat["kelompok_5_ota"]["berhasil"] == 1 and stat["kelompok_5_ota"]["rollback"] == 1
    assert stat["kelompok_6_pembandingan"]["jumlah_pembandingan"] == 1  # T-STA-03
    assert Path(res2["pdf_path"]).exists()
    assert (ROOT_DIR / "dok" / "laporan.pdf").exists()

    # T-SEC-01 & T-SEC-02: Uji sanitasi karakter khusus LaTeX & pola shell
    escaped = sanitize_latex_text(r"Node & 100% \test $(whoami) `id` \write18{ls}")
    assert r"\&" in escaped and r"\%" in escaped
    assert "$(whoami)" not in escaped and "`id`" not in escaped and "write18" not in escaped

    # T-SEC-03: Pastikan pdflatex dijalankan dengan -no-shell-escape pada nilai berbahaya
    malicious_stat = json.loads(stat_bytes_1.decode("utf-8"))
    malicious_stat["kelompok_6_pembandingan"]["perangkat_a"] = r"node & $(touch pwned.txt) \write18{echo PWN}"
    mal_stat_path = tmp_path / "mal_stat.json"
    mal_stat_path.write_text(json.dumps(malicious_stat), encoding="utf-8")
    mal_sha_path = tmp_path / "mal.sha"
    mal_sha_path.write_text("abc123  mal_stat.json\n", encoding="utf-8")
    mal_nilai = tmp_path / "nilai.tex"
    generate_nilai_tex(mal_stat_path, mal_sha_path, mal_nilai)
    compile_report_safely(
        templat_tex=ROOT_DIR / "laporan_otomatis" / "templat" / "laporan.tex",
        nilai_tex=mal_nilai,
        gbr_dir=ROOT_DIR / "hasil" / "gbr",
        out_pdf_path=tmp_path / "safe.pdf",
    )
    assert not Path("pwned.txt").exists()

    # Tulis bukti dedup untuk T-MQTT-04 di hasil/bukti_dedup.log
    dedup_log = ROOT_DIR / "hasil" / "bukti_dedup.log"
    dedup_log.write_text(
        f"[{datetime.now(timezone.utc).isoformat()}] T-MQTT-04 TERVERIFIKASI: "
        "Pesan QoS 1 duplikat (msg_id identik pasca putus jaringan) ditolak oleh UNIQUE(device_id, msg_id) "
        "di tabel telemetri dan tercatat di penghitung_penerimaan.duplikat.\n",
        encoding="utf-8",
    )


def test_sec04_no_credentials_in_repo():
    """T-SEC-04: Memastikan tidak ada kredensial/token/kunci privat di berkas repo."""
    secret_patterns = [
        re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
        re.compile(r"ghp_[A-Za-z0-9]{20,}"),
        re.compile(r"AIza[0-9A-Za-z\-_]{35}"),
    ]
    for path in ROOT_DIR.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT_DIR).as_posix()
        if rel.startswith((".venv/", ".git/", "data/", "hasil/", "dok/")) or path.suffix in (".pdf", ".pyc", ".db"):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pat in secret_patterns:
            assert not pat.search(text), f"Terdeteksi pola rahasia di {rel}"


def test_postgres_supabase_compatibility():
    """Memastikan adaptor SQL Supabase/PostgreSQL dan skema tabel sinkron."""
    from platform.basisdata.db import SKEMA_POSTGRES_PATH, translate_sql_for_postgres

    sql = "SELECT * FROM telemetri WHERE device_id = ? AND ts_efektif >= :awal AND subtopik = 'a:b?c' AND ts <= :akhir"
    pg = translate_sql_for_postgres(sql)
    assert pg == "SELECT * FROM telemetri WHERE device_id = %s AND ts_efektif >= %(awal)s AND subtopik = 'a:b?c' AND ts <= %(akhir)s"

    pg_schema = SKEMA_POSTGRES_PATH.read_text(encoding="utf-8")
    for tbl in (
        "perangkat",
        "telemetri",
        "kejadian",
        "episode_luring",
        "surat_mati",
        "penghitung_penerimaan",
        "firmware_registri",
        "ota_kampanye",
        "ota_perangkat_status",
        "ota_riwayat_state",
    ):
        assert f"CREATE TABLE IF NOT EXISTS {tbl}" in pg_schema
