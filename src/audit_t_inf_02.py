import re, numpy as np
from pathlib import Path
from collections import Counter

txt = Path("firmware/src/vektor_uji.rs").read_text(encoding="utf-8")

# Ekstrak PRED_I8_PY
m_pred = re.search(r"PRED_I8_PY:\s*\[usize;\s*N_UJI\]\s*=\s*\[([^\]]+)\];", txt, re.S)
preds = [int(x.strip()) for x in m_pred.group(1).split(",") if x.strip()]
cnt = Counter(preds)

# Ekstrak semua angka float di VEKTOR_UJI
m_vec = re.search(r"VEKTOR_UJI:\s*\[\[f32;\s*N_FITUR\];\s*N_UJI\]\s*=\s*\[(.+)\];", txt, re.S)
nums = [float(x) for x in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", m_vec.group(1))]
arr = np.array(nums, dtype=np.float32)

print("=== T-INF-02: AUDIT 100 VEKTOR ACUAN ===")
print(f"Jumlah label prediksi : {len(preds)}")
print(f"Distribusi kelas (0-5): {dict(sorted(cnt.items()))}")
print(f"Total nilai fitur     : {arr.size} (harus 12800)")
print(f"Nilai minimum (ekstrem): {arr.min():.4f}")
print(f"Nilai maksimum (ekstrem): {arr.max():.4f}")
print(f"Ada NaN / Inf?        : {bool(np.isnan(arr).any() or np.isinf(arr).any())}")
