"""Broker MQTT v3.1.1 lokal ringan berbasis asyncio untuk uji & integrasi 5A/5C.

Mendukung:
- CONNECT / CONNACK (termasuk Clean Session, Keepalive, dan Last Will & Testament)
- PUBLISH (QoS 0 dan QoS 1 dengan PUBACK, serta Retain)
- SUBSCRIBE / SUBACK (wildcard '+' dan '#') & UNSUBSCRIBE
- PINGREQ / PINGRESP & DISCONNECT
- Penegakan ACL: klien perangkat (client_id bukan awalan 'iot5_5c') dilarang
  menerbitkan ke topik 'ota/offer' dan 'ota/chunk'.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import struct
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger("broker_lokal")

FORBIDDEN_DEVICE_PUBLISH = re.compile(r"^iot5/[^/]+/[^/]+/ota/(offer|chunk)$")


def _encode_remaining_length(length: int) -> bytes:
    out = bytearray()
    while True:
        digit = length % 128
        length //= 128
        if length > 0:
            digit |= 0x80
        out.append(digit)
        if length == 0:
            break
    return bytes(out)


async def _read_remaining_length(reader: asyncio.StreamReader) -> int:
    multiplier = 1
    value = 0
    while True:
        b = await reader.readexactly(1)
        encoded = b[0]
        value += (encoded & 127) * multiplier
        multiplier *= 128
        if (encoded & 128) == 0:
            return value
        if multiplier > 128 * 128 * 128:
            raise ValueError("Remaining length tidak sah")


def _decode_utf8(buf: bytes, offset: int) -> Tuple[str, int]:
    (slen,) = struct.unpack_from("!H", buf, offset)
    offset += 2
    s = buf[offset : offset + slen].decode("utf-8")
    return s, offset + slen


def _encode_utf8(text: str) -> bytes:
    raw = text.encode("utf-8")
    return struct.pack("!H", len(raw)) + raw


def topic_matches(pattern: str, topic: str) -> bool:
    """Mencocokkan filter topik MQTT ('+' dan '#') dengan topik aktual."""
    p_parts = pattern.split("/")
    t_parts = topic.split("/")
    for idx, p in enumerate(p_parts):
        if p == "#":
            return True
        if idx >= len(t_parts):
            return False
        if p != "+" and p != t_parts[idx]:
            return False
    return len(p_parts) == len(t_parts)


@dataclass
class ClientSession:
    client_id: str
    writer: asyncio.StreamWriter
    is_platform: bool = False
    clean_session: bool = True
    will_topic: Optional[str] = None
    will_payload: bytes = b""
    will_qos: int = 0
    will_retain: bool = False
    subscriptions: Dict[str, int] = field(default_factory=dict)
    next_pkt_id: int = 1
    graceful_disconnect: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def alloc_packet_id(self) -> int:
        pid = self.next_pkt_id
        self.next_pkt_id = 1 if self.next_pkt_id >= 65535 else self.next_pkt_id + 1
        return pid


class LocalMQTTBroker:
    """Broker MQTT 3.1.1 asinkron untuk pengembangan & uji integrasi 5A-5C."""

    def __init__(self, host: str = "127.0.0.1", port: int = 1883, enforce_acl: bool = True):
        self.host = host
        self.port = port
        self.enforce_acl = enforce_acl
        self.clients: Dict[str, ClientSession] = {}
        self.retained: Dict[str, Tuple[bytes, int]] = {}
        self._server: Optional[asyncio.AbstractServer] = None

    async def start(self) -> int:
        self._server = await asyncio.start_server(self._handle_client, self.host, self.port)
        sock = self._server.sockets[0]
        actual_port = sock.getsockname()[1]
        self.port = actual_port
        logger.info("Broker MQTT lokal berjalan di %s:%s", self.host, self.port)
        return actual_port

    async def stop(self) -> None:
        for client in list(self.clients.values()):
            try:
                client.writer.close()
            except Exception:
                pass
        self.clients.clear()
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def _send_packet(self, client: ClientSession, packet: bytes) -> None:
        async with client.lock:
            if client.writer.is_closing():
                return
            client.writer.write(packet)
            await client.writer.drain()

    def _build_publish(self, topic: str, payload: bytes, qos: int = 0, retain: bool = False, pkt_id: int = 0) -> bytes:
        flags = (1 if retain else 0) | ((qos & 0x03) << 1)
        header_byte = 0x30 | flags
        var_header = bytearray(_encode_utf8(topic))
        if qos > 0:
            var_header.extend(struct.pack("!H", pkt_id))
        body = bytes(var_header) + payload
        return bytes([header_byte]) + _encode_remaining_length(len(body)) + body

    async def _deliver_publish(self, topic: str, payload: bytes, qos: int, retain: bool) -> None:
        if retain:
            if len(payload) == 0:
                self.retained.pop(topic, None)
            else:
                self.retained[topic] = (payload, qos)

        for client in list(self.clients.values()):
            matched_qos: Optional[int] = None
            for sub_filter, sub_qos in client.subscriptions.items():
                if topic_matches(sub_filter, topic):
                    matched_qos = min(qos, sub_qos) if matched_qos is None else max(matched_qos, min(qos, sub_qos))
            if matched_qos is not None:
                pkt_id = client.alloc_packet_id() if matched_qos > 0 else 0
                pkt = self._build_publish(topic, payload, qos=matched_qos, retain=False, pkt_id=pkt_id)
                try:
                    await self._send_packet(client, pkt)
                except Exception:
                    pass

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        session: Optional[ClientSession] = None
        try:
            # Paket pertama wajib CONNECT (0x10)
            first = await reader.readexactly(1)
            if (first[0] >> 4) != 1:
                return
            rem_len = await _read_remaining_length(reader)
            payload_bytes = await reader.readexactly(rem_len)
            session = self._parse_connect(payload_bytes, writer)
            if session is None:
                return

            # Gantikan koneksi lama dengan client_id sama bila ada
            old = self.clients.pop(session.client_id, None)
            if old is not None:
                old.graceful_disconnect = True
                try:
                    old.writer.close()
                except Exception:
                    pass
            self.clients[session.client_id] = session

            # Kirim CONNACK (Session Present=0, Return Code=0)
            await self._send_packet(session, b"\x20\x02\x00\x00")

            while True:
                header = await reader.readexactly(1)
                pkt_type = header[0] >> 4
                flags = header[0] & 0x0F
                rem_len = await _read_remaining_length(reader)
                body = await reader.readexactly(rem_len) if rem_len > 0 else b""

                if pkt_type == 3:  # PUBLISH
                    qos = (flags >> 1) & 0x03
                    retain = bool(flags & 0x01)
                    topic, off = _decode_utf8(body, 0)
                    pkt_id = 0
                    if qos > 0:
                        (pkt_id,) = struct.unpack_from("!H", body, off)
                        off += 2
                    msg_payload = body[off:]

                    if self.enforce_acl and not session.is_platform and FORBIDDEN_DEVICE_PUBLISH.match(topic):
                        logger.warning("ACL menolak publish perangkat %s ke %s", session.client_id, topic)
                        if qos == 1:
                            await self._send_packet(session, b"\x40\x02" + struct.pack("!H", pkt_id))
                        continue

                    if qos == 1:
                        await self._send_packet(session, b"\x40\x02" + struct.pack("!H", pkt_id))

                    await self._deliver_publish(topic, msg_payload, qos=qos, retain=retain)

                elif pkt_type == 4:  # PUBACK
                    pass

                elif pkt_type == 8:  # SUBSCRIBE
                    (pkt_id,) = struct.unpack_from("!H", body, 0)
                    off = 2
                    granted: List[int] = []
                    new_topics: List[Tuple[str, int]] = []
                    while off < len(body):
                        t_filter, off = _decode_utf8(body, off)
                        req_qos = body[off] & 0x03
                        off += 1
                        session.subscriptions[t_filter] = req_qos
                        granted.append(req_qos)
                        new_topics.append((t_filter, req_qos))
                    suback = b"\x90" + _encode_remaining_length(2 + len(granted)) + struct.pack("!H", pkt_id) + bytes(granted)
                    await self._send_packet(session, suback)
                    # Kirim retained messages yang cocok
                    for t_filter, req_qos in new_topics:
                        for r_topic, (r_payload, r_qos) in list(self.retained.items()):
                            if topic_matches(t_filter, r_topic):
                                eff_qos = min(req_qos, r_qos)
                                r_pid = session.alloc_packet_id() if eff_qos > 0 else 0
                                await self._send_packet(
                                    session,
                                    self._build_publish(r_topic, r_payload, qos=eff_qos, retain=True, pkt_id=r_pid),
                                )

                elif pkt_type == 10:  # UNSUBSCRIBE
                    (pkt_id,) = struct.unpack_from("!H", body, 0)
                    off = 2
                    while off < len(body):
                        t_filter, off = _decode_utf8(body, off)
                        session.subscriptions.pop(t_filter, None)
                    await self._send_packet(session, b"\xb0\x02" + struct.pack("!H", pkt_id))

                elif pkt_type == 12:  # PINGREQ
                    await self._send_packet(session, b"\xd0\x00")

                elif pkt_type == 14:  # DISCONNECT
                    session.graceful_disconnect = True
                    break

        except (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError, OSError):
            pass
        except Exception as exc:
            logger.debug("Kesalahan sesi klien MQTT: %s", exc)
        finally:
            if session is not None:
                if self.clients.get(session.client_id) is session:
                    self.clients.pop(session.client_id, None)
                if not session.graceful_disconnect and session.will_topic:
                    # Picu Last Will and Testament (alasan: "will")
                    try:
                        await self._deliver_publish(
                            session.will_topic,
                            session.will_payload,
                            qos=session.will_qos,
                            retain=session.will_retain,
                        )
                    except Exception:
                        pass
            try:
                writer.close()
            except Exception:
                pass

    def _parse_connect(self, data: bytes, writer: asyncio.StreamWriter) -> Optional[ClientSession]:
        proto_name, off = _decode_utf8(data, 0)
        if proto_name not in ("MQTT", "MQIsdp"):
            return None
        _proto_level = data[off]
        connect_flags = data[off + 1]
        _keepalive = struct.unpack_from("!H", data, off + 2)[0]
        off += 4

        clean_session = bool(connect_flags & 0x02)
        will_flag = bool(connect_flags & 0x04)
        will_qos = (connect_flags >> 3) & 0x03
        will_retain = bool(connect_flags & 0x20)
        password_flag = bool(connect_flags & 0x40)
        username_flag = bool(connect_flags & 0x80)

        client_id, off = _decode_utf8(data, off)
        if not client_id:
            client_id = f"anon-{id(writer)}"

        will_topic = None
        will_payload = b""
        if will_flag:
            will_topic, off = _decode_utf8(data, off)
            (wlen,) = struct.unpack_from("!H", data, off)
            off += 2
            will_payload = data[off : off + wlen]
            off += wlen

        username = None
        if username_flag and off < len(data):
            username, off = _decode_utf8(data, off)
        if password_flag and off < len(data):
            _pw, off = _decode_utf8(data, off)

        is_platform = client_id.startswith("iot5_5c") or username == "platform_5c"
        return ClientSession(
            client_id=client_id,
            writer=writer,
            is_platform=is_platform,
            clean_session=clean_session,
            will_topic=will_topic,
            will_payload=will_payload,
            will_qos=will_qos,
            will_retain=will_retain,
        )


async def run_broker(host: str, port: int) -> None:
    broker = LocalMQTTBroker(host=host, port=port)
    await broker.start()
    try:
        while True:
            await asyncio.sleep(3600)
    except asyncio.CancelledError:
        await broker.stop()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    h = os.getenv("MQTT_HOST", "127.0.0.1")
    p = int(os.getenv("MQTT_PORT", "1883"))
    try:
        asyncio.run(run_broker(h, p))
    except KeyboardInterrupt:
        pass
