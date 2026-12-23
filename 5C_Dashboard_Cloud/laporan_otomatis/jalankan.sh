#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 2 ]; then
  echo "Penggunaan: $0 <awal_iso_wib> <akhir_iso_wib>"
  echo "Contoh:     $0 2026-12-18T00:00:00+07:00 2026-12-18T23:59:59+07:00"
  exit 1
fi

AWAL="$1"
AKHIR="$2"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT_DIR}"

if [ -x ".venv/bin/python" ]; then
  PY=".venv/bin/python"
elif [ -x ".venv/Scripts/python.exe" ]; then
  PY=".venv/Scripts/python.exe"
else
  PY="python"
fi

echo "[1/5] Menjalankan kueri agregasi SQL..."
"${PY}" -m laporan_otomatis.tools.agregasi "${AWAL}" "${AKHIR}"

echo "[2/5] Menghitung 6 kelompok statistik..."
"${PY}" -m laporan_otomatis.tools.statistik

echo "[3/5] Membangkitkan grafik PDF dengan gnuplot..."
mkdir -p hasil/gbr dok/gnuplot
for gp in laporan_otomatis/gnuplot/*.gp; do
  cp "${gp}" "dok/gnuplot/$(basename "${gp}")"
  gnuplot "${gp}"
done

echo "[4/5] Membangkitkan nilai.tex (anti-injeksi)..."
WAKTU_NOW="$(TZ=Asia/Jakarta date +%Y-%m-%dT%H:%M:%S+07:00)"
"${PY}" -m laporan_otomatis.tools.bangkit_nilai --waktu "${WAKTU_NOW}"

echo "[5/5] Mengompilasi PDF aman (-no-shell-escape)..."
cp laporan_otomatis/templat/laporan.tex dok/laporan.tex
"${PY}" -m laporan_otomatis.tools.kompilasi_aman

echo "Selesai! Hasil tersimpan di hasil/ dan dok/laporan.pdf."
