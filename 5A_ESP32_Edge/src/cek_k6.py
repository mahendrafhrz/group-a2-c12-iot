import numpy as np
from muat import muat_semua

RANGES = {1: (10, 600), 2: (10, 300), 3: (50, 1000),
          4: (5, 500), 5: (12, 1000), 6: (10, 100)}

data = muat_semua()
C = np.concatenate([v[2] for v in data.values()])
Y = np.concatenate([v[1] for v in data.values()])

print("total baris:", len(Y))
for k, (lo, hi) in RANGES.items():
    c = C[Y == k]
    print(f"kelas {k}: total={c.size}, min={c.min()}, max={c.max()}, "
          f"di_bawah_{lo}={(c < lo).sum()}, di_atas_{hi}={(c > hi).sum()}")