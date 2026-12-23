"""Layanan Ingestion & Pelanggan Pencatat MQTT untuk Platform Kelas 5C."""

from __future__ import annotations

import argparse
import logging
import os
import threading
from pathlib import Path
from typing import Callable, Dict, Optional

import paho.mqtt.client as mqtt

from platform.basisdata.db import init_db, session
from platform.broker.mqtt_client import create_mqtt_client
from platform.ingestion.validator import IngestionResult, process_mqtt_message

logger = logging.getLogger("ingestion")

DEFAULT_TENANT = "g02-g12"


def build_subscription_topics(tenant: Optional[str] = None) -> list[tuple[str, int]]:
    """Membangun daftar topik langganan MQTT sesuai tenant yang disepakati (baku: g02-g12)."""
    t = (tenant or os.getenv("MQTT_TENANT") or DEFAULT_TENANT).strip() or DEFAULT_TENANT
    return [
        (f"iot5/{t}/+/telemetry/inference", 1),
        (f"iot5/{t}/+/telemetry/raw", 0),
        (f"iot5/{t}/+/telemetry/health", 1),
        (f"iot5/{t}/+/event/alarm", 1),
        (f"iot5/{t}/+/state/online", 1),
        (f"iot5/{t}/+/ota/status", 1),
        (f"iot5/{t}/+/ota/ack", 1),
    ]


SUBSCRIPTION_TOPICS = build_subscription_topics()


class MQTTIngestor:
    """Pelanggan MQTT yang memvalidasi, menyimpan, dan menduplikasi-saring semua pesan 5A."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 1883,
        db_path: Optional[Path] = None,
        client_id: str = "iot5_5c_ingestor",
        username: Optional[str] = None,
        password: Optional[str] = None,
        use_tls: bool = False,
        logger_only: bool = False,
        ota_ack_hook: Optional[Callable[[Dict], None]] = None,
        tenant: Optional[str] = None,
    ):
        self.host = host
        self.port = port
        self.db_path = init_db(db_path)
        self.client_id = client_id
        self.username = username
        self.password = password
        self.use_tls = use_tls
        self.logger_only = logger_only
        self.ota_ack_hook = ota_ack_hook
        self.tenant = (tenant or os.getenv("MQTT_TENANT") or DEFAULT_TENANT).strip() or DEFAULT_TENANT
        self.subscription_topics = build_subscription_topics(self.tenant)
        self._lock = threading.Lock()
        self._connected_event = threading.Event()
        self._client = create_mqtt_client(
            client_id=self.client_id,
            username=self.username,
            password=self.password,
            use_tls=self.use_tls,
        )
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message
        self._client.on_disconnect = self._on_disconnect

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        if reason_code == 0:
            client.subscribe(self.subscription_topics)
            self._connected_event.set()
            logger.info("Terhubung ke broker MQTT %s:%s (tenant=%s) dan berlangganan 7 subtopik 5C.", self.host, self.port, self.tenant)
        else:
            logger.error("Gagal terhubung ke broker MQTT: reason_code=%s", reason_code)

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties=None):
        self._connected_event.clear()
        logger.warning("Koneksi MQTT terputus (reason_code=%s)", reason_code)

    def _on_message(self, client, userdata, msg: mqtt.MQTTMessage):
        if self.logger_only:
            logger.info("[LOGGER] topic=%s bytes=%d payload=%s", msg.topic, len(msg.payload), msg.payload.decode("utf-8", errors="replace"))
            return

        with self._lock:
            with session(self.db_path) as conn:
                res: IngestionResult = process_mqtt_message(
                    conn,
                    msg.topic,
                    msg.payload,
                    ota_ack_hook=self.ota_ack_hook,
                )
        logger.debug("Pesan topik=%s hasil=%s alasan=%s", msg.topic, res.status, res.alasan)

    def start(self, wait_timeout: float = 5.0, block_on_connect: bool = True) -> bool:
        if block_on_connect:
            self._client.connect(self.host, self.port, keepalive=30)
            self._client.loop_start()
            return self._connected_event.wait(timeout=wait_timeout)
        self._client.connect_async(self.host, self.port, keepalive=30)
        self._client.loop_start()
        return self._connected_event.wait(timeout=wait_timeout)

    def stop(self) -> None:
        try:
            self._client.loop_stop()
            self._client.disconnect()
        except Exception:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Layanan Ingestion & Logger MQTT Kelas 5C")
    parser.add_argument("--host", default=os.getenv("MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    parser.add_argument("--db", default=os.getenv("DB_PATH"))
    parser.add_argument("--tenant", default=os.getenv("MQTT_TENANT", DEFAULT_TENANT))
    parser.add_argument("--logger-only", action="store_true", help="Mode pelanggan pencatat M1/M2 tanpa menulis DB")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    ing = MQTTIngestor(
        host=args.host,
        port=args.port,
        db_path=Path(args.db) if args.db else None,
        username=os.getenv("MQTT_USERNAME"),
        password=os.getenv("MQTT_PASSWORD"),
        use_tls=os.getenv("MQTT_USE_TLS", "false").lower() == "true",
        logger_only=args.logger_only,
        tenant=args.tenant,
    )
    ing.start()
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        ing.stop()


if __name__ == "__main__":
    main()
