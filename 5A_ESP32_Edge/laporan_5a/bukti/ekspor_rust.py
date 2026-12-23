import csv
import os
import pickle
import numpy as np
from muat import muat_semua

def main():
    os.makedirs("firmware/src", exist_ok=True)
    os.makedirs("hasil", exist_ok=True)

    with open("hasil/model_P2.pkl", "rb") as f:
        bundle = pickle.load(f)

    scaler = bundle["scaler"]
    model = bundle["model"]

    # Bobot & bias ASLI (setelah StandardScaler, skalanya jauh lebih seragam)
    W = model.coef_.astype(np.float64)        # (6, 128)
    b = model.intercept_.astype(np.float64)   # (6,)
    mean = scaler.mean_.astype(np.float64)
    scale = scaler.scale_.astype(np.float64)

    # Kuantisasi simetris i8 pada W asli
    w_max = np.max(np.abs(W))
    w_scale = float(w_max / 127.0) if w_max > 0 else 1.0
    W_i8 = np.clip(np.round(W / w_scale), -127, 127).astype(np.int8)

    rs_path = "firmware/src/model.rs"
    with open(rs_path, "w", encoding="utf-8") as f:
        f.write("// Otomatis dibangkitkan oleh src/ekspor_rust.py — JANGAN EDIT MANUAL\n")
        f.write("pub const N_FITUR: usize = 128;\n")
        f.write("pub const N_KELAS: usize = 6;\n")
        f.write(f"pub const W_SCALE: f32 = {w_scale:.10e};\n\n")

        f.write("pub const MEAN: [f32; N_FITUR] = [\n    ")
        f.write(", ".join(f"{v:.6e}" for v in mean))
        f.write("\n];\n\n")

        f.write("pub const SCALE: [f32; N_FITUR] = [\n    ")
        f.write(", ".join(f"{v:.6e}" for v in scale))
        f.write("\n];\n\n")

        f.write("pub const WEIGHTS_I8: [[i8; N_FITUR]; N_KELAS] = [\n")
        for row in W_i8:
            f.write("    [" + ", ".join(str(int(v)) for v in row) + "],\n")
        f.write("];\n\n")

        f.write("pub const BIAS: [f32; N_KELAS] = [\n    ")
        f.write(", ".join(f"{v:.6e}" for v in b))
        f.write("\n];\n\n")

        f.write("""/// Inferensi kelas (0..5) dari 128 fitur mentah:
/// 1. Standardisasi dengan MEAN & SCALE
/// 2. Perkalian dot dengan bobot i8 (dekuantisasi W_SCALE) + BIAS
pub fn prediksi(x: &[f32; N_FITUR]) -> usize {
    let mut xs = [0.0f32; N_FITUR];
    for i in 0..N_FITUR {
        xs[i] = (x[i] - MEAN[i]) / SCALE[i];
    }

    let mut best_k = 0;
    let mut best_s = f32::NEG_INFINITY;
    for k in 0..N_KELAS {
        let mut s = BIAS[k];
        for i in 0..N_FITUR {
            s += xs[i] * (WEIGHTS_I8[k][i] as f32) * W_SCALE;
        }
        if s > best_s {
            best_s = s;
            best_k = k;
        }
    }
    best_k
}
""")

    # Bangkitkan 100 vektor uji acuan dari Batch 8-10
    data = muat_semua()
    X_uji = np.vstack([data[b][0] for b in (8, 9, 10)]).astype(np.float32)
    y_uji = np.concatenate([data[b][1] for b in (8, 9, 10)]).astype(np.int64) - 1
    b_uji = np.concatenate([np.full(len(data[b][1]), b, dtype=np.int64) for b in (8, 9, 10)])

    rng = np.random.default_rng(20262027)
    idx = rng.choice(len(y_uji), size=100, replace=False)

    X_sel = X_uji[idx]
    y_sel = y_uji[idx]
    b_sel = b_uji[idx]

    X_sel_s = scaler.transform(X_sel).astype(np.float32)
    pred_f32 = model.predict(X_sel_s)
    logits_i8 = X_sel_s @ (W_i8.astype(np.float32).T * w_scale) + b.astype(np.float32)
    pred_i8 = np.argmax(logits_i8, axis=1)

    cocok = int(np.sum(pred_f32 == pred_i8))
    print(f"[OK] Ekspor selesai -> {rs_path}")
    print(f"[OK] Kecocokan pred_f32 vs pred_i8 pada 100 vektor acuan: {cocok}/100")

    csv_path = "hasil/vektor_acuan.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        header = ["id", "batch", "label_asli", "pred_f32", "pred_i8"] + [f"f{i+1}" for i in range(128)]
        w.writerow(header)
        for n in range(100):
            w.writerow([n, int(b_sel[n]), int(y_sel[n]), int(pred_f32[n]), int(pred_i8[n])] + [f"{v:.6f}" for v in X_sel[n]])

    print(f"[OK] 100 vektor acuan tersimpan -> {csv_path}")

if __name__ == "__main__":
    main()