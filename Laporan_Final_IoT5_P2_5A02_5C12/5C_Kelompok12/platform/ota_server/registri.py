"""Registri biner firmware dengan hash SHA-256 dan ekspor CSV."""

from __future__ import annotations

import csv
import hashlib
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from platform.basisdata.db import ROOT_DIR, session
from platform.ingestion.validator import utc_now_iso

DEFAULT_FW_DIR = ROOT_DIR / "data" / "firmware"


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def register_firmware(
    fw_version: str,
    fw_version_code: int,
    filename: str,
    binary_bytes: bytes,
    catatan_perubahan: str = "",
    db_path: Optional[Path] = None,
    firmware_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Menyimpan biner firmware ke disk dan mencatat metadata di basis data."""
    if not binary_bytes:
        raise ValueError("Biner firmware tidak boleh kosong")

    fw_dir = firmware_dir or Path(os.getenv("OTA_FIRMWARE_DIR", str(DEFAULT_FW_DIR)))
    fw_dir.mkdir(parents=True, exist_ok=True)

    sha256_hex = compute_sha256(binary_bytes)
    size_byte = len(binary_bytes)
    safe_name = Path(filename).name.replace(" ", "_")
    stored_name = f"{fw_version}_{sha256_hex[:12]}_{safe_name}"
    stored_path = fw_dir / stored_name
    stored_path.write_bytes(binary_bytes)

    now_iso = utc_now_iso()
    with session(db_path) as conn:
        existing = conn.execute(
            "SELECT * FROM firmware_registri WHERE fw_version = ? AND fw_sha256 = ?",
            (fw_version, sha256_hex),
        ).fetchone()
        if existing is not None:
            return dict(existing)

        row = conn.execute(
            """
            INSERT INTO firmware_registri (
                fw_version, fw_version_code, nama_file, path_biner,
                fw_sha256, fw_size_byte, tanggal_unggah, catatan_perubahan
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            RETURNING *
            """,
            (
                fw_version,
                int(fw_version_code),
                safe_name,
                str(stored_path),
                sha256_hex,
                size_byte,
                now_iso,
                catatan_perubahan,
            ),
        ).fetchone()
        return dict(row)


def list_firmware(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    with session(db_path) as conn:
        rows = conn.execute("SELECT * FROM firmware_registri ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]


def export_registry_csv(out_path: Path, db_path: Optional[Path] = None) -> Path:
    """Mengekspor daftar firmware ke `hasil/registri_firmware.csv`."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows = list_firmware(db_path)
    fields = ["id", "fw_version", "fw_version_code", "nama_file", "fw_sha256", "fw_size_byte", "tanggal_unggah", "catatan_perubahan"]
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fields})
    return out_path
