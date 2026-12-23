"""Tahap 1 rantai laporan: eksekusi kueri SQL agregasi (menyaring synthetic=0)."""

from __future__ import annotations

import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from platform.basisdata.db import ROOT_DIR, connect, get_db_path
from platform.ingestion.validator import parse_iso_wib, to_iso_wib

QUERY_DIR = ROOT_DIR / "laporan_otomatis" / "query"


def _load_sql(name: str) -> str:
    return (QUERY_DIR / name).read_text(encoding="utf-8")


def _json_default(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return float(obj)
    return str(obj)


def run_aggregation(
    awal: str,
    akhir: str,
    db_path: Optional[Union[Path, str]] = None,
    hasil_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Menjalankan 6 kueri agregasi dan menulis berkas CSV/JSON perantara."""
    out_hasil = hasil_dir or (ROOT_DIR / "hasil")
    dat_dir = out_hasil / "dat"
    dat_dir.mkdir(parents=True, exist_ok=True)

    awal_wib = to_iso_wib(parse_iso_wib(awal))
    akhir_wib = to_iso_wib(parse_iso_wib(akhir))
    awal_jam = awal_wib[:13] + ":00:00+07:00"
    akhir_jam = akhir_wib[:13] + ":59:59+07:00"
    params = {"awal": awal_wib, "akhir": akhir_wib, "awal_jam": awal_jam, "akhir_jam": akhir_jam}

    conn = connect(get_db_path(db_path))
    try:
        perangkat = [dict(r) for r in conn.execute("SELECT device_id, tenant, fw_versi_telemetri FROM perangkat ORDER BY device_id ASC").fetchall()]
        q1 = [dict(r) for r in conn.execute(_load_sql("01_penerimaan.sql"), params).fetchall()]
        q2 = [dict(r) for r in conn.execute(_load_sql("02_ketersediaan.sql"), params).fetchall()]
        q3 = [dict(r) for r in conn.execute(_load_sql("03_inferensi.sql"), params).fetchall()]
        q4 = [dict(r) for r in conn.execute(_load_sql("04_latensi.sql"), params).fetchall()]
        q5 = [dict(r) for r in conn.execute(_load_sql("05_ota.sql"), params).fetchall()]
        q6 = [dict(r) for r in conn.execute(_load_sql("06_pembandingan.sql"), params).fetchall()]

        # Ekspor surat mati & penghitung penerimaan ke hasil/
        surat_mati = [
            dict(r)
            for r in conn.execute(
                "SELECT id, topik, device_id_topik, alasan_penolakan, detail, ukuran_byte, ts_terima FROM surat_mati ORDER BY id DESC LIMIT 100"
            ).fetchall()
        ]
    finally:
        conn.close()

    # Tulis hasil/penghitung_penerimaan.csv
    penerimaan_csv = out_hasil / "penghitung_penerimaan.csv"
    with penerimaan_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["device_id", "jam_utc", "diterima", "ditolak", "duplikat"])
        w.writeheader()
        for row in q1:
            w.writerow(row)

    # Tulis hasil/surat_mati_contoh.csv
    sm_csv = out_hasil / "surat_mati_contoh.csv"
    with sm_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["id", "topik", "device_id_topik", "alasan_penolakan", "detail", "ukuran_byte", "ts_terima"],
        )
        w.writeheader()
        for row in surat_mati:
            w.writerow(row)

    bundle = {
        "periode": {"awal": awal_wib, "akhir": akhir_wib},
        "perangkat": perangkat,
        "penerimaan": q1,
        "ketersediaan_episode": q2,
        "inferensi": q3,
        "latensi": q4,
        "ota_baris": q5,
        "pembandingan": q6,
        "jumlah_baris": {
            "penerimaan": len(q1),
            "episode_luring": len(q2),
            "inferensi": len(q3),
            "latensi": len(q4),
            "ota_baris": len(q5),
        },
    }
    (dat_dir / "agregasi.json").write_text(
        json.dumps(bundle, indent=2, sort_keys=True, default=_json_default),
        encoding="utf-8",
    )
    return bundle


def main() -> None:
    parser = argparse.ArgumentParser(description="Agregasi SQL untuk laporan otomatis 5C")
    parser.add_argument("awal", help="Batas awal ISO-8601 UTC (mis. 2026-12-01T00:00:00Z)")
    parser.add_argument("akhir", help="Batas akhir ISO-8601 UTC (mis. 2026-12-31T23:59:59Z)")
    parser.add_argument("--db", default=None)
    parser.add_argument("--hasil-dir", default=None)
    args = parser.parse_args()

    run_aggregation(
        awal=args.awal,
        akhir=args.akhir,
        db_path=Path(args.db) if args.db else None,
        hasil_dir=Path(args.hasil_dir) if args.hasil_dir else None,
    )


if __name__ == "__main__":
    main()
