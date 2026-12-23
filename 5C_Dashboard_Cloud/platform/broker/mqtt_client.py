"""Helper konfigurasi klien MQTT (mendukung broker lokal TCP maupun EMQX Cloud TLS 8883)."""

from __future__ import annotations

import os
import ssl
from typing import Optional

import certifi
import paho.mqtt.client as mqtt


def create_mqtt_client(
    client_id: str,
    username: Optional[str] = None,
    password: Optional[str] = None,
    use_tls: Optional[bool] = None,
    ca_cert: Optional[str] = None,
) -> mqtt.Client:
    """Membuat klien paho-mqtt v2 dengan konfigurasi autentikasi dan TLS EMQX."""
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        protocol=mqtt.MQTTv311,
    )

    user = username if username is not None else os.getenv("MQTT_USERNAME")
    pw = password if password is not None else os.getenv("MQTT_PASSWORD")
    if user:
        client.username_pw_set(user, pw)

    tls_enabled = use_tls if use_tls is not None else (os.getenv("MQTT_USE_TLS", "false").lower() == "true")
    if tls_enabled:
        ca_path = ca_cert or os.getenv("MQTT_CA_CERT") or certifi.where()
        client.tls_set(ca_certs=ca_path, tls_version=ssl.PROTOCOL_TLS_CLIENT)
        if os.getenv("MQTT_TLS_INSECURE", "false").lower() == "true":
            client.tls_insecure_set(True)

    client.reconnect_delay_set(min_delay=1, max_delay=30)
    return client
