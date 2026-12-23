"""Orkestrator satu perintah untuk seluruh rantai laporan otomatis (M7)."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Union

from laporan_otomatis.tools.agregasi import run_aggregation
from laporan_otomatis.tools.bangkit_nilai import generate_nilai_tex
from laporan_otomatis.tools.kompilasi_aman import compile_report_safely
from laporan_otomatis.tools.statistik import compute_statistics
from platform.basisdata.db import ROOT_DIR
from platform.ingestion.validator import WIB
from platform.ota_server.registri import export_registry_csv


def find_gnuplot(explicit_bin: Optional[str] = None) -> str:
    if explicit_bin:
        return explicit_bin
    env_bin = os.getenv("GNUPLOT_BIN")
    if env_bin and shutil.which(env_bin):
        return env_bin
    found = shutil.which("gnuplot")
    if found:
        return found
    win_default = Path(r"D:\gnuplot\bin\gnuplot.exe")
    if win_default.exists():
        return str(win_default)
    raise FileNotFoundError("gnuplot tidak ditemukan di PATH atau GNUPLOT_BIN")


def run_full_report_chain(
    awal: str,
    akhir: str,
    db_path: Optional[Union[Path, str]] = None,
    hasil_dir: Optional[Path] = None,
    dok_dir: Optional[Path] = None,
    waktu_pembangkitan: Optional[str] = None,
    skip_pdf: bool = False,
) -> dict:
    """Menjalankan: agregasi -> statistik -> gnuplot -> bangkit_nilai -> pdflatex aman."""
    out_hasil = hasil_dir or (ROOT_DIR / "hasil")
    out_dok = dok_dir or (ROOT_DIR / "dok")
    (out_hasil / "gbr").mkdir(parents=True, exist_ok=True)
    (out_dok / "gnuplot").mkdir(parents=True, exist_ok=True)

    # 1. Kueri & agregasi SQL (synthetic = 0)
    run_aggregation(awal=awal, akhir=akhir, db_path=db_path, hasil_dir=out_hasil)
    export_registry_csv(out_hasil / "registri_firmware.csv", db_path=db_path)

    # 2. 6 kelompok statistik deterministik + .dat + stat.json + .sha256
    stat = compute_statistics(hasil_dir=out_hasil, dok_dir=out_dok)

    # 3. Bangkitkan grafik PDF melalui gnuplot
    gnuplot_bin = find_gnuplot()
    gp_dir = ROOT_DIR / "laporan_otomatis" / "gnuplot"
    custom_hasil = out_hasil.resolve() != (ROOT_DIR / "hasil").resolve()
    for gp_file in sorted(gp_dir.glob("*.gp")):
        shutil.copy2(gp_file, out_dok / "gnuplot" / gp_file.name)
        if custom_hasil:
            gp_text = gp_file.read_text(encoding="utf-8").replace(
                '"hasil/', f'"{out_hasil.resolve().as_posix()}/'
            )
            res = subprocess.run(
                [gnuplot_bin],
                input=gp_text,
                cwd=str(ROOT_DIR),
                capture_output=True,
                text=True,
                timeout=30,
            )
        else:
            res = subprocess.run(
                [gnuplot_bin, str(gp_file)],
                cwd=str(ROOT_DIR),
                capture_output=True,
                text=True,
                timeout=30,
            )
        if res.returncode != 0:
            raise RuntimeError(f"Gnuplot gagal pada {gp_file.name}:\n{res.stderr}")

    # 4. Bangkitkan nilai.tex secara aman (anti-injeksi)
    templat_dir = ROOT_DIR / "laporan_otomatis" / "templat"
    nilai_tex = (out_hasil / "nilai.tex") if custom_hasil else (templat_dir / "nilai.tex")
    gen_time = waktu_pembangkitan or datetime.now(WIB).strftime("%Y-%m-%dT%H:%M:%S+07:00")
    generate_nilai_tex(
        stat_json_path=out_hasil / "stat.json",
        stat_sha_path=out_hasil / "stat.json.sha256",
        out_tex_path=nilai_tex,
        waktu_pembangkitan=gen_time,
    )

    # Sinkronkan dok/laporan.tex agar arsip penyerahan lengkap
    shutil.copy2(templat_dir / "laporan.tex", out_dok / "laporan.tex")

    pdf_path = None
    if not skip_pdf:
        date_tag = datetime.now(WIB).strftime("%Y%m%d")
        pdf_path = compile_report_safely(
            templat_tex=templat_dir / "laporan.tex",
            nilai_tex=nilai_tex,
            gbr_dir=out_hasil / "gbr",
            out_pdf_path=out_hasil / f"laporan_{date_tag}.pdf",
            dok_pdf_path=out_dok / "laporan.pdf",
        )

    return {
        "stat": stat,
        "pdf_path": str(pdf_path) if pdf_path else None,
        "stat_sha256": (out_hasil / "stat.json.sha256").read_text(encoding="utf-8").strip().split()[0],
        "pdf_sha256": (Path(str(pdf_path) + ".sha256").read_text(encoding="utf-8").strip().split()[0]) if pdf_path else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Rantai laporan PDF otomatis satu perintah (M7)")
    parser.add_argument("awal", help="Waktu awal ISO-8601 UTC")
    parser.add_argument("akhir", help="Waktu akhir ISO-8601 UTC")
    parser.add_argument("--db", default=None)
    parser.add_argument("--skip-pdf", action="store_true")
    args = parser.parse_args()

    run_full_report_chain(
        awal=args.awal,
        akhir=args.akhir,
        db_path=Path(args.db) if args.db else None,
        skip_pdf=args.skip_pdf,
    )


if __name__ == "__main__":
    main()
