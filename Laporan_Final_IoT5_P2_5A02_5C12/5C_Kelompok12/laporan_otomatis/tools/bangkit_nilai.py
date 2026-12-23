"""Tahap 4 rantai laporan: membangkitkan nilai.tex secara aman (anti-injeksi templat)."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Optional

from platform.basisdata.db import ROOT_DIR

# Allowlist karakter teks yang diizinkan masuk sebelum escaping LaTeX
SAFE_TEXT_ALLOWLIST = re.compile(r"[^A-Za-z0-9\s\.\,\-\_\:\;\(\)\[\]\/\%\+\=\<\>\?\&\\]")
SHELL_INJECTION_PATTERNS = [
    re.compile(r"\$\([^)]*\)"),
    re.compile(r"`[^`]*`"),
    re.compile(r"\\write18", re.IGNORECASE),
    re.compile(r"\\input\b", re.IGNORECASE),
    re.compile(r"\\include\b", re.IGNORECASE),
]

LATEX_ESCAPE_MAP = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def sanitize_latex_text(value: Any) -> str:
    """Membersihkan teks dengan allowlist, menetralkan pola shell, lalu escape karakter LaTeX."""
    raw = str(value)
    for pat in SHELL_INJECTION_PATTERNS:
        raw = pat.sub("[DISARING]", raw)
    cleaned = SAFE_TEXT_ALLOWLIST.sub("", raw)
    out = []
    for ch in cleaned:
        out.append(LATEX_ESCAPE_MAP.get(ch, ch))
    return "".join(out)


def fmt_num(value: Any, decimals: int = 2) -> str:
    try:
        num = float(value)
        if num.is_integer() and decimals == 0:
            return str(int(num))
        return f"{num:.{decimals}f}"
    except Exception:
        return "0"


def generate_nilai_tex(
    stat_json_path: Path,
    stat_sha_path: Path,
    out_tex_path: Path,
    waktu_pembangkitan: str = "2026-12-17T00:00:00Z",
) -> Path:
    """Membaca stat.json dan menulis seluruh angka/teks aman ke berkas nilai.tex."""
    stat = json.loads(stat_json_path.read_text(encoding="utf-8"))
    sha_line = stat_sha_path.read_text(encoding="utf-8").strip().split()[0]

    k1 = stat["kelompok_1_penerimaan"]
    k2 = stat["kelompok_2_ketersediaan"]
    k3 = stat["kelompok_3_inferensi"]
    k4 = stat["kelompok_4_latensi"]
    k5 = stat["kelompok_5_ota"]
    k6 = stat["kelompok_6_pembandingan"]
    jb = stat["jumlah_baris_kueri"]

    five = k3["ringkasan_lima_angka_nilai"]
    labels_summary = ", ".join(f"{k}: {v}" for k, v in k3["frekuensi_label"].items()) or "tidak ada"

    macros = {
        "VersiPembangkit": sanitize_latex_text(stat["versi_pembangkit"]),
        "PeriodeAwal": sanitize_latex_text(stat["periode"]["awal"]),
        "PeriodeAkhir": sanitize_latex_text(stat["periode"]["akhir"]),
        "WaktuPembangkitan": sanitize_latex_text(waktu_pembangkitan),
        "StatSha": sanitize_latex_text(sha_line),
        "BarisPenerimaan": fmt_num(jb["penerimaan"], 0),
        "BarisEpisode": fmt_num(jb["episode_luring"], 0),
        "BarisInferensi": fmt_num(jb["inferensi"], 0),
        "BarisLatensi": fmt_num(jb["latensi"], 0),
        "BarisOta": fmt_num(jb["ota_baris"], 0),
        # Kelompok 1
        "TotalDiterima": fmt_num(k1["total_diterima"], 0),
        "TotalDitolak": fmt_num(k1["total_ditolak"], 0),
        "TotalDuplikat": fmt_num(k1["total_duplikat"], 0),
        "TotalMasuk": fmt_num(k1["total_masuk"], 0),
        "LajuPenolakan": fmt_num(k1["laju_penolakan_persen"], 2),
        "LajuDuplikat": fmt_num(k1["laju_duplikat_persen"], 2),
        # Kelompok 2
        "DurasiJendelaDetik": fmt_num(k2["durasi_jendela_detik"], 0),
        "RataDaringPersen": fmt_num(k2["rata_proporsi_daring_persen"], 2),
        "JumlahPerangkat": fmt_num(len(k2["per_perangkat"]), 0),
        # Kelompok 3
        "JumlahSampelInf": fmt_num(k3["jumlah_sampel"], 0),
        "JumlahLuarRentang": fmt_num(k3["jumlah_di_luar_rentang"], 0),
        "SebaranLabelTeks": sanitize_latex_text(labels_summary),
        "InfMin": fmt_num(five["min"], 2),
        "InfQOne": fmt_num(five["q1"], 2),
        "InfMedian": fmt_num(five["median"], 2),
        "InfQThree": fmt_num(five["q3"], 2),
        "InfMax": fmt_num(five["max"], 2),
        # Kelompok 4
        "LatSampel": fmt_num(k4["jumlah_sampel"], 0),
        "LatMedian": fmt_num(k4["median_ms"], 2),
        "LatPFive": fmt_num(k4["p95_ms"], 2),
        "LatMax": fmt_num(k4["max_ms"], 2),
        # Kelompok 5
        "OtaSasaran": fmt_num(k5["jumlah_sasaran"], 0),
        "OtaBerhasil": fmt_num(k5["berhasil"], 0),
        "OtaGagal": fmt_num(k5["gagal"], 0),
        "OtaRollback": fmt_num(k5["rollback"], 0),
        "OtaAktif": fmt_num(k5["aktif"], 0),
        # Kelompok 6
        "UjiMetode": sanitize_latex_text(k6["metode"]),
        "UjiHNol": sanitize_latex_text(k6["hipotesis_nol"]),
        "UjiHSatu": sanitize_latex_text(k6["hipotesis_alternatif"]),
        "UjiDevA": sanitize_latex_text(k6["perangkat_a"]),
        "UjiDevB": sanitize_latex_text(k6["perangkat_b"]),
        "UjiJumlahPembandingan": fmt_num(k6["jumlah_pembandingan"], 0),
        "UjiShapiroA": fmt_num(k6["uji_normalitas_shapiro_p"][0], 4),
        "UjiShapiroB": fmt_num(k6["uji_normalitas_shapiro_p"][1], 4),
        "UjiLeveneP": fmt_num(k6["uji_varians_levene_p"], 4),
        "UjiPValue": fmt_num(k6["p_value"], 5),
        "UjiPHolm": fmt_num(k6["p_value_holm"], 5),
        "UjiCliffsDelta": fmt_num(k6["ukuran_efek_cliffs_delta"], 4),
        "UjiSelisihMedian": fmt_num(k6["selisih_median_ms"], 2),
        "UjiCIBawah": fmt_num(k6["ci_95_bawah_ms"], 2),
        "UjiCIAtas": fmt_num(k6["ci_95_atas_ms"], 2),
    }

    lines = ["% Berkas nilai.tex — dibangkitkan otomatis oleh bangkit_nilai.py (jangan edit manual)"]
    for name, val in macros.items():
        lines.append(f"\\newcommand{{\\{name}}}{{{val}}}")

    out_tex_path.parent.mkdir(parents=True, exist_ok=True)
    out_tex_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_tex_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Bangkitkan nilai.tex secara aman dari stat.json")
    parser.add_argument("--stat", default=str(ROOT_DIR / "hasil" / "stat.json"))
    parser.add_argument("--sha", default=str(ROOT_DIR / "hasil" / "stat.json.sha256"))
    parser.add_argument("--out", default=str(ROOT_DIR / "laporan_otomatis" / "templat" / "nilai.tex"))
    parser.add_argument("--waktu", default="2026-12-17T00:00:00Z")
    args = parser.parse_args()
    generate_nilai_tex(Path(args.stat), Path(args.sha), Path(args.out), waktu_pembangkitan=args.waktu)


if __name__ == "__main__":
    main()
