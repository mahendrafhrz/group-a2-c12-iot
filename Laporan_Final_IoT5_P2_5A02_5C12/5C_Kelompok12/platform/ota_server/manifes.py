"""Pembangkit manifes JSON OTA sesuai Kontrak OTA v1.0 (Lampiran B)."""

from __future__ import annotations

import math
from typing import Any, Dict

from platform.ingestion.validator import utc_now_iso


def build_manifest(
    campaign_id: str,
    device_id: str,
    tenant: str,
    firmware: Dict[str, Any],
    chunk_size_byte: int = 512,
    timeout_unduh_s: int = 120,
    timeout_self_test_s: int = 60,
    min_fw_version_code: int = 0,
    allow_downgrade: bool = False,
    ts: str | None = None,
) -> Dict[str, Any]:
    """Membangkitkan muatan JSON `ota/offer` sesuai kontrak Lampiran B & v1.0."""
    if chunk_size_byte <= 0:
        raise ValueError("chunk_size_byte harus > 0")
    fw_size = int(firmware["fw_size_byte"])
    chunk_count = max(1, math.ceil(fw_size / chunk_size_byte))

    return {
        "schema_version": "1.0",
        "campaign_id": campaign_id,
        "device_id": device_id,
        "tenant": tenant,
        "fw_version": firmware["fw_version"],
        "fw_version_code": int(firmware["fw_version_code"]),
        "fw_sha256": firmware["fw_sha256"],
        "fw_size_byte": fw_size,
        "chunk_size_byte": int(chunk_size_byte),
        "chunk_count": chunk_count,
        "chunk_encoding": "base64",
        "min_fw_version_code": int(min_fw_version_code),
        "allow_downgrade": bool(allow_downgrade),
        "timeout_unduh_s": int(timeout_unduh_s),
        "timeout_self_test_s": int(timeout_self_test_s),
        "ts": ts or utc_now_iso(),
        "catatan": firmware.get("catatan_perubahan") or "",
    }
