"""Validator muatan MQTT sesuai aturan V1-V8 dan berkas skema muatan_v1.0.json."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from jsonschema import Draft202012Validator

from platform.basisdata.db import INTEGRITY_ERRORS

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_SCHEMA_PATH = ROOT_DIR / "platform" / "skema" / "muatan_v1.0.json"

ALLOWED_SUBTOPICS = {
    "telemetry/inference",
    "telemetry/raw",
    "telemetry/health",
    "event/alarm",
    "state/online",
    "ota/status",
    "ota/ack",
}

DEFAULT_MAX_PAYLOAD_BYTES = 4096

GAS_CLASSES: Dict[int, str] = {
    1: "Etanol",
    2: "Etilena",
    3: "Amonia",
    4: "Asetaldehida",
    5: "Aseton",
    6: "Toluena",
}

_GAS_ALIAS_MAP: Dict[str, Tuple[int, str]] = {
    "1": (1, "Etanol"),
    "1 (etanol)": (1, "Etanol"),
    "etanol": (1, "Etanol"),
    "ethanol": (1, "Etanol"),
    "2": (2, "Etilena"),
    "2 (etilena)": (2, "Etilena"),
    "etilena": (2, "Etilena"),
    "ethylene": (2, "Etilena"),
    "3": (3, "Amonia"),
    "3 (amonia)": (3, "Amonia"),
    "amonia": (3, "Amonia"),
    "ammonia": (3, "Amonia"),
    "4": (4, "Asetaldehida"),
    "4 (asetaldehida)": (4, "Asetaldehida"),
    "asetaldehida": (4, "Asetaldehida"),
    "acetaldehyde": (4, "Asetaldehida"),
    "5": (5, "Aseton"),
    "5 (aseton)": (5, "Aseton"),
    "aseton": (5, "Aseton"),
    "acetone": (5, "Aseton"),
    "6": (6, "Toluena"),
    "6 (toluena)": (6, "Toluena"),
    "toluena": (6, "Toluena"),
    "toluene": (6, "Toluena"),
}


def normalize_gas_classification(
    label: Optional[str],
    kelas: Optional[Any] = None,
) -> Tuple[Optional[int], Optional[str], Optional[str]]:
    """Menormalisasi klasifikasi 6 gas P2 (1: Etanol .. 6: Toluena)."""
    if kelas is not None:
        try:
            k_int = int(kelas)
            if k_int in GAS_CLASSES:
                nama = GAS_CLASSES[k_int]
                return k_int, nama, nama
        except (TypeError, ValueError):
            pass

    if label is not None:
        key = str(label).strip().lower()
        if key in _GAS_ALIAS_MAP:
            k_int, nama = _GAS_ALIAS_MAP[key]
            return k_int, nama, nama
        return None, None, str(label)

    return None, None, None


@dataclass
class IngestionResult:
    status: str  # "diterima" | "duplikat" | "ditolak"
    alasan: Optional[str] = None
    detail: Optional[str] = None
    di_luar_rentang: bool = False
    device_id: Optional[str] = None
    subtopik: Optional[str] = None


@lru_cache(maxsize=4)
def load_schema(schema_path: str = str(DEFAULT_SCHEMA_PATH)) -> Dict[str, Any]:
    """Memuat berkas skema JSON resmi (bukan validasi ad-hoc)."""
    return json.loads(Path(schema_path).read_text(encoding="utf-8"))


WIB = timezone(timedelta(hours=7), name="WIB")


def wib_now_iso() -> str:
    """Mengembalikan stempel waktu saat ini dalam zona waktu WIB (Asia/Jakarta, +07:00)."""
    return datetime.now(WIB).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "+07:00"


def parse_iso_wib(ts_str: str) -> datetime:
    """Mengurai string ISO-8601 (UTC 'Z' atau offset apa pun) dan mengonversinya ke WIB (+07:00)."""
    cleaned = ts_str.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=WIB)
    return dt.astimezone(WIB)


def to_iso_wib(dt: datetime) -> str:
    """Memformat objek datetime ke string ISO-8601 WIB (+07:00)."""
    return dt.astimezone(WIB).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "+07:00"


# Alias kompatibilitas mundur (semuanya kini mengembalikan/memakai waktu WIB +07:00)
utc_now_iso = wib_now_iso
parse_iso_utc = parse_iso_wib
to_iso_utc = to_iso_wib


def parse_topic(topic: str) -> Optional[Tuple[str, str, str]]:
    """Memecah topik `iot5/{tenant}/{device_id}/{kategori}/{subtopik}`."""
    parts = topic.split("/")
    if len(parts) != 5 or parts[0] != "iot5":
        return None
    tenant, device_id, kategori, sub = parts[1], parts[2], parts[3], parts[4]
    if not tenant or not device_id or not kategori or not sub:
        return None
    subtopik = f"{kategori}/{sub}"
    if subtopik not in ALLOWED_SUBTOPICS:
        return None
    return tenant, device_id, subtopik


def _check_out_of_range(subtopik: str, payload: Dict[str, Any], schema: Dict[str, Any]) -> bool:
    """Aturan V8: deteksi nilai numerik di luar rentang wajar (tanpa menolak)."""
    sub_def = schema.get("$defs", {}).get(subtopik, {})
    ranges = sub_def.get("ranges", {})
    for field_name, bounds in ranges.items():
        if field_name in payload and isinstance(payload[field_name], (int, float)) and not isinstance(payload[field_name], bool):
            val = float(payload[field_name])
            if val < bounds[0] or val > bounds[1]:
                return True

    if subtopik == "telemetry/raw":
        sensor_ranges = sub_def.get("sensor_ranges", {})
        sensors = payload.get("sensors", {})
        if isinstance(sensors, dict):
            for s_name, s_val in sensors.items():
                if s_name in sensor_ranges and isinstance(s_val, (int, float)) and not isinstance(s_val, bool):
                    lo, hi = sensor_ranges[s_name]
                    if float(s_val) < lo or float(s_val) > hi:
                        return True
    return False


def _validate_against_schema(
    payload: Dict[str, Any],
    subtopik: str,
    topic_device_id: str,
    schema: Dict[str, Any],
    topic_tenant: Optional[str] = None,
) -> Optional[Tuple[str, str]]:
    """Menjalankan aturan V2, V3, V4, V5 berbasis berkas skema JSON."""
    # V2: versi skema tidak dikenal (bila medan ada tapi bukan versi yang didukung)
    valid_versions = {"1.0"}
    if "schema_version" in payload:
        sv = payload["schema_version"]
        if not isinstance(sv, str):
            return "tipe_salah", "schema_version harus string"
        if sv not in valid_versions:
            return "versi_tidak_dikenal", f"schema_version '{sv}' tidak didukung"

    # Validasi amplop terhadap skema utama
    env_validator = Draft202012Validator(schema)
    env_errors = sorted(env_validator.iter_errors(payload), key=lambda e: list(e.path))
    if env_errors:
        err = env_errors[0]
        if err.validator == "required":
            return "medan_hilang", err.message
        return "tipe_salah", err.message

    # V5: device_id atau tenant muatan != topik
    if payload["device_id"] != topic_device_id:
        return "id_tidak_cocok", f"payload='{payload['device_id']}' != topik='{topic_device_id}'"
    if topic_tenant is not None and payload["tenant"] != topic_tenant:
        return "id_tidak_cocok", f"tenant payload='{payload['tenant']}' != topik='{topic_tenant}'"

    # Validasi format timestamp ISO-8601
    try:
        parse_iso_utc(payload["ts"])
    except Exception:
        return "tipe_salah", "Medan 'ts' bukan stempel waktu ISO-8601 yang sah"

    # Validasi skema khusus subtopik ($defs[subtopik])
    sub_schema = schema.get("$defs", {}).get(subtopik)
    if sub_schema is None:
        return "topik_tidak_sah", f"Tidak ada definisi skema untuk {subtopik}"

    sub_validator = Draft202012Validator(sub_schema)
    sub_errors = sorted(sub_validator.iter_errors(payload), key=lambda e: list(e.path))
    if sub_errors:
        err = sub_errors[0]
        if err.validator == "anyOf" and isinstance(sub_schema.get("anyOf"), list):
            best_errs = None
            for branch in sub_schema["anyOf"]:
                b_errs = sorted(Draft202012Validator(branch).iter_errors(payload), key=lambda e: list(e.path))
                if best_errs is None or len(b_errs) < len(best_errs):
                    best_errs = b_errs
            if best_errs:
                non_req = [e for e in best_errs if e.validator != "required"]
                err = non_req[0] if non_req else best_errs[0]
        if err.validator == "required":
            return "medan_hilang", err.message
        return "tipe_salah", err.message

    return None


def _increment_counter(
    conn: Any,
    device_id: str,
    ts_iso: str,
    synthetic: int,
    col: str,
) -> None:
    jam_wib = to_iso_wib(parse_iso_wib(ts_iso))[:13] + ":00:00+07:00"
    conn.execute(
        f"""
        INSERT INTO penghitung_penerimaan (device_id, jam_utc, synthetic, {col})
        VALUES (?, ?, ?, 1)
        ON CONFLICT(device_id, jam_utc, synthetic)
        DO UPDATE SET {col} = penghitung_penerimaan.{col} + 1
        """,
        (device_id, jam_wib, synthetic),
    )


def _record_dead_letter(
    conn: sqlite3.Connection,
    topik: str,
    device_id_topik: Optional[str],
    alasan: str,
    detail: str,
    ukuran_byte: int,
    raw_text: str,
    ts_terima: str,
    synthetic: int = 0,
) -> None:
    conn.execute(
        """
        INSERT INTO surat_mati (topik, device_id_topik, alasan_penolakan, detail, ukuran_byte, muatan_mentah, ts_terima)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (topik, device_id_topik, alasan, detail[:500], ukuran_byte, raw_text[:8192], ts_terima),
    )
    _increment_counter(conn, device_id_topik or "unknown", ts_terima, synthetic, "ditolak")


def _upsert_device_and_state(
    conn: sqlite3.Connection,
    device_id: str,
    tenant: str,
    subtopik: str,
    payload: Dict[str, Any],
    ts_efektif: str,
) -> None:
    conn.execute(
        """
        INSERT INTO perangkat (device_id, tenant, terakhir_terlihat)
        VALUES (?, ?, ?)
        ON CONFLICT(device_id) DO UPDATE SET
            tenant = excluded.tenant,
            terakhir_terlihat = CASE
                WHEN perangkat.terakhir_terlihat IS NULL OR excluded.terakhir_terlihat >= perangkat.terakhir_terlihat
                THEN excluded.terakhir_terlihat
                ELSE perangkat.terakhir_terlihat
            END
        """,
        (device_id, tenant, ts_efektif),
    )

    # D2: versi firmware aktif, slot aktif (A/B), & mode diambil dari telemetri
    if subtopik.startswith("telemetry/"):
        slot_val = payload.get("slot_aktif") or payload.get("active_slot")
        if slot_val in ("A", "B"):
            conn.execute(
                "UPDATE perangkat SET fw_versi_telemetri = ?, slot_aktif = ?, mode_terakhir = ? WHERE device_id = ?",
                (payload["fw_version"], slot_val, payload["mode"], device_id),
            )
        else:
            conn.execute(
                "UPDATE perangkat SET fw_versi_telemetri = ?, mode_terakhir = ? WHERE device_id = ?",
                (payload["fw_version"], payload["mode"], device_id),
            )

    # D1: 3 keadaan perangkat dari state/online (mendukung bool `online` maupun string `status`)
    if subtopik == "state/online":
        if "online" in payload:
            is_online = bool(payload["online"])
        else:
            is_online = str(payload.get("status", "")).lower() == "online"
        alasan = payload["alasan"]
        synthetic = 1 if payload["synthetic"] else 0
        slot_val = payload.get("slot_aktif") or payload.get("active_slot")
        if slot_val in ("A", "B"):
            conn.execute(
                "UPDATE perangkat SET slot_aktif = ? WHERE device_id = ?",
                (slot_val, device_id),
            )

        if is_online:
            new_status = "daring"
            alasan_luring = None
            # Tutup episode luring yang masih terbuka
            open_ep = conn.execute(
                "SELECT id, mulai_ts FROM episode_luring WHERE device_id = ? AND selesai_ts IS NULL ORDER BY id DESC LIMIT 1",
                (device_id,),
            ).fetchone()
            if open_ep is not None:
                dur = max(0.0, (parse_iso_utc(ts_efektif) - parse_iso_utc(open_ep["mulai_ts"])).total_seconds())
                conn.execute(
                    "UPDATE episode_luring SET selesai_ts = ?, durasi_detik = ? WHERE id = ?",
                    (ts_efektif, dur, open_ep["id"]),
                )
        else:
            new_status = "luring_shutdown" if alasan == "shutdown" else "luring_will"
            alasan_luring = alasan
            open_ep = conn.execute(
                "SELECT id FROM episode_luring WHERE device_id = ? AND selesai_ts IS NULL LIMIT 1",
                (device_id,),
            ).fetchone()
            if open_ep is None:
                conn.execute(
                    """
                    INSERT INTO episode_luring (device_id, tenant, alasan, synthetic, mulai_ts)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (device_id, tenant, alasan, synthetic, ts_efektif),
                )

        conn.execute(
            """
            UPDATE perangkat
            SET status_koneksi = ?, alasan_luring = ?, ts_ubah_status = ?
            WHERE device_id = ?
            """,
            (new_status, alasan_luring, ts_efektif, device_id),
        )


def _handle_ota_event(
    conn: sqlite3.Connection,
    device_id: str,
    subtopik: str,
    payload: Dict[str, Any],
    ts_efektif: str,
    ota_ack_hook: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> None:
    campaign_id = payload["campaign_id"]
    synthetic = 1 if payload["synthetic"] else 0

    cmp_row = conn.execute(
        "SELECT campaign_id, chunk_count FROM ota_kampanye WHERE campaign_id = ?",
        (campaign_id,),
    ).fetchone()
    if cmp_row is None:
        return

    if subtopik == "ota/status":
        state = payload["state"]
        chunks_received = payload.get("chunks_received")
        chunk_total = payload.get("chunk_total") or cmp_row["chunk_count"]
        err_code = payload.get("error_code")
        err_msg = payload.get("error_message")

        prev = conn.execute(
            "SELECT state, chunk_diterima FROM ota_perangkat_status WHERE campaign_id = ? AND device_id = ?",
            (campaign_id, device_id),
        ).fetchone()

        if prev is None:
            conn.execute(
                """
                INSERT INTO ota_perangkat_status (
                    campaign_id, device_id, state, chunk_diterima, chunk_total,
                    ts_masuk_state, ts_update, error_code, error_message, mandek
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    campaign_id,
                    device_id,
                    state,
                    chunks_received if chunks_received is not None else 0,
                    chunk_total,
                    ts_efektif,
                    ts_efektif,
                    err_code,
                    err_msg,
                ),
            )
            conn.execute(
                """
                INSERT INTO ota_riwayat_state (campaign_id, device_id, state, ts_masuk, synthetic)
                VALUES (?, ?, ?, ?, ?)
                """,
                (campaign_id, device_id, state, ts_efektif, synthetic),
            )
        else:
            state_changed = prev["state"] != state
            new_chunks = chunks_received if chunks_received is not None else prev["chunk_diterima"]
            if state_changed:
                # Tutup durasi keadaan sebelumnya
                last_hist = conn.execute(
                    """
                    SELECT id, ts_masuk FROM ota_riwayat_state
                    WHERE campaign_id = ? AND device_id = ? AND ts_keluar IS NULL
                    ORDER BY id DESC LIMIT 1
                    """,
                    (campaign_id, device_id),
                ).fetchone()
                if last_hist is not None:
                    dur = max(0.0, (parse_iso_utc(ts_efektif) - parse_iso_utc(last_hist["ts_masuk"])).total_seconds())
                    conn.execute(
                        "UPDATE ota_riwayat_state SET ts_keluar = ?, durasi_detik = ? WHERE id = ?",
                        (ts_efektif, dur, last_hist["id"]),
                    )
                conn.execute(
                    """
                    INSERT INTO ota_riwayat_state (campaign_id, device_id, state, ts_masuk, synthetic)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (campaign_id, device_id, state, ts_efektif, synthetic),
                )
            conn.execute(
                """
                UPDATE ota_perangkat_status
                SET state = ?,
                    chunk_diterima = ?,
                    chunk_total = ?,
                    ts_masuk_state = CASE WHEN ? = 1 THEN ? ELSE ts_masuk_state END,
                    ts_update = ?,
                    error_code = ?,
                    error_message = ?,
                    mandek = 0
                WHERE campaign_id = ? AND device_id = ?
                """,
                (
                    state,
                    new_chunks,
                    chunk_total,
                    1 if state_changed else 0,
                    ts_efektif,
                    ts_efektif,
                    err_code,
                    err_msg,
                    campaign_id,
                    device_id,
                ),
            )

        if state == "CONFIRMED":
            conn.execute(
                "UPDATE ota_kampanye SET status_kampanye = 'BERHASIL', ts_selesai = ? WHERE campaign_id = ?",
                (ts_efektif, campaign_id),
            )
        elif state == "FAILED":
            conn.execute(
                "UPDATE ota_kampanye SET status_kampanye = 'GAGAL', alasan_gagal = ?, ts_selesai = ? WHERE campaign_id = ?",
                (err_msg or err_code or "FAILED", ts_efektif, campaign_id),
            )
        elif state == "ROLLED_BACK":
            conn.execute(
                "UPDATE ota_kampanye SET status_kampanye = 'ROLLBACK', alasan_gagal = ?, ts_selesai = ? WHERE campaign_id = ?",
                (err_msg or err_code or "ROLLED_BACK", ts_efektif, campaign_id),
            )

    elif subtopik == "ota/ack":
        if payload["status"] == "ok":
            idx_done = payload["chunk_index"] + 1
            conn.execute(
                """
                UPDATE ota_perangkat_status
                SET chunk_diterima = CASE WHEN chunk_diterima < ? THEN ? ELSE chunk_diterima END,
                    ts_update = ?,
                    mandek = 0
                WHERE campaign_id = ? AND device_id = ?
                """,
                (idx_done, idx_done, ts_efektif, campaign_id, device_id),
            )
        if ota_ack_hook is not None:
            ota_ack_hook(payload)


def process_mqtt_message(
    conn: Any,
    topic: str,
    raw_payload: bytes,
    ts_terima: Optional[str] = None,
    max_payload_bytes: Optional[int] = None,
    schema_path: Optional[str] = None,
    ota_ack_hook: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> IngestionResult:
    """Memproses satu pesan MQTT masuk: validasi V1-V8, deduplikasi DB, dan penyimpanan."""
    ts_now = to_iso_wib(parse_iso_wib(ts_terima)) if ts_terima else wib_now_iso()
    limit_bytes = max_payload_bytes if max_payload_bytes is not None else int(os.getenv("MAX_PAYLOAD_BYTES", DEFAULT_MAX_PAYLOAD_BYTES))
    schema = load_schema(schema_path or str(DEFAULT_SCHEMA_PATH))

    parsed_topic = parse_topic(topic)
    if parsed_topic is None:
        raw_text = raw_payload.decode("utf-8", errors="replace")
        _record_dead_letter(conn, topic, None, "topik_tidak_sah", "Pola topik tidak sesuai kontrak", len(raw_payload), raw_text, ts_now)
        return IngestionResult(status="ditolak", alasan="topik_tidak_sah", detail="Pola topik tidak sah")

    tenant_topik, device_id_topik, subtopik = parsed_topic
    raw_text = raw_payload.decode("utf-8", errors="replace")

    # V6: batas ukuran muatan
    if len(raw_payload) > limit_bytes:
        _record_dead_letter(
            conn,
            topic,
            device_id_topik,
            "terlalu_besar",
            f"Ukuran {len(raw_payload)} byte melebihi batas {limit_bytes} byte",
            len(raw_payload),
            raw_text,
            ts_now,
        )
        return IngestionResult(status="ditolak", alasan="terlalu_besar", device_id=device_id_topik, subtopik=subtopik)

    # V1: JSON sah berbentuk objek
    try:
        payload = json.loads(raw_payload.decode("utf-8"))
    except Exception as exc:
        _record_dead_letter(conn, topic, device_id_topik, "json_tidak_sah", str(exc), len(raw_payload), raw_text, ts_now)
        return IngestionResult(status="ditolak", alasan="json_tidak_sah", detail=str(exc), device_id=device_id_topik, subtopik=subtopik)

    if not isinstance(payload, dict):
        _record_dead_letter(conn, topic, device_id_topik, "json_tidak_sah", "Muatan JSON harus berupa objek", len(raw_payload), raw_text, ts_now)
        return IngestionResult(status="ditolak", alasan="json_tidak_sah", detail="Bukan objek JSON", device_id=device_id_topik, subtopik=subtopik)

    # V2, V3, V4, V5 berbasis berkas skema
    validation_err = _validate_against_schema(payload, subtopik, device_id_topik, schema, topic_tenant=tenant_topik)
    if validation_err is not None:
        alasan, detail = validation_err
        syn = 1 if payload.get("synthetic") is True else 0
        _record_dead_letter(conn, topic, device_id_topik, alasan, detail, len(raw_payload), raw_text, ts_now, synthetic=syn)
        return IngestionResult(status="ditolak", alasan=alasan, detail=detail, device_id=device_id_topik, subtopik=subtopik)

    # V8: tandai nilai di luar rentang namun tetap simpan
    out_of_range = _check_out_of_range(subtopik, payload, schema)

    device_id = payload["device_id"]
    tenant = payload["tenant"] or tenant_topik
    msg_id = payload["msg_id"]
    synthetic = 1 if payload["synthetic"] else 0
    ts_sync = 1 if payload["ts_sync"] else 0
    ts_perangkat_iso = to_iso_utc(parse_iso_utc(payload["ts"]))
    ts_efektif = ts_perangkat_iso if ts_sync == 1 else ts_now
    muatan_json = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)

    # Simpan ke tabel terpisah & andalkan UNIQUE(device_id, msg_id) di tingkat DB (V7)
    # SAVEPOINT menjaga transaksi PostgreSQL tetap sehat jika UniqueViolation terjadi
    conn.execute("SAVEPOINT sp_dedup")
    try:
        if subtopik.startswith("telemetry/"):
            slot_aktif = payload.get("slot_aktif") or payload.get("active_slot") or "A"
            if slot_aktif not in ("A", "B"):
                slot_aktif = "A"
            if "kelas" in payload:
                kelas_raw = payload.get("kelas")
            elif "class_id" in payload:
                kelas_raw = payload.get("class_id")
            elif payload.get("label_idx") is not None:
                kelas_raw = int(payload["label_idx"]) + 1
            else:
                kelas_raw = None
            kelas_gas, nama_gas, norm_label = normalize_gas_classification(
                payload.get("label"),
                kelas_raw,
            )
            nilai_val = payload.get("value") if "value" in payload else payload.get("nilai")
            conf_val = payload.get("confidence")
            if payload.get("latency_ms") is not None:
                latensi_val = payload.get("latency_ms")
            elif payload.get("latensi_inferensi_us") is not None:
                latensi_val = round(float(payload["latensi_inferensi_us"]) / 1000.0, 3)
            else:
                latensi_val = None
            conn.execute(
                """
                INSERT INTO telemetri (
                    device_id, tenant, msg_id, subtopik, schema_version, mode, synthetic,
                    ts_perangkat, ts_sync, ts_terima, ts_efektif, fw_version, slot_aktif,
                    kelas_gas, nama_gas, label_inferensi, nilai_inferensi, skor_kepercayaan, latensi_ms,
                    di_luar_rentang, muatan_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    device_id,
                    tenant,
                    msg_id,
                    subtopik,
                    payload["schema_version"],
                    payload["mode"],
                    synthetic,
                    ts_perangkat_iso,
                    ts_sync,
                    ts_now,
                    ts_efektif,
                    payload["fw_version"],
                    slot_aktif,
                    kelas_gas,
                    nama_gas,
                    norm_label,
                    nilai_val,
                    conf_val,
                    latensi_val,
                    1 if out_of_range else 0,
                    muatan_json,
                ),
            )
        else:
            kode_kejadian = payload.get("alarm_code") or payload.get("jenis") or payload.get("alasan") or payload.get("state") or payload.get("status")
            raw_tingkat = payload.get("severity") or payload.get("tingkat")
            tingkat_map = {"peringatan": "warning", "kritis": "critical"}
            tingkat = tingkat_map.get(str(raw_tingkat).lower(), raw_tingkat) if raw_tingkat is not None else None
            pesan = payload.get("message") or payload.get("pesan") or payload.get("error_message")
            if "active" in payload:
                aktif = 1 if payload.get("active") is True else 0
            else:
                aktif = 1 if subtopik == "event/alarm" else 0
            conn.execute(
                """
                INSERT INTO kejadian (
                    device_id, tenant, msg_id, subtopik, schema_version, mode, synthetic,
                    ts_perangkat, ts_sync, ts_terima, ts_efektif,
                    kode_kejadian, tingkat, pesan, aktif, muatan_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    device_id,
                    tenant,
                    msg_id,
                    subtopik,
                    payload["schema_version"],
                    payload["mode"],
                    synthetic,
                    ts_perangkat_iso,
                    ts_sync,
                    ts_now,
                    ts_efektif,
                    kode_kejadian,
                    tingkat,
                    pesan,
                    aktif,
                    muatan_json,
                ),
            )
        conn.execute("RELEASE SAVEPOINT sp_dedup")
    except INTEGRITY_ERRORS:
        conn.execute("ROLLBACK TO SAVEPOINT sp_dedup")
        conn.execute("RELEASE SAVEPOINT sp_dedup")
        # V7: duplikat (device_id, msg_id) dibuang dan dicatat sebagai duplikat
        _increment_counter(conn, device_id, ts_now, synthetic, "duplikat")
        return IngestionResult(
            status="duplikat",
            alasan="msg_id_duplikat",
            device_id=device_id,
            subtopik=subtopik,
        )

    _increment_counter(conn, device_id, ts_now, synthetic, "diterima")
    _upsert_device_and_state(conn, device_id, tenant, subtopik, payload, ts_efektif)

    if subtopik in ("ota/status", "ota/ack"):
        _handle_ota_event(conn, device_id, subtopik, payload, ts_efektif, ota_ack_hook=ota_ack_hook)

    return IngestionResult(
        status="diterima",
        di_luar_rentang=out_of_range,
        device_id=device_id,
        subtopik=subtopik,
    )
