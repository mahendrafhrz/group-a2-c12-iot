"""Simulator Perangkat Kelas 5A sesuai Kontrak MQTT v1.0 & OTA v1.0.

Dapat digunakan untuk:
1. Menguji integrasi Platform 5C sebelum perangkat keras 5A terhubung.
2. Referensi implementasi protokol MQTT/OTA bagi tim Kelas 5A.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import logging
import random
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import paho.mqtt.client as mqtt

from platform.broker.mqtt_client import create_mqtt_client

logger = logging.getLogger("simulator_5a")
WIB = timezone(timedelta(hours=7), name="WIB")


def wib_now_iso() -> str:
    return datetime.now(WIB).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "+07:00"


utc_now_iso = wib_now_iso


GAS_CLASSES_P2 = [
    (1, "Etanol"),
    (2, "Etilena"),
    (3, "Amonia"),
    (4, "Asetaldehida"),
    (5, "Aseton"),
    (6, "Toluena"),
]


class Device5ASimulator:
    """Menyimulasikan satu perangkat IoT Kelas 5A (telemetri, 3 keadaan, alarm, OTA 10-state)."""

    def __init__(
        self,
        device_id: str,
        tenant: str = "kelas5",
        host: str = "127.0.0.1",
        port: int = 1883,
        fw_version: str = "1.0.0",
        synthetic: bool = True,
        mode: str = "live",
        simulate_ota_rollback: bool = False,
        username: Optional[str] = None,
        password: Optional[str] = None,
        use_tls: bool = False,
        slot_aktif: str = "A",
    ):
        self.device_id = device_id
        self.tenant = tenant
        self.host = host
        self.port = port
        self.fw_version = fw_version
        self.synthetic = synthetic
        self.mode = mode
        self.simulate_ota_rollback = simulate_ota_rollback
        self.slot_aktif = slot_aktif if slot_aktif in ("A", "B") else "A"

        self._active_offer: Optional[Dict[str, Any]] = None
        self._chunks: Dict[int, bytes] = {}
        self._connected_event = threading.Event()
        self._client = create_mqtt_client(
            client_id=f"sim5a_{device_id}_{uuid.uuid4().hex[:6]}",
            username=username,
            password=password,
            use_tls=use_tls,
        )
        # LWT wajib untuk keadaan luring hilang kontak (alasan: "will")
        will_payload = json.dumps(self._envelope("lwt-" + uuid.uuid4().hex[:8], online=False, alasan="will"))
        self._client.will_set(self._topic("state/online"), will_payload, qos=1, retain=True)
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

    def _topic(self, subtopik: str) -> str:
        return f"iot5/{self.tenant}/{self.device_id}/{subtopik}"

    def _envelope(self, msg_id: Optional[str] = None, **extra: Any) -> Dict[str, Any]:
        base = {
            "schema_version": "1.0",
            "device_id": self.device_id,
            "tenant": self.tenant,
            "msg_id": msg_id or f"{self.device_id}-{uuid.uuid4().hex[:10]}",
            "ts": utc_now_iso(),
            "ts_sync": True,
            "mode": self.mode,
            "synthetic": self.synthetic,
            "fw_version": self.fw_version,
            "slot_aktif": self.slot_aktif,
        }
        base.update(extra)
        return base

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        if reason_code == 0:
            client.subscribe([(self._topic("ota/offer"), 1), (self._topic("ota/chunk"), 1)])
            self._connected_event.set()
            self.publish_online(True, "startup")
            self.publish_ota_status("cmp-init", "IDLE")

    def _on_message(self, client, userdata, msg: mqtt.MQTTMessage):
        try:
            data = json.loads(msg.payload.decode("utf-8"))
        except Exception:
            return

        if msg.topic.endswith("/ota/offer"):
            self._active_offer = data
            self._chunks.clear()
            cid = data["campaign_id"]
            self.publish_ota_status(cid, "OFFERED", chunks_received=0, chunk_total=data["chunk_count"])
            self.publish_ota_status(cid, "DOWNLOADING", chunks_received=0, chunk_total=data["chunk_count"])

        elif msg.topic.endswith("/ota/chunk") and self._active_offer is not None:
            cid = data["campaign_id"]
            if cid != self._active_offer["campaign_id"]:
                return
            idx = int(data["chunk_index"])
            raw = base64.b64decode(data["data_b64"])
            sha = hashlib.sha256(raw).hexdigest()
            if sha != data["chunk_sha256"]:
                self._publish("ota/ack", self._envelope(campaign_id=cid, chunk_index=idx, status="hash_mismatch"))
                return

            self._chunks[idx] = raw
            self._publish("ota/ack", self._envelope(campaign_id=cid, chunk_index=idx, status="ok"))
            total = int(self._active_offer["chunk_count"])
            self.publish_ota_status(cid, "DOWNLOADING", chunks_received=len(self._chunks), chunk_total=total)

            if len(self._chunks) == total:
                self._finalize_ota(self._active_offer)

    def _finalize_ota(self, offer: Dict[str, Any]) -> None:
        cid = offer["campaign_id"]
        total = int(offer["chunk_count"])
        self.publish_ota_status(cid, "VERIFYING", chunks_received=total, chunk_total=total)
        full_bin = b"".join(self._chunks[i] for i in range(total))
        actual_sha = hashlib.sha256(full_bin).hexdigest()
        if actual_sha != offer["fw_sha256"] or len(full_bin) != int(offer["fw_size_byte"]):
            self.publish_ota_status(
                cid, "FAILED", chunks_received=total, chunk_total=total,
                error_code="SHA_MISMATCH", error_message="Hash biner akhir tidak cocok",
            )
            return

        self.publish_ota_status(cid, "READY_TO_BOOT", chunks_received=total, chunk_total=total)
        self.publish_ota_status(cid, "REBOOTING", chunks_received=total, chunk_total=total)
        self.publish_ota_status(cid, "SELF_TEST", chunks_received=total, chunk_total=total)

        if self.simulate_ota_rollback:
            self.publish_ota_status(
                cid, "ROLLED_BACK", chunks_received=total, chunk_total=total,
                error_code="SELF_TEST_FAIL", error_message="Simulasi rollback saat self-test",
            )
        else:
            self.fw_version = offer["fw_version"]
            self.slot_aktif = "B" if self.slot_aktif == "A" else "A"
            self.publish_ota_status(cid, "CONFIRMED", chunks_received=total, chunk_total=total)
            self.publish_inference(label="Etanol", kelas=1, value=120.5, confidence=0.98, latency_ms=28.0)

    def _publish(self, subtopik: str, payload: Dict[str, Any], qos: int = 1, retain: bool = False, wait: bool = False) -> None:
        info = self._client.publish(self._topic(subtopik), json.dumps(payload), qos=qos, retain=retain)
        if wait:
            info.wait_for_publish(timeout=5.0)

    def publish_online(self, online: bool, alasan: str) -> None:
        self._publish("state/online", self._envelope(online=online, alasan=alasan), qos=1, retain=True)

    def publish_inference(
        self,
        label: str = "Etanol",
        value: float = 120.0,
        confidence: float = 0.95,
        latency_ms: float = 35.0,
        msg_id: Optional[str] = None,
        kelas: Optional[int] = None,
    ) -> str:
        mid = msg_id or f"{self.device_id}-inf-{uuid.uuid4().hex[:8]}"
        extra: Dict[str, Any] = {
            "msg_id": mid,
            "label": label,
            "value": value,
            "confidence": confidence,
            "latency_ms": latency_ms,
            "unit": "ppm",
        }
        if kelas is not None:
            extra["kelas"] = int(kelas)
        self._publish("telemetry/inference", self._envelope(**extra))
        return mid

    def publish_ota_status(
        self,
        campaign_id: str,
        state: str,
        chunks_received: int = 0,
        chunk_total: int = 0,
        error_code: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> None:
        if campaign_id == "cmp-init":
            return
        self._publish(
            "ota/status",
            self._envelope(
                campaign_id=campaign_id,
                state=state,
                chunks_received=chunks_received,
                chunk_total=chunk_total,
                error_code=error_code,
                error_message=error_message,
            ),
        )

    def connect(self, timeout: float = 10.0) -> bool:
        self._client.connect(self.host, self.port, keepalive=15)
        self._client.loop_start()
        return self._connected_event.wait(timeout=timeout)

    def graceful_shutdown(self) -> None:
        self.publish_online(False, "shutdown")
        time.sleep(0.15)
        self._client.loop_stop()
        self._client.disconnect()

    def abrupt_disconnect_for_lwt(self) -> None:
        """Memutus soket TCP tanpa DISCONNECT untuk memicu pesan LWT (`alasan: "will"`)."""
        self._client.loop_stop()
        sock = self._client.socket()
        if sock is not None:
            sock.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulator Perangkat Kelas 5A")
    parser.add_argument("--device-id", default="esp32-node-01")
    parser.add_argument("--tenant", default="kelas5")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--non-synthetic", action="store_true", help="Tandai synthetic=false untuk simulasi data uji")
    parser.add_argument("--tls", action="store_true", help="Aktifkan TLS (mis. EMQX port 8883)")
    parser.add_argument("--username", default=None)
    parser.add_argument("--password", default=None)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    sim = Device5ASimulator(
        device_id=args.device_id,
        tenant=args.tenant,
        host=args.host,
        port=args.port,
        synthetic=not args.non_synthetic,
        username=args.username,
        password=args.password,
        use_tls=args.tls,
    )
    sim.connect()
    logger.info("Simulator 5A %s berjalan (6 Gas P2). Tekan Ctrl+C untuk shutdown terencana.", args.device_id)
    try:
        while True:
            kelas_id, nama_gas = random.choice(GAS_CLASSES_P2)
            val = round(random.uniform(35.0, 280.0), 2)
            sim.publish_inference(
                label=nama_gas,
                kelas=kelas_id,
                value=val,
                confidence=round(random.uniform(0.82, 0.99), 3),
                latency_ms=round(random.uniform(18.0, 85.0), 2),
            )
            time.sleep(args.interval)
    except KeyboardInterrupt:
        sim.graceful_shutdown()


if __name__ == "__main__":
    main()
