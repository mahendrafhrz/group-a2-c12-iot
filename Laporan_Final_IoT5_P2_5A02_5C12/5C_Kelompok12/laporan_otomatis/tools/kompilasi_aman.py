"""Tahap 5 rantai laporan: kompilasi pdflatex aman (-no-shell-escape, timeout, tempdir)."""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from platform.basisdata.db import ROOT_DIR
from platform.ingestion.validator import WIB


def find_pdflatex(explicit_bin: Optional[str] = None) -> str:
    if explicit_bin:
        return explicit_bin
    env_bin = os.getenv("PDFLATEX_BIN")
    if env_bin and shutil.which(env_bin):
        return env_bin
    found = shutil.which("pdflatex")
    if found:
        return found
    win_default = Path(r"D:\LaTex\miktex\bin\x64\pdflatex.exe")
    if win_default.exists():
        return str(win_default)
    raise FileNotFoundError("pdflatex tidak ditemukan di PATH atau PDFLATEX_BIN")


def compile_report_safely(
    templat_tex: Path,
    nilai_tex: Path,
    gbr_dir: Path,
    out_pdf_path: Path,
    dok_pdf_path: Optional[Path] = None,
    timeout_s: int = 60,
    pdflatex_bin: Optional[str] = None,
) -> Path:
    """Mengompilasi LaTeX di direktori sementara dengan `-no-shell-escape` dan timeout."""
    latex_cmd = find_pdflatex(pdflatex_bin)
    out_pdf_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="iot5_latex_") as tmpdir:
        tmp = Path(tmpdir)
        shutil.copy2(templat_tex, tmp / "laporan.tex")
        shutil.copy2(nilai_tex, tmp / "nilai.tex")

        ref_bib = templat_tex.parent / "referensi.bib"
        if ref_bib.exists():
            shutil.copy2(ref_bib, tmp / "referensi.bib")

        tmp_gbr = tmp / "gbr"
        tmp_gbr.mkdir(exist_ok=True)
        if gbr_dir.exists():
            for pdf_file in gbr_dir.glob("*.pdf"):
                shutil.copy2(pdf_file, tmp_gbr / pdf_file.name)

        cmd = [
            latex_cmd,
            "-no-shell-escape",
            "-interaction=nonstopmode",
            "-halt-on-error",
            "laporan.tex",
        ]
        # Jalankan 2 kali agar referensi silang & jumlah halaman sinkron
        for _ in range(2):
            res = subprocess.run(
                cmd,
                cwd=str(tmp),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=timeout_s,
            )
            if res.returncode != 0:
                raise RuntimeError(f"Kompilasi pdflatex gagal:\n{res.stdout}\n{res.stderr}")

        compiled_pdf = tmp / "laporan.pdf"
        if not compiled_pdf.exists():
            raise FileNotFoundError("laporan.pdf tidak terbentuk oleh pdflatex")

        pdf_bytes = compiled_pdf.read_bytes()
        out_pdf_path.write_bytes(pdf_bytes)
        sha = hashlib.sha256(pdf_bytes).hexdigest()
        sha_path = Path(str(out_pdf_path) + ".sha256")
        sha_path.write_text(f"{sha}  {out_pdf_path.name}\n", encoding="utf-8")

        if dok_pdf_path is not None:
            dok_pdf_path.parent.mkdir(parents=True, exist_ok=True)
            dok_pdf_path.write_bytes(pdf_bytes)

    return out_pdf_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Kompilasi LaTeX aman tanpa shell-escape")
    parser.add_argument("--templat", default=str(ROOT_DIR / "laporan_otomatis" / "templat" / "laporan.tex"))
    parser.add_argument("--nilai", default=str(ROOT_DIR / "laporan_otomatis" / "templat" / "nilai.tex"))
    parser.add_argument("--gbr-dir", default=str(ROOT_DIR / "hasil" / "gbr"))
    today_tag = datetime.now(WIB).strftime("%Y%m%d")
    parser.add_argument("--out", default=str(ROOT_DIR / "hasil" / f"laporan_{today_tag}.pdf"))
    parser.add_argument("--dok-pdf", default=str(ROOT_DIR / "dok" / "laporan.pdf"))
    parser.add_argument("--timeout", type=int, default=60)
    args = parser.parse_args()

    compile_report_safely(
        templat_tex=Path(args.templat),
        nilai_tex=Path(args.nilai),
        gbr_dir=Path(args.gbr_dir),
        out_pdf_path=Path(args.out),
        dok_pdf_path=Path(args.dok_pdf) if args.dok_pdf else None,
        timeout_s=args.timeout,
    )


if __name__ == "__main__":
    main()
