import csv

with open("hasil/vektor_acuan.csv", "r", encoding="utf-8") as f:
    rows = list(csv.reader(f))[1:]  # lewati header

out_path = "firmware/src/vektor_uji.rs"
with open(out_path, "w", encoding="utf-8") as f:
    f.write("// Otomatis dibangkitkan dari hasil/vektor_acuan.csv\n")
    f.write("use crate::model::N_FITUR;\n\n")
    f.write(f"pub const N_UJI: usize = {len(rows)};\n")
    f.write("pub const PRED_I8_PY: [usize; N_UJI] = [\n    ")
    f.write(", ".join(r[4] for r in rows))
    f.write("\n];\n\n")
    f.write("pub const VEKTOR_UJI: [[f32; N_FITUR]; N_UJI] = [\n")
    for r in rows:
        feats = ", ".join(r[5:])
        f.write(f"    [{feats}],\n")
    f.write("];\n")

print(f"[OK] Tersimpan -> {out_path} ({len(rows)} vektor)")