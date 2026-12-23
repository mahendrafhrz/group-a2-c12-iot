"""Pemantau status OTA, deteksi perangkat mandek, dan riwayat kampanye gagal."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from platform.basisdata.db import session
from platform.ingestion.validator import WIB, parse_iso_wib

TERMINAL_STATES = {"IDLE", "CONFIRMED", "FAILED", "ROLLED_BACK"}


def refresh_stalled_devices(
    stall_threshold_s: Optional[int] = None,
    now_dt: Optional[datetime] = None,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Menandai perangkat OTA non-terminal sebagai `mandek=1` bila melebihi ambang waktu."""
    threshold = stall_threshold_s if stall_threshold_s is not None else int(os.getenv("OTA_STALL_THRESHOLD_S", "60"))
    ref_now = now_dt or datetime.now(WIB)
    stalled: List[Dict[str, Any]] = []

    with session(db_path) as conn:
        rows = conn.execute(
            """
            SELECT s.*, k.tenant, k.timeout_unduh_s, f.fw_version AS target_fw_version
            FROM ota_perangkat_status s
            JOIN ota_kampanye k ON k.campaign_id = s.campaign_id
            JOIN firmware_registri f ON f.id = k.firmware_id
            ORDER BY s.ts_update DESC
            """
        ).fetchall()

        for r in rows:
            d = dict(r)
            if d["state"] in TERMINAL_STATES:
                if d["mandek"]:
                    conn.execute(
                        "UPDATE ota_perangkat_status SET mandek = 0 WHERE campaign_id = ? AND device_id = ?",
                        (d["campaign_id"], d["device_id"]),
                    )
                    d["mandek"] = 0
                d["lama_di_state_detik"] = 0.0
                continue

            ts_masuk = parse_iso_wib(d["ts_masuk_state"])
            ts_upd = parse_iso_wib(d["ts_update"])
            lama_state = max(0.0, (ref_now - ts_masuk).total_seconds())
            lama_diam = max(0.0, (ref_now - ts_upd).total_seconds())
            is_stalled = lama_diam >= threshold
            d["lama_di_state_detik"] = round(lama_state, 2)
            d["lama_diam_detik"] = round(lama_diam, 2)

            if is_stalled != bool(d["mandek"]):
                conn.execute(
                    "UPDATE ota_perangkat_status SET mandek = ? WHERE campaign_id = ? AND device_id = ?",
                    (1 if is_stalled else 0, d["campaign_id"], d["device_id"]),
                )
                d["mandek"] = 1 if is_stalled else 0

            if is_stalled:
                stalled.append(d)

    return stalled


def get_ota_overview(
    stall_threshold_s: Optional[int] = None,
    now_dt: Optional[datetime] = None,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Mengembalikan ringkasan kampanye aktif, perangkat mandek, dan riwayat kampanye gagal."""
    refresh_stalled_devices(stall_threshold_s=stall_threshold_s, now_dt=now_dt, db_path=db_path)
    ref_now = now_dt or datetime.now(WIB)

    with session(db_path) as conn:
        campaigns = [
            dict(r)
            for r in conn.execute(
                """
                SELECT k.*, f.fw_version, f.fw_version_code, f.fw_sha256,
                       s.state, s.chunk_diterima, s.chunk_total, s.ts_masuk_state,
                       s.ts_update, s.error_code, s.error_message, s.mandek
                FROM ota_kampanye k
                JOIN firmware_registri f ON f.id = k.firmware_id
                LEFT JOIN ota_perangkat_status s
                  ON s.campaign_id = k.campaign_id AND s.device_id = k.target_device_id
                ORDER BY k.ts_dibuat DESC
                """
            ).fetchall()
        ]
        for c in campaigns:
            if c.get("ts_masuk_state") and c.get("state") not in TERMINAL_STATES:
                c["lama_di_state_detik"] = round(
                    max(0.0, (ref_now - parse_iso_wib(c["ts_masuk_state"])).total_seconds()), 2
                )
            else:
                c["lama_di_state_detik"] = 0.0

        failed_history = [c for c in campaigns if c["status_kampanye"] in ("GAGAL", "ROLLBACK")]

    return {
        "kampanye": campaigns,
        "riwayat_gagal": failed_history,
        "jumlah_mandek": sum(1 for c in campaigns if c.get("mandek") == 1),
    }
