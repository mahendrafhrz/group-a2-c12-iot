import csv
import hashlib
import json
import os
import pickle
import platform
from datetime import datetime, timezone

import numpy as np
import sklearn
import yaml
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score
from sklearn.preprocessing import StandardScaler

from muat import muat_semua

def main():
    with open("src/konfigurasi.yaml", "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    seed = cfg["seed"]
    out_dir = cfg["model_dir"]
    os.makedirs(out_dir, exist_ok=True)

    data = muat_semua()
    X = np.vstack([data[b][0] for b in range(1, 11)]).astype(np.float32)
    y = np.concatenate([data[b][1] for b in range(1, 11)]).astype(np.int64) - 1  # 0..5
    conc = np.concatenate([data[b][2] for b in range(1, 11)]).astype(np.float32)
    batches = np.concatenate([np.full(len(data[b][1]), b, dtype=np.int64) for b in range(1, 11)])
    train_b = cfg["batch_latih_awal"]
    test_b = cfg["batch_uji_akhir"]

    mask_train = np.isin(batches, train_b)
    mask_test = np.isin(batches, test_b)

    # 1. Manifes uji
    manifes = {
        "schema_version": "1.0",
        "dataset": "D2",
        "dataset_doi": "10.24432/C5MK6M",
        "protokol": "leave-one-batch-out-maju",
        "batch_latih": train_b,
        "batch_uji": test_b,
        "jumlah_baris_latih": int(mask_train.sum()),
        "jumlah_baris_uji": int(mask_test.sum()),
        "seed": seed,
        "dibekukan_pada": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    manifes_path = os.path.join(out_dir, "manifes_uji.json")
    with open(manifes_path, "w", encoding="utf-8") as f:
        json.dump(manifes, f, indent=2)
    with open(manifes_path, "rb") as f:
        m_hash = hashlib.sha256(f.read()).hexdigest()
    with open(manifes_path + ".sha256", "w", encoding="utf-8") as f:
        f.write(f"{m_hash}  manifes_uji.json\n")

    # 2. Penskalaan HANYA pada data latih
    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X[mask_train])
    y_train = y[mask_train]

    # 3. Model baseline: Regresi Logistik
    model = LogisticRegression(max_iter=1000, random_state=seed)
    model.fit(X_train_s, y_train)

    # 4. Evaluasi per batch uji
    skor_rows = []
    all_y_true, all_y_pred = [], []
    for b in test_b:
        mb = batches == b
        X_b_s = scaler.transform(X[mb])
        y_b = y[mb]
        y_pred = model.predict(X_b_s)

        all_y_true.append(y_b)
        all_y_pred.append(y_pred)

        jarak = b - max(train_b)
        skor_rows.append({
            "batch_uji": b,
            "jarak_batch": jarak,
            "n_sampel": int(mb.sum()),
            "macro_f1": round(float(f1_score(y_b, y_pred, average="macro")), 4),
            "balanced_acc": round(float(balanced_accuracy_score(y_b, y_pred)), 4),
            "akurasi": round(float(accuracy_score(y_b, y_pred)), 4),
        })

    # Simpan CSV skor per batch
    with open(os.path.join(out_dir, "skor_per_lipatan.csv"), "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=skor_rows[0].keys())
        writer.writeheader()
        writer.writerows(skor_rows)

    # Simpan matriks kerancuan
    y_true_all = np.concatenate(all_y_true)
    y_pred_all = np.concatenate(all_y_pred)
    cm = confusion_matrix(y_true_all, y_pred_all)
    np.savetxt(os.path.join(out_dir, "matriks_kerancuan.csv"), cm, fmt="%d", delimiter=",")

    # Simpan metrik JSON
    metrik = {
        "model": "LogisticRegression",
        "seed": seed,
        "per_batch": skor_rows,
        "gabungan_B8_B10": {
            "macro_f1": round(float(f1_score(y_true_all, y_pred_all, average="macro")), 4),
            "balanced_acc": round(float(balanced_accuracy_score(y_true_all, y_pred_all)), 4),
            "akurasi": round(float(accuracy_score(y_true_all, y_pred_all)), 4),
        },
    }
    with open(os.path.join(out_dir, "metrik_P2.json"), "w", encoding="utf-8") as f:
        json.dump(metrik, f, indent=2)

    # Simpan model + scaler
    with open(os.path.join(out_dir, "model_P2.pkl"), "wb") as f:
        pickle.dump({"scaler": scaler, "model": model, "seed": seed}, f)

    # Simpan info lingkungan
    with open(os.path.join(out_dir, "lingkungan.txt"), "w", encoding="utf-8") as f:
        f.write(f"Python: {platform.python_version()}\n")
        f.write(f"numpy: {np.__version__}\n")
        f.write(f"scikit-learn: {sklearn.__version__}\n")
        f.write(f"PyYAML: {yaml.__version__}\n")

    print("[OK] Pelatihan selesai! Hasil tersimpan di folder hasil/")
    for r in skor_rows:
        print(f"  Batch {r['batch_uji']} (jarak +{r['jarak_batch']}): Macro-F1={r['macro_f1']}, BalAcc={r['balanced_acc']}, Akurasi={r['akurasi']}")

if __name__ == "__main__":
    main()