"""Peluncur terpadu Platform Kelas 5C: Broker MQTT Lokal + Ingestion + Dasbor Web."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import threading
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

from platform.basisdata.db import init_db
from platform.broker.broker_lokal import LocalMQTTBroker
from platform.dasbor.app import create_app
from platform.ingestion.ingestor import MQTTIngestor


def _run_broker_thread(host: str, port: int, ready: threading.Event, stop_flag: threading.Event) -> None:
    async def runner():
        broker = LocalMQTTBroker(host=host, port=port)
        await broker.start()
        ready.set()
        while not stop_flag.is_set():
            await asyncio.sleep(0.25)
        await broker.stop()

    asyncio.run(runner())


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Jalankan seluruh layanan Platform Kelas 5C")
    parser.add_argument("--mqtt-host", default=os.getenv("MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--mqtt-port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    parser.add_argument("--web-host", default=os.getenv("DASHBOARD_HOST", "127.0.0.1"))
    parser.add_argument("--web-port", type=int, default=int(os.getenv("DASHBOARD_PORT", "8000")))
    parser.add_argument("--db", default=os.getenv("DB_PATH"))
    parser.add_argument("--external-broker", action="store_true", help="Gunakan broker eksternal (mis. Mosquitto)")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    db_path = init_db(Path(args.db) if args.db else None)

    stop_flag = threading.Event()
    if not args.external_broker:
        ready = threading.Event()
        t = threading.Thread(
            target=_run_broker_thread,
            args=(args.mqtt_host, args.mqtt_port, ready, stop_flag),
            daemon=True,
        )
        t.start()
        ready.wait(timeout=5.0)

    ingestor = MQTTIngestor(
        host=args.mqtt_host,
        port=args.mqtt_port,
        db_path=db_path,
        username=os.getenv("MQTT_USERNAME"),
        password=os.getenv("MQTT_PASSWORD"),
        use_tls=os.getenv("MQTT_USE_TLS", "false").lower() == "true",
    )
    ingestor.start(wait_timeout=5.0)

    app = create_app(db_path=db_path, mqtt_host=args.mqtt_host, mqtt_port=args.mqtt_port)
    try:
        uvicorn.run(app, host=args.web_host, port=args.web_port, log_level="info")
    finally:
        ingestor.stop()
        stop_flag.set()


if __name__ == "__main__":
    main()
