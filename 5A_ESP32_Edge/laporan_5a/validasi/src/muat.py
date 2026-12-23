import numpy as np
from pathlib import Path

RAW = Path("data/raw")
N_FITUR = 128

def baca_batch(path):
    y, c, X = [], [], []
    with open(path, encoding="ascii") as f:
        for baris in f:
            bag = baris.split()
            if not bag:
                continue
            kelas, konsen = bag[0].split(";")
            x = np.zeros(N_FITUR)
            for pasangan in bag[1:]:
                i, v = pasangan.split(":")
                x[int(i) - 1] = float(v)
            y.append(int(kelas))
            c.append(float(konsen))
            X.append(x)
    return np.array(X), np.array(y), np.array(c)

def muat_semua():
    return {b: baca_batch(RAW / f"batch{b}.dat") for b in range(1, 11)}

if __name__ == "__main__":
    data = muat_semua()
    total = 0
    for b, (X, y, c) in data.items():
        print(f"batch{b}: {X.shape[0]} baris, {X.shape[1]} fitur")
        total += X.shape[0]
    print("total:", total)