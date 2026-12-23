"""Analisis laporan akhir 5C Kelompok 12, periode 21 Desember 2026 (WIB).

Masukan (tidak diubah):
  hasil/stat.json                          keluaran resmi rantai M7 (dashboard, periode 21 Des)
  dok/data_supabase/*.csv                  ekspor tabel Supabase (telemetri, episode_luring,
                                           ota_kampanye, ota_riwayat_state)
Keluaran:
  dok/dat/*.dat                            data setiap grafik gnuplot
  dok/nilai_akhir.tex                      seluruh angka laporan (\newcommand)
  dok/dat/ringkasan_akhir.json             angka yang sama dalam JSON

Jalankan dari akar arsip:  python dok/alat/analisis_akhir.py
"""
import hashlib, json, re
from pathlib import Path
import numpy as np
import pandas as pd

A = Path(__file__).resolve().parents[2]
D, DAT = A / "dok" / "data_supabase", A / "dok" / "dat"
DAT.mkdir(exist_ok=True)
WIB = "Asia/Jakarta"
AWAL = pd.Timestamp("2026-12-21 00:00:00", tz=WIB)
AKHIR = pd.Timestamp("2026-12-21 23:59:00", tz=WIB)
PERANGKAT = "g02-b01"
GAP_DARING_S = 60          # jeda antarpesan > 60 s (= periode heartbeat) dianggap luring
N = {}                      # nama makro -> nilai


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def t(s):
    return pd.to_datetime(s, format="ISO8601", utc=True).dt.tz_convert(WIB)


def tulis(nama, kepala, baris):
    with open(DAT / nama, "w") as f:
        f.write("# " + kepala + "\n")
        for b in baris:
            f.write(" ".join(str(x) for x in b) + "\n")


def jam(x):
    return (x - AWAL).total_seconds() / 3600.0


# ---------------------------------------------------------------- stat.json resmi
stat = json.loads((A / "hasil" / "stat.json").read_text())
N["StatSha"] = sha(A / "hasil" / "stat.json")
k1, k3, k4, k5 = (stat[k] for k in ("kelompok_1_penerimaan", "kelompok_3_inferensi",
                                     "kelompok_4_latensi", "kelompok_5_ota"))
N |= dict(TotalMasuk=k1["total_masuk"], TotalDiterima=k1["total_diterima"],
          TotalDitolak=k1["total_ditolak"], TotalDuplikat=k1["total_duplikat"],
          LajuDuplikat=f'{k1["laju_duplikat_persen"]:.2f}', LajuPenolakan=f'{k1["laju_penolakan_persen"]:.2f}',
          JumlahInferensi=k3["jumlah_sampel"], LuarRentang=k3["jumlah_di_luar_rentang"],
          InfMedianUs=f'{k4["median_ms"]*1000:.0f}', InfPSembilanLimaUs=f'{k4["p95_ms"]*1000:.0f}',
          InfMaksUs=f'{k4["max_ms"]*1000:.0f}',
          RataDaringPipeline=f'{stat["kelompok_2_ketersediaan"]["rata_proporsi_daring_persen"]:.2f}',
          OtaKampanye=k5["jumlah_sasaran"], OtaBerhasil=k5["berhasil"], OtaGagal=k5["gagal"],
          OtaRollback=k5["rollback"], OtaAktif=k5["aktif"])
for p in stat["kelompok_2_ketersediaan"]["per_perangkat"]:
    if p["device_id"] == PERANGKAT:
        N["DaringPipeline"] = f'{p["proporsi_daring_persen"]:.2f}'
        N["EpisodePipeline"] = p["jumlah_episode_luring"]
tulis("01_penerimaan_per_jam.dat", "jam_wib diterima duplikat ditolak (sumber: hasil/stat.json kelompok_1_penerimaan.per_jam)",
      [(r["jam_utc"][11:13], r["diterima"], r["duplikat"], r["ditolak"]) for r in k1["per_jam"]])
lab = k3["frekuensi_label"]
urut = ["Etanol", "Etilena", "Amonia", "Asetaldehida", "Aseton", "Toluena"]
tulis("03_sebaran_label.dat", "kelas label jumlah (sumber: hasil/stat.json kelompok_3_inferensi)",
      [(i + 1, n, lab.get(n, 0)) for i, n in enumerate(urut)])
for i, n in enumerate(urut):
    N[f"Label{'ABCDEF'[i]}"] = lab.get(n, 0)
tulis("05_cdf_waktu_inferensi.dat", "waktu_inferensi_us cdf (sumber: hasil/stat.json kelompok_4_latensi.cdf)",
      [(round(r["latensi_ms"] * 1000), r["cdf"]) for r in k4["cdf"]])
tulis("07_durasi_ota.dat", "keadaan rata_durasi_s (sumber: hasil/stat.json kelompok_5_ota)",
      [(k, v) for k, v in k5["lama_rata_per_keadaan_detik"].items()])

# ---------------------------------------------------------------- telemetri (Supabase)
tel = pd.read_csv(D / "telemetri_rows.csv")
N["TelemetriTotalBaris"] = len(tel)
g = tel[(tel.device_id == PERANGKAT) & (tel.synthetic == 0)].copy()
g["terima"], g["perangkat"] = t(g.ts_terima), t(g.ts_perangkat)
g = g[(g.terima >= AWAL) & (g.terima <= AKHIR)].sort_values("terima")
N["BarisPerangkat"] = len(g)
N |= {f"Baris{k}": int((g.subtopik == f"telemetry/{v}").sum())
      for k, v in (("Inference", "inference"), ("Raw", "raw"), ("Health", "health"))}
N["SinkronPersen"] = f'{100 * g.ts_sync.astype(int).mean():.1f}'
N["TsBulatPersen"] = f'{100 * (g.perangkat.dt.microsecond == 0).mean():.1f}'
N["SesiAwal"], N["SesiAkhir"] = g.terima.min().strftime("%H:%M:%S"), g.terima.max().strftime("%H:%M:%S")

# Kelompok 4 (ulang): latensi ujung ke ujung = ts_terima - ts_perangkat.
# ts_perangkat dibulatkan ke bawah ke detik penuh oleh firmware, sehingga nilai terukur adalah
# batas atas; latensi sebenarnya berada di [terukur - 1000 ms, terukur].
lat = ((g.terima - g.perangkat).dt.total_seconds() * 1000).to_numpy()
inf = g.subtopik.eq("telemetry/inference").to_numpy()
li = np.sort(lat[inf])
q = lambda a, p: float(np.percentile(a, p))
N |= dict(LatN=len(li), LatMedian=f"{q(li,50):.0f}", LatPSembilanLima=f"{q(li,95):.0f}",
          LatMaks=f"{li.max():.0f}", LatMin=f"{li.min():.0f}", LatQSatu=f"{q(li,25):.0f}",
          LatQTiga=f"{q(li,75):.0f}", LatMedianBawah=f"{max(q(li,50)-1000,0):.0f}",
          LatNegatif=int((li < 0).sum()), LatLebihLimaDetik=int((li > 5000).sum()))
idx = np.unique(np.linspace(0, len(li) - 1, 400).round().astype(int))
tulis("04_cdf_latensi_e2e.dat", "latensi_ms_terukur cdf (ts_terima - ts_perangkat, telemetry/inference, g02-b01)",
      [(f"{li[i]:.1f}", f"{(i + 1) / len(li):.4f}") for i in idx])
# per versi firmware (deskriptif)
per = []
for fw, s in g[inf].assign(l=lat[inf]).groupby("fw_version"):
    per.append((fw, len(s), f"{s.l.median():.0f}", f"{s.l.quantile(.25):.0f}", f"{s.l.quantile(.75):.0f}",
                s.terima.min().strftime("%H:%M"), s.terima.max().strftime("%H:%M")))
tulis("08_latensi_per_versi.dat", "fw_version n median_ms q1_ms q3_ms mulai_wib akhir_wib", per)
N["TabelPerVersi"] = " ".join(f"\\texttt{{{a}}} & {b} & {c} & {d}--{e} & {f}--{h} \\\\" for a, b, c, d, e, f, h in per)
N["JumlahVersi"] = len(per)

# Kelompok 2 (ulang): ketersediaan dari jeda antarpesan.
tt = list(g.terima)
jeda = np.array([(tt[i+1]-tt[i]).total_seconds() for i in range(len(tt)-1)])
mulai, interval, daring = tt[0], [], 0.0
for i, j in enumerate(jeda):
    if j > GAP_DARING_S:
        interval.append((mulai, tt[i])); mulai = tt[i + 1]
interval.append((mulai, tt[-1]))
daring = sum((b - a).total_seconds() for a, b in interval)
jendela = (AKHIR - AWAL).total_seconds()
rentang = (g.terima.max() - g.terima.min()).total_seconds()
N |= dict(DaringDetik=f"{daring:.0f}", DaringJam=f"{daring/3600:.2f}", JendelaDetik=f"{jendela:.0f}",
          DaringPersenJendela=f"{100*daring/jendela:.2f}", RentangSesiDetik=f"{rentang:.0f}",
          DaringPersenRentang=f"{100*daring/rentang:.2f}", JumlahIntervalDaring=len(interval),
          GapDaring=GAP_DARING_S, JedaTerpanjangMenit=f"{jeda.max()/60:.0f}")
tulis("02_interval_daring.dat", "jam_mulai_wib jam_akhir_wib (interval daring g02-b01, jeda <= 60 s)",
      [(f"{jam(pd.Timestamp(a).tz_convert(WIB)):.4f}",
        f"{jam(pd.Timestamp(b).tz_convert(WIB)):.4f}") for a, b in interval])

# Boot dan penghitung msg_id: {device}-b{boot}-{counter}
p = g.msg_id.str.extract(r"-b(\d+)-(\d+)$").astype(float)
g["boot"], g["cnt"] = p[0], p[1]
b = g.groupby("boot").agg(n=("cnt", "size"), mn=("cnt", "min"), mx=("cnt", "max"),
                          t0=("terima", "min"), t1=("terima", "max"), fw=("fw_version", "first"))
b["harap"] = b.mx - b.mn + 1
b["dur"] = (b.t1 - b.t0).dt.total_seconds()
N["JumlahBoot"] = len(b)
pjg = b.sort_values("dur").iloc[-1]
N |= dict(BootPanjangId=int(pjg.name), BootPanjangMenit=f"{pjg.dur/60:.1f}", BootPanjangTersimpan=int(pjg.n),
          BootPanjangRentang=int(pjg.harap), BootPanjangSelisih=int(pjg.harap - pjg.n),
          BootPanjangHeartbeat=int(pjg.dur // 60), BootPanjangMulai=pjg.t0.strftime("%H:%M:%S"),
          BootPanjangAkhir=pjg.t1.strftime("%H:%M:%S"))
N["BootDurasiMedianDetik"] = f"{b.dur.median():.0f}"
N["BootSingkat"] = int((b.dur < 60).sum())
# Uji ketahanan I6: jeda antarsesi boot (gangguan sampai tersambung kembali)
bs = b.sort_values("t0")
jb = (bs.t0 - bs.t1.shift()).dt.total_seconds().dropna()
N |= dict(PulihN=len(jb), PulihMedianDetik=f"{jb.median():.0f}", PulihSatuMenit=int((jb <= 60).sum()),
          PulihSepuluhMenit=int((jb > 600).sum()))
tulis("09_boot.dat", "boot_id jam_mulai_wib durasi_menit tersimpan rentang_penghitung fw",
      [(int(i), f"{jam(r.t0):.4f}", f"{r.dur/60:.2f}", int(r.n), int(r.harap), r.fw) for i, r in b.iterrows()])

# ---------------------------------------------------------------- OTA
kam = pd.read_csv(D / "ota_kampanye_rows.csv")
riw = pd.read_csv(D / "ota_riwayat_state_rows.csv")
riw["masuk"], riw["keluar"] = t(riw.ts_masuk), t(riw.ts_keluar)
N["OtaKampanyeCsv"] = len(kam)
for s, nm in (("BERHASIL", "Berhasil"), ("GAGAL", "Gagal"), ("AKTIF", "Aktif")):
    N[f"OtaCsv{nm}"] = int((kam.status_kampanye == s).sum())
N["OtaTolakDowngrade"] = int(kam.alasan_gagal.fillna("").str.contains("downgrade").sum())
N["OtaTimeout"] = int(kam.alasan_gagal.fillna("").str.contains("timeout").sum())
N["OtaSalahTarget"] = int((kam.target_device_id != PERANGKAT).sum())
akhir = riw.sort_values("id").groupby("campaign_id").state.last()
N["OtaMacetOffered"] = int((akhir == "OFFERED").sum())
N["OtaMacetDownloading"] = int((akhir == "DOWNLOADING").sum())
N["OtaMacetRebooting"] = int((akhir == "REBOOTING").sum())
N["OtaRiwayatBaris"] = len(riw)
reg = pd.read_csv(A / "hasil" / "registri_firmware.csv")
N["RegistriVersi"] = len(reg)
kode = {"OFFERED": 1, "DOWNLOADING": 2, "VERIFYING": 3, "READY_TO_BOOT": 3, "REBOOTING": 4,
        "SELF_TEST": 4, "CONFIRMED": 5, "FAILED": 6}
kam_urut = kam.sort_values("ts_dibuat")
urutan = kam_urut.campaign_id.tolist()
dibuat = list(t(kam_urut.ts_dibuat)) + [g.terima.max()]
baris = []
for y, c in enumerate(urutan):
    r = riw[riw.campaign_id == c].sort_values("id")
    for _, s in r.iterrows():
        a = jam(s.masuk)
        k = kode[s.state]
        if s.state in ("CONFIRMED", "FAILED"):
            z = a                          # keadaan akhir digambar sebagai penanda
        elif pd.notna(s.keluar):
            z = jam(s.keluar)
        else:                              # tidak pernah keluar: macet sampai kampanye berikutnya dibuat
            z, k = jam(dibuat[y + 1]), 7
        baris.append((f"{a:.4f}", f"{max(z, a + 0.03):.4f}", y, k))
tulis("06_linimasa_ota.dat", "jam_mulai jam_akhir indeks_kampanye kode(1 OFFERED,2 DOWNLOADING,3 VERIFYING/READY,4 REBOOTING/SELF_TEST,5 CONFIRMED,6 FAILED,7 macet tanpa keadaan berikutnya)", baris)
with open(DAT / "06_label_kampanye.dat", "w") as f:
    f.write("# indeks campaign_id fw status\n")
    fwmap = dict(zip(reg.id, reg.fw_version))
    for y, c in enumerate(urutan):
        r = kam[kam.campaign_id == c].iloc[0]
        f.write(f"{y} {c} {fwmap.get(r.firmware_id,'?')} {r.status_kampanye}\n")

# ---------------------------------------------------------------- episode_luring
ep = pd.read_csv(D / "episode_luring_rows.csv")
e = ep[(ep.device_id == PERANGKAT) & (ep.synthetic == 0)].copy()
e["m"], e["s"] = t(e.mulai_ts), t(e.selesai_ts)
e = e[(e.m >= AWAL) & (e.m <= AKHIR)]
N["EpisodeCsv"] = len(e)
N["EpisodeWill"] = int((e.alasan == "will").sum())
N["EpisodeShutdown"] = int((e.alasan == "shutdown").sum())
e2 = e.sort_values("m")
N["EpisodeTumpang"] = int((e2.m.shift(-1) < e2.s).sum())

# ---------------------------------------------------------------- keluaran
for f in sorted(D.glob("*.csv")):
    N[f"Sha{re.sub('[^A-Za-z]', '', f.stem.title())}"] = sha(f)
(DAT / "ringkasan_akhir.json").write_text(json.dumps(N, indent=1, ensure_ascii=False, default=str) + "\n")
with open(A / "dok" / "nilai_akhir.tex", "w") as f:
    f.write("% DIBANGKITKAN OLEH dok/alat/analisis_akhir.py -- JANGAN DIEDIT MANUAL\n")
    for k, v in N.items():
        f.write(f"\\newcommand{{\\{k}}}{{{v}}}\n")
print(json.dumps({k: v for k, v in N.items() if not k.startswith(("Sha", "Tabel"))}, indent=0, default=str))
