"""Tahap 2 rantai laporan: menghitung 6 kelompok statistik wajib (Tabel 12.1) secara deterministik."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from scipy import stats

from platform.basisdata.db import ROOT_DIR
from platform.ingestion.validator import parse_iso_utc

GENERATOR_VERSION = "1.0.0"


def _round(v: float, ndigits: int = 4) -> float:
    return round(float(v), ndigits)


def _cliffs_delta(x: np.ndarray, y: np.ndarray) -> float:
    nx, ny = len(x), len(y)
    if nx == 0 or ny == 0:
        return 0.0
    diff = x[:, None] - y[None, :]
    gt = np.sum(diff > 0)
    lt = np.sum(diff < 0)
    return float((gt - lt) / (nx * ny))


def _compute_group1_acceptance(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    per_dev: Dict[str, Dict[str, int]] = defaultdict(lambda: {"diterima": 0, "ditolak": 0, "duplikat": 0})
    per_hour: Dict[str, Dict[str, int]] = defaultdict(lambda: {"diterima": 0, "ditolak": 0, "duplikat": 0})
    tot = {"diterima": 0, "ditolak": 0, "duplikat": 0}

    for r in rows:
        dev = r["device_id"]
        hr = r["jam_utc"]
        for k in ("diterima", "ditolak", "duplikat"):
            val = int(r[k])
            per_dev[dev][k] += val
            per_hour[hr][k] += val
            tot[k] += val

    total_all = tot["diterima"] + tot["ditolak"] + tot["duplikat"]
    rej_rate = (tot["ditolak"] / total_all * 100.0) if total_all > 0 else 0.0
    dup_rate = (tot["duplikat"] / total_all * 100.0) if total_all > 0 else 0.0

    dev_list = []
    for dev in sorted(per_dev.keys()):
        d = per_dev[dev]
        t = d["diterima"] + d["ditolak"] + d["duplikat"]
        dev_list.append(
            {
                "device_id": dev,
                **d,
                "laju_penolakan_persen": _round((d["ditolak"] / t * 100.0) if t > 0 else 0.0, 2),
            }
        )

    hour_list = [{"jam_utc": hr, **per_hour[hr]} for hr in sorted(per_hour.keys())]
    return {
        "total_diterima": tot["diterima"],
        "total_ditolak": tot["ditolak"],
        "total_duplikat": tot["duplikat"],
        "total_masuk": total_all,
        "laju_penolakan_persen": _round(rej_rate, 2),
        "laju_duplikat_persen": _round(dup_rate, 2),
        "per_perangkat": dev_list,
        "per_jam": hour_list,
    }


def _compute_group2_availability(
    devices: List[Dict[str, Any]],
    episodes: List[Dict[str, Any]],
    awal: str,
    akhir: str,
) -> Dict[str, Any]:
    t_start = parse_iso_utc(awal)
    t_end = parse_iso_utc(akhir)
    window_s = max(1.0, (t_end - t_start).total_seconds())

    ep_by_dev: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for ep in episodes:
        ep_by_dev[ep["device_id"]].append(ep)

    all_devs = sorted({d["device_id"] for d in devices} | set(ep_by_dev.keys()))
    per_dev = []
    total_uptime_pct = []

    for dev in all_devs:
        off_s = 0.0
        cnt_shutdown = 0
        cnt_will = 0
        for ep in ep_by_dev.get(dev, []):
            s = max(t_start, parse_iso_utc(ep["mulai_ts"]))
            e = min(t_end, parse_iso_utc(ep["selesai_ts"]))
            dur = max(0.0, (e - s).total_seconds())
            off_s += dur
            if ep["alasan"] == "shutdown":
                cnt_shutdown += 1
            else:
                cnt_will += 1
        off_s = min(off_s, window_s)
        uptime_pct = max(0.0, (window_s - off_s) / window_s * 100.0)
        total_uptime_pct.append(uptime_pct)
        per_dev.append(
            {
                "device_id": dev,
                "proporsi_daring_persen": _round(uptime_pct, 2),
                "jumlah_episode_luring": cnt_shutdown + cnt_will,
                "episode_shutdown": cnt_shutdown,
                "episode_will": cnt_will,
                "total_detik_luring": _round(off_s, 2),
            }
        )

    mean_uptime = float(np.mean(total_uptime_pct)) if total_uptime_pct else 100.0
    return {
        "durasi_jendela_detik": _round(window_s, 2),
        "rata_proporsi_daring_persen": _round(mean_uptime, 2),
        "per_perangkat": per_dev,
    }


def _compute_group3_inference(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    label_counts = Counter(r["label_inferensi"] for r in rows if r.get("label_inferensi"))
    vals = sorted(float(r["nilai_inferensi"]) for r in rows if r.get("nilai_inferensi") is not None)
    out_range_cnt = sum(1 for r in rows if r.get("di_luar_rentang") == 1)

    if vals:
        arr = np.array(vals, dtype=float)
        five_num = {
            "min": _round(np.min(arr), 3),
            "q1": _round(np.percentile(arr, 25), 3),
            "median": _round(np.median(arr), 3),
            "q3": _round(np.percentile(arr, 75), 3),
            "max": _round(np.max(arr), 3),
        }
    else:
        five_num = {"min": 0.0, "q1": 0.0, "median": 0.0, "q3": 0.0, "max": 0.0}

    return {
        "jumlah_sampel": len(rows),
        "jumlah_di_luar_rentang": out_range_cnt,
        "frekuensi_label": {k: int(label_counts[k]) for k in sorted(label_counts.keys())},
        "ringkasan_lima_angka_nilai": five_num,
    }


def _compute_group4_latency(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    lats = sorted(float(r["latensi_ms"]) for r in rows if r.get("latensi_ms") is not None)
    if not lats:
        return {"jumlah_sampel": 0, "median_ms": 0.0, "p95_ms": 0.0, "max_ms": 0.0, "cdf": []}

    arr = np.array(lats, dtype=float)
    n = len(arr)
    # Titik CDF terhitung di tahap statistik (bukan di gnuplot)
    cdf_points = []
    step = max(1, n // 100)
    for idx in range(0, n, step):
        cdf_points.append({"latensi_ms": _round(arr[idx], 3), "cdf": _round((idx + 1) / n, 4)})
    if cdf_points[-1]["latensi_ms"] != _round(arr[-1], 3):
        cdf_points.append({"latensi_ms": _round(arr[-1], 3), "cdf": 1.0})

    return {
        "jumlah_sampel": n,
        "median_ms": _round(np.median(arr), 3),
        "p95_ms": _round(np.percentile(arr, 95), 3),
        "max_ms": _round(np.max(arr), 3),
        "cdf": cdf_points,
    }


def _compute_group5_ota(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    campaigns: Dict[str, str] = {}
    state_durations: Dict[str, List[float]] = defaultdict(list)

    for r in rows:
        campaigns[r["campaign_id"]] = r["status_kampanye"]
        if r.get("state") and r.get("durasi_detik") is not None:
            state_durations[r["state"]].append(float(r["durasi_detik"]))

    counts = Counter(campaigns.values())
    mean_dur = {
        st: _round(float(np.mean(state_durations[st])), 3)
        for st in sorted(state_durations.keys())
    }
    return {
        "jumlah_sasaran": len(campaigns),
        "berhasil": int(counts.get("BERHASIL", 0)),
        "gagal": int(counts.get("GAGAL", 0)),
        "rollback": int(counts.get("ROLLBACK", 0)),
        "aktif": int(counts.get("AKTIF", 0)),
        "lama_rata_per_keadaan_detik": mean_dur,
    }


def _compute_group6_comparison(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_dev: Dict[str, List[float]] = defaultdict(list)
    for r in rows:
        if r.get("latensi_ms") is not None:
            by_dev[r["device_id"]].append(float(r["latensi_ms"]))

    eligible = [d for d in sorted(by_dev.keys()) if len(by_dev[d]) >= 3]
    if len(eligible) < 2:
        return {
            "metode": "Tidak cukup kelompok (minimal 2 perangkat dengan >= 3 sampel)",
            "hipotesis_nol": "H0: Distribusi latensi antarperangkat identik",
            "hipotesis_alternatif": "H1: Terdapat perbedaan distribusi latensi antarperangkat",
            "perangkat_a": eligible[0] if eligible else "-",
            "perangkat_b": "-",
            "jumlah_pembandingan": 0,
            "uji_normalitas_shapiro_p": [1.0, 1.0],
            "uji_varians_levene_p": 1.0,
            "p_value": 1.0,
            "p_value_holm": 1.0,
            "ukuran_efek_cliffs_delta": 0.0,
            "selisih_median_ms": 0.0,
            "ci_95_bawah_ms": 0.0,
            "ci_95_atas_ms": 0.0,
            "per_perangkat_ringkas": [
                {
                    "device_id": d,
                    "n": len(by_dev[d]),
                    "median_ms": _round(np.median(by_dev[d]), 3),
                    "iqr_ms": _round(np.percentile(by_dev[d], 75) - np.percentile(by_dev[d], 25), 3),
                }
                for d in sorted(by_dev.keys())
            ],
        }

    dev_a, dev_b = eligible[0], eligible[1]
    xa = np.array(by_dev[dev_a], dtype=float)
    xb = np.array(by_dev[dev_b], dtype=float)
    k = len(eligible)
    num_comparisons = k * (k - 1) // 2

    # Pemeriksaan asumsi: Shapiro-Wilk & Levene
    p_shap_a = float(stats.shapiro(xa[:500]).pvalue) if np.std(xa) > 0 else 0.0
    p_shap_b = float(stats.shapiro(xb[:500]).pvalue) if np.std(xb) > 0 else 0.0
    p_lev = float(stats.levene(xa, xb).pvalue)

    # Uji utama: Mann-Whitney U (non-parametrik, aman untuk distribusi miring)
    u_res = stats.mannwhitneyu(xa, xb, alternative="two-sided")
    p_val = float(u_res.pvalue)
    p_holm = min(1.0, p_val * num_comparisons)
    delta = _cliffs_delta(xa, xb)
    med_diff = float(np.median(xa) - np.median(xb))

    # Selang kepercayaan 95% deterministik (seed tetap) dengan bootstrap selisih median
    rng = np.random.default_rng(20261217)
    boot_diffs = np.empty(400, dtype=float)
    for i in range(400):
        sa = rng.choice(xa, size=len(xa), replace=True)
        sb = rng.choice(xb, size=len(xb), replace=True)
        boot_diffs[i] = np.median(sa) - np.median(sb)
    ci_lo, ci_hi = np.percentile(boot_diffs, [2.5, 97.5])

    ringkas = [
        {
            "device_id": d,
            "n": len(by_dev[d]),
            "median_ms": _round(np.median(by_dev[d]), 3),
            "iqr_ms": _round(np.percentile(by_dev[d], 75) - np.percentile(by_dev[d], 25), 3),
        }
        for d in sorted(by_dev.keys())
    ]

    return {
        "metode": "Mann-Whitney U (koreksi Holm-Bonferroni)",
        "hipotesis_nol": f"H0: Distribusi latensi {dev_a} sama dengan {dev_b}",
        "hipotesis_alternatif": f"H1: Distribusi latensi {dev_a} berbeda dari {dev_b}",
        "perangkat_a": dev_a,
        "perangkat_b": dev_b,
        "jumlah_pembandingan": num_comparisons,
        "uji_normalitas_shapiro_p": [_round(p_shap_a, 5), _round(p_shap_b, 5)],
        "uji_varians_levene_p": _round(p_lev, 5),
        "p_value": _round(p_val, 6),
        "p_value_holm": _round(p_holm, 6),
        "ukuran_efek_cliffs_delta": _round(delta, 4),
        "selisih_median_ms": _round(med_diff, 3),
        "ci_95_bawah_ms": _round(ci_lo, 3),
        "ci_95_atas_ms": _round(ci_hi, 3),
        "per_perangkat_ringkas": ringkas,
    }


def _write_dat_files(stat: Dict[str, Any], dat_dirs: List[Path]) -> None:
    """Menulis berkas .dat deterministik untuk gnuplot di hasil/dat dan dok/dat."""
    for ddir in dat_dirs:
        ddir.mkdir(parents=True, exist_ok=True)

        # 01: Kesehatan penerimaan per perangkat
        lines1 = ["# device_id diterima ditolak duplikat"]
        for row in stat["kelompok_1_penerimaan"]["per_perangkat"] or [{"device_id": "none", "diterima": 0, "ditolak": 0, "duplikat": 0}]:
            lines1.append(f"{row['device_id']} {row['diterima']} {row['ditolak']} {row['duplikat']}")
        (ddir / "01_kesehatan_penerimaan.dat").write_text("\n".join(lines1) + "\n", encoding="utf-8")

        # 02: Ketersediaan per perangkat
        lines2 = ["# device_id proporsi_daring_persen episode_luring"]
        for row in stat["kelompok_2_ketersediaan"]["per_perangkat"] or [{"device_id": "none", "proporsi_daring_persen": 100.0, "jumlah_episode_luring": 0}]:
            lines2.append(f"{row['device_id']} {row['proporsi_daring_persen']} {row['jumlah_episode_luring']}")
        (ddir / "02_ketersediaan_perangkat.dat").write_text("\n".join(lines2) + "\n", encoding="utf-8")

        # 03: Sebaran label inferensi
        lines3 = ["# label jumlah"]
        freq = stat["kelompok_3_inferensi"]["frekuensi_label"] or {"kosong": 0}
        for lbl in sorted(freq.keys()):
            lines3.append(f"{lbl} {freq[lbl]}")
        (ddir / "03_sebaran_inferensi.dat").write_text("\n".join(lines3) + "\n", encoding="utf-8")

        # 04: CDF latensi (hasil hitungan Python)
        lines4 = ["# latensi_ms cdf"]
        for pt in stat["kelompok_4_latensi"]["cdf"] or [{"latensi_ms": 0.0, "cdf": 1.0}]:
            lines4.append(f"{pt['latensi_ms']} {pt['cdf']}")
        (ddir / "04_cdf_latensi.dat").write_text("\n".join(lines4) + "\n", encoding="utf-8")

        # 05: Rata-rata durasi per keadaan OTA
        lines5 = ["# state rata_durasi_detik"]
        durs = stat["kelompok_5_ota"]["lama_rata_per_keadaan_detik"] or {"IDLE": 0.0}
        for st in sorted(durs.keys()):
            lines5.append(f"{st} {durs[st]}")
        (ddir / "05_durasi_ota.dat").write_text("\n".join(lines5) + "\n", encoding="utf-8")

        # 06: Pembandingan antarperangkat (median + IQR)
        lines6 = ["# device_id median_ms iqr_ms"]
        comp = stat["kelompok_6_pembandingan"]["per_perangkat_ringkas"] or [{"device_id": "none", "median_ms": 0.0, "iqr_ms": 0.0}]
        for row in comp:
            lines6.append(f"{row['device_id']} {row['median_ms']} {row['iqr_ms']}")
        (ddir / "06_perbandingan_perangkat.dat").write_text("\n".join(lines6) + "\n", encoding="utf-8")


def compute_statistics(
    hasil_dir: Optional[Path] = None,
    dok_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Menghitung seluruh 6 kelompok statistik secara deterministik & menyimpan stat.json + .sha256."""
    out_hasil = hasil_dir or (ROOT_DIR / "hasil")
    out_dok = dok_dir or (ROOT_DIR / "dok")
    bundle = json.loads((out_hasil / "dat" / "agregasi.json").read_text(encoding="utf-8"))

    awal = bundle["periode"]["awal"]
    akhir = bundle["periode"]["akhir"]

    stat = {
        "versi_pembangkit": GENERATOR_VERSION,
        "periode": {"awal": awal, "akhir": akhir},
        "jumlah_baris_kueri": bundle["jumlah_baris"],
        "kelompok_1_penerimaan": _compute_group1_acceptance(bundle["penerimaan"]),
        "kelompok_2_ketersediaan": _compute_group2_availability(bundle["perangkat"], bundle["ketersediaan_episode"], awal, akhir),
        "kelompok_3_inferensi": _compute_group3_inference(bundle["inferensi"]),
        "kelompok_4_latensi": _compute_group4_latency(bundle["latensi"]),
        "kelompok_5_ota": _compute_group5_ota(bundle["ota_baris"]),
        "kelompok_6_pembandingan": _compute_group6_comparison(bundle["pembandingan"]),
    }

    stat_bytes = (json.dumps(stat, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    stat_path = out_hasil / "stat.json"
    stat_path.write_bytes(stat_bytes)
    sha = hashlib.sha256(stat_bytes).hexdigest()
    (out_hasil / "stat.json.sha256").write_text(f"{sha}  stat.json\n", encoding="utf-8")

    _write_dat_files(stat, [out_hasil / "dat", out_dok / "dat"])
    return stat


def main() -> None:
    parser = argparse.ArgumentParser(description="Hitung 6 kelompok statistik wajib Kelas 5C")
    parser.add_argument("--hasil-dir", default=None)
    parser.add_argument("--dok-dir", default=None)
    args = parser.parse_args()
    compute_statistics(
        hasil_dir=Path(args.hasil_dir) if args.hasil_dir else None,
        dok_dir=Path(args.dok_dir) if args.dok_dir else None,
    )


if __name__ == "__main__":
    main()
