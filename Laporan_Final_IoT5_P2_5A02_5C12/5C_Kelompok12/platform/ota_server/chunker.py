"""Pemotong biner firmware menjadi potongan Base64 + SHA-256 & penerbit MQTT laju terkendali."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import math
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import paho.mqtt.client as mqtt

from platform.basisdata.db import session
from platform.broker.mqtt_client import create_mqtt_client
from platform.ingestion.validator import utc_now_iso
from platform.ota_server.manifes import build_manifest

logger = logging.getLogger("ota.chunker")


def slice_firmware_chunks(
    campaign_id: str,
    device_id: str,
    binary_bytes: bytes,
    chunk_size_byte: int = 512,
) -> List[Dict[str, Any]]:
    """Memotong biner menjadi daftar pesan `ota/chunk` dengan `chunk_sha256` & Base64."""
    if chunk_size_byte <= 0:
        raise ValueError("chunk_size_byte harus > 0")
    total_size = len(binary_bytes)
    chunk_count = max(1, math.ceil(total_size / chunk_size_byte))
    chunks: List[Dict[str, Any]] = []

    for idx in range(chunk_count):
        start = idx * chunk_size_byte
        raw_chunk = binary_bytes[start : start + chunk_size_byte]
        chunk_sha = hashlib.sha256(raw_chunk).hexdigest()
        b64 = base64.b64encode(raw_chunk).decode("ascii")
        chunks.append(
            {
                "schema_version": "1.0",
                "campaign_id": campaign_id,
                "device_id": device_id,
                "chunk_index": idx,
                "chunk_count": chunk_count,
                "chunk_size_byte": len(raw_chunk),
                "chunk_sha256": chunk_sha,
                "data_b64": b64,
                "ts": utc_now_iso(),
            }
        )
    return chunks


class OTADispatcher:
    """Mengelola pembuatan kampanye OTA dan pengiriman `ota/offer` serta `ota/chunk` QoS 1."""

    def __init__(
        self,
        mqtt_host: str = "127.0.0.1",
        mqtt_port: int = 1883,
        db_path: Optional[Path] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        use_tls: bool = False,
    ):
        self.mqtt_host = mqtt_host
        self.mqtt_port = mqtt_port
        self.db_path = db_path
        self.username = username
        self.password = password
        self.use_tls = use_tls

    def create_campaign(
        self,
        firmware_id: int,
        device_id: str,
        tenant: str = "g02-g12",
        chunk_size_byte: int = 512,
        timeout_unduh_s: int = 120,
        campaign_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Mencatat kampanye OTA baru di basis data dan mengembalikan manifes."""
        cid = campaign_id or f"cmp-{uuid.uuid4().hex[:10]}"
        now_iso = utc_now_iso()

        with session(self.db_path) as conn:
            fw_row = conn.execute("SELECT * FROM firmware_registri WHERE id = ?", (firmware_id,)).fetchone()
            if fw_row is None:
                raise ValueError(f"Firmware id={firmware_id} tidak ditemukan di registri")
            fw = dict(fw_row)
            manifest = build_manifest(
                campaign_id=cid,
                device_id=device_id,
                tenant=tenant,
                firmware=fw,
                chunk_size_byte=chunk_size_byte,
                timeout_unduh_s=timeout_unduh_s,
                ts=now_iso,
            )
            conn.execute(
                """
                INSERT INTO ota_kampanye (
                    campaign_id, firmware_id, tenant, target_device_id,
                    chunk_size_byte, chunk_count, timeout_unduh_s, status_kampanye, ts_dibuat
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'AKTIF', ?)
                """,
                (
                    cid,
                    firmware_id,
                    tenant,
                    device_id,
                    chunk_size_byte,
                    manifest["chunk_count"],
                    timeout_unduh_s,
                    now_iso,
                ),
            )
            conn.execute(
                """
                INSERT INTO ota_perangkat_status (
                    campaign_id, device_id, state, chunk_diterima, chunk_total,
                    ts_masuk_state, ts_update, mandek
                ) VALUES (?, ?, 'OFFERED', 0, ?, ?, ?, 0)
                """,
                (cid, device_id, manifest["chunk_count"], now_iso, now_iso),
            )
            conn.execute(
                """
                INSERT INTO ota_riwayat_state (campaign_id, device_id, state, ts_masuk, synthetic)
                VALUES (?, ?, 'OFFERED', ?, 0)
                """,
                (cid, device_id, now_iso),
            )
        return {"manifest": manifest, "firmware": fw}

    def publish_campaign(
        self,
        manifest: Dict[str, Any],
        firmware_path: Path,
        rate_limit_ms: int = 30,
        offer_delay_s: float = 0.5,
        ack_timeout_s: float = 5.0,
        max_retries: int = 5,
    ) -> int:
        """Menerbitkan `ota/offer` lalu setiap `ota/chunk` (QoS 1) dengan menunggu `ota/ack` & kirim ulang otomatis."""
        binary_bytes = Path(firmware_path).read_bytes()
        chunks = slice_firmware_chunks(
            campaign_id=manifest["campaign_id"],
            device_id=manifest["device_id"],
            binary_bytes=binary_bytes,
            chunk_size_byte=manifest["chunk_size_byte"],
        )

        campaign_id = manifest["campaign_id"]
        tenant = manifest["tenant"]
        device_id = manifest["device_id"]
        offer_topic = f"iot5/{tenant}/{device_id}/ota/offer"
        chunk_topic = f"iot5/{tenant}/{device_id}/ota/chunk"
        ack_topic = f"iot5/{tenant}/{device_id}/ota/ack"

        ack_lock = threading.Lock()
        ack_cond = threading.Condition(ack_lock)
        ack_results: Dict[int, str] = {}

        client = create_mqtt_client(
            client_id=f"iot5_5c_ota_{uuid.uuid4().hex[:8]}",
            username=self.username,
            password=self.password,
            use_tls=self.use_tls,
        )

        def _on_message(_c, _u, msg):
            if msg.topic != ack_topic:
                return
            try:
                data = json.loads(msg.payload.decode("utf-8"))
                if data.get("campaign_id") != campaign_id:
                    return
                idx_val = int(data["chunk_index"])
                status_val = str(data.get("status", ""))
                with ack_cond:
                    ack_results[idx_val] = status_val
                    ack_cond.notify_all()
            except Exception:
                pass

        client.on_message = _on_message
        client.connect(self.mqtt_host, self.mqtt_port, keepalive=30)
        client.loop_start()
        try:
            client.subscribe(ack_topic, qos=1)
            info = client.publish(offer_topic, json.dumps(manifest), qos=1)
            info.wait_for_publish(timeout=5.0)
            if offer_delay_s > 0:
                time.sleep(offer_delay_s)

            for idx, ch in enumerate(chunks):
                acked = False
                for attempt in range(1, max_retries + 1):
                    with ack_cond:
                        ack_results.pop(idx, None)
                    ch["ts"] = utc_now_iso()
                    c_info = client.publish(chunk_topic, json.dumps(ch), qos=1)
                    c_info.wait_for_publish(timeout=5.0)

                    deadline = time.monotonic() + ack_timeout_s
                    with ack_cond:
                        while idx not in ack_results:
                            rem = deadline - time.monotonic()
                            if rem <= 0:
                                break
                            ack_cond.wait(timeout=rem)
                        status = ack_results.get(idx)

                    if status == "ok":
                        acked = True
                        break
                    logger.warning(
                        "OTA %s chunk %d/%d percobaan %d status=%s; kirim ulang...",
                        campaign_id,
                        idx,
                        len(chunks),
                        attempt,
                        status or "timeout",
                    )
                    if rate_limit_ms > 0:
                        time.sleep(min(0.2, rate_limit_ms / 1000.0))

                if not acked:
                    logger.error("OTA %s berhenti di chunk %d karena tidak menerima ota/ack ok", campaign_id, idx)
                    return idx
        finally:
            client.loop_stop()
            client.disconnect()
        return len(chunks)
